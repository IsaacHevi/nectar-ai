"""The scan: fetch -> normalize -> dedupe -> filter -> evaluate -> rank.

Every step commits, so a crash in a later step never loses earlier work.
Opportunities are never deleted and a user's status is never overwritten.
"""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.evaluation.evaluator import evaluate_many
from app.filtering.run_filters import run_filters
from app.normalization.dedupe import dedupe as dedupe_opportunities
from app.normalization.normalize import normalize
from app.pipeline import repository as repo
from app.pipeline.compat import (
    AiState,
    HardFilterResult,
    Opportunity,
    OpportunityStatus,
    UserProfile,
    default_profile,
    utcnow,
)
from app.pipeline.repository import ScanRun
from app.ranking.score import apply_score

STALE_AFTER = timedelta(minutes=30)
DEFAULT_MAX_EVALS = 50
COUNT_KEYS = (
    "fetched", "new", "duplicates", "evaluated",
    "strong", "possible", "low", "excluded", "skipped_seekers",
)
_INACTIVE = {OpportunityStatus.DISMISSED, OpportunityStatus.CLOSED}
_EVALUABLE = {HardFilterResult.PASS, HardFilterResult.REVIEW}
_FP_FIELDS = {"filter_results", "hard_filter_result", "ai", "score", "bucket"}


class ScanAlreadyRunning(Exception):
    """Another scan started less than 30 minutes ago is still 'running'."""


# ------------------------------------------------------------ helpers
_SEEKER_THREAD = re.compile(r"wants to be hired", re.IGNORECASE)


def _is_job_seeker_post(raw: Any) -> bool:
    """'Who wants to be hired?' posts are people, not gigs."""
    if _SEEKER_THREAD.search(getattr(raw, "thread", None) or ""):
        return True
    plain = re.sub(r"<[^>]+>", " ", getattr(raw, "text", "") or "").strip().lower()
    return plain.startswith("location:") and "willing to relocate" in plain


def _fingerprint(opp: Opportunity) -> str:
    return opp.model_dump_json(include=_FP_FIELDS)


def _read(obj: Any, name: str) -> Any:
    """Value of an attribute that may be a property or a zero-arg method."""
    value = getattr(obj, name)
    return value() if callable(value) else value


def _active(session: Session) -> list[Opportunity]:
    return [
        o for o in repo.list_opportunities(session, sort="newest")
        if o.status not in _INACTIVE
    ]


def _begin(session: Session, source_id: str) -> ScanRun:
    """Step 1: stale 'running' scans become 'failed'; a fresh one blocks us."""
    now = utcnow()
    fresh: list[ScanRun] = []
    for run in repo.list_running_scans(session):
        if now - run.started_at > STALE_AFTER:
            repo.finish_scan(
                session, run.id, "failed",
                errors=[*run.errors, "marked failed: still 'running' after 30 minutes (crashed?)"],
                error="stale scan marked failed",
            )
        else:
            fresh.append(run)
    if fresh:
        raise ScanAlreadyRunning(
            f"scan {fresh[0].id} started at {fresh[0].started_at.isoformat()} is still running"
        )
    return repo.create_scan(session, source_id)


def _resolve_profile(session: Session, profile: UserProfile | None) -> UserProfile:
    """Step 2."""
    if profile is not None:
        return profile
    saved = repo.get_profile(session)
    if saved is not None:
        return saved
    return repo.save_profile(session, default_profile(), bump=False)


async def _fetch(session: Session, adapter: Any, errors: list[str]) -> list[Any]:
    """Step 3: adapter problems are recorded, never raised."""
    known = repo.known_source_item_ids(session, adapter.source_id)
    try:
        result = await adapter.fetch_new_items(known_ids=known)
    except Exception as exc:  # noqa: BLE001 - adapters must never crash a scan
        errors.append(f"fetch failed: {type(exc).__name__}: {exc}")
        return []
    errors.extend(result.errors)
    return list(result.items)


def _ingest(session: Session, raw_items: list[Any], errors: list[str], counts: dict[str, int]) -> None:
    """Step 4: normalize, dedupe, save new; duplicates only touch last_seen_at."""
    candidates: list[Opportunity] = []
    for raw in raw_items:
        try:
            opp = normalize(raw)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"normalize failed for {getattr(raw, 'source_url', '?')}: {type(exc).__name__}: {exc}")
            continue
        if opp is not None:
            candidates.append(opp)

    existing = repo.list_opportunities(session, sort="newest")  # all statuses
    by_id = {o.id: o for o in existing}
    result = dedupe_opportunities(candidates, existing)

    now = utcnow()
    for pair in result.duplicates:
        # The tuple order is not documented; the stored side is the one whose id we already know.
        stored = next((by_id[o.id] for o in pair if o.id in by_id), None)
        if stored is None:
            continue
        stored.last_seen_at = now
        repo.save_opportunity(session, stored, commit=False, keep_stored_status=True)
    for opp in result.new:
        repo.save_opportunity(session, opp, commit=False)
    session.commit()

    counts["new"] = len(result.new)
    counts["duplicates"] = len(result.duplicates)


def _refilter(session: Session, active: list[Opportunity], profile: UserProfile) -> None:
    """Step 5: cheap, no AI, always with the current profile."""
    now = utcnow()
    for opp in active:
        before = _fingerprint(opp)
        results, hard = run_filters(opp, profile, now)
        opp.filter_results = results
        opp.hard_filter_result = hard
        if _fingerprint(opp) != before:
            opp.updated_at = now
        repo.save_opportunity(session, opp, commit=False, keep_stored_status=True)
    session.commit()


async def _evaluate(
    session: Session,
    active: list[Opportunity],
    profile: UserProfile,
    provider: Any,
    quota: Any,
    cache: Any,
    max_evals: int,
    errors: list[str],
    counts: dict[str, int],
) -> None:
    """Step 6: only PASS/REVIEW items that are not already DONE."""
    todo = [
        o for o in active
        if o.hard_filter_result in _EVALUABLE and o.ai.state != AiState.DONE
    ]
    if not todo:
        return
    quota.reset_run()
    try:
        assessments = await evaluate_many(todo, profile, provider, quota, cache, max_evals)
    except Exception as exc:  # noqa: BLE001 - carry on, everything still gets ranked
        errors.append(f"evaluation failed: {type(exc).__name__}: {exc}")
        return

    now = utcnow()
    for opp in todo:
        assessment = assessments.get(opp.id)
        if assessment is None:
            continue
        opp.ai = assessment
        opp.updated_at = now
        if assessment.state == AiState.DONE:
            counts["evaluated"] += 1
        repo.save_opportunity(session, opp, commit=False, keep_stored_status=True)
    session.commit()

    bad = [a for a in assessments.values() if a.state in (AiState.FAILED, AiState.UNAVAILABLE)]
    if bad:
        note = next((a.reason or a.summary for a in bad if (a.reason or a.summary)), "no detail given")
        errors.append(
            f"{len(bad)} of {len(todo)} evaluations did not complete ({bad[0].state.value}): {note}"
        )

    try:
        if _read(quota, "stopped"):
            errors.append(f"AI evaluation stopped: {_read(quota, 'stop_reason')}")
        else:
            reason = _read(provider, "unavailable_reason")
            if reason:
                errors.append(f"AI unavailable: {reason}")
    except Exception as exc:  # noqa: BLE001 - bookkeeping must never fail a scan
        errors.append(f"could not read AI status: {type(exc).__name__}: {exc}")


def _rank(session: Session, active: list[Opportunity], profile: UserProfile, counts: dict[str, int]) -> None:
    """Step 7: score + bucket for everything not dismissed/closed."""
    now = utcnow()
    for opp in active:
        before = _fingerprint(opp)
        scored = apply_score(opp, profile, now)
        scored.id = opp.id
        scored.status = opp.status  # never let ranking touch status
        if _fingerprint(scored) != before:
            scored.updated_at = now
        repo.save_opportunity(session, scored, commit=False, keep_stored_status=True)
        if scored.bucket is not None:
            key = scored.bucket.value
            if key in counts:
                counts[key] += 1
    session.commit()


# ------------------------------------------------------------ public entry
async def run_scan(
    session: Session,
    adapter: Any,
    provider: Any,
    quota: Any,
    cache: Any,
    profile: UserProfile | None = None,
    max_evals: int | None = None,
) -> ScanRun:
    """Run one scan and return the finished ScanRun.

    Raises ScanAlreadyRunning (before doing anything) if a fresh scan is
    running. Any other failure is recorded on the ScanRun (state 'failed').
    A profile passed in explicitly is used as is and is not saved.
    """
    scan = _begin(session, adapter.source_id)
    counts = dict.fromkeys(COUNT_KEYS, 0)
    errors: list[str] = []
    try:
        prof = _resolve_profile(session, profile)

        raw_items = await _fetch(session, adapter, errors)
        counts["fetched"] = len(raw_items)
        job_items = [r for r in raw_items if not _is_job_seeker_post(r)]
        counts["skipped_seekers"] = len(raw_items) - len(job_items)
        _ingest(session, job_items, errors, counts)

        active = _active(session)
        _refilter(session, active, prof)

        await _evaluate(
            session, active, prof, provider, quota, cache,
            DEFAULT_MAX_EVALS if max_evals is None else max_evals,
            errors, counts,
        )
        _rank(session, active, prof, counts)

        return repo.finish_scan(session, scan.id, "done", counts=counts, errors=errors)
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        message = f"{type(exc).__name__}: {exc}"
        errors.append(f"scan failed: {message}")
        return repo.finish_scan(session, scan.id, "failed", counts=counts, errors=errors, error=message)
