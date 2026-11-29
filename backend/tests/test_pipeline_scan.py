"""Offline tests for app.pipeline.scan.

Everything is faked at the edges: a protocol-conforming FixtureAdapter, a
ScriptedProvider for Gemini, an in-memory SQLite database for opportunities,
and tmp_path SQLite files for the (sqlite3-based) quota and eval cache.
Filters, normalization, dedupe, evaluation and ranking are the REAL modules.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.adapters.base import FetchResult, SourceHealth
from app.db.models import OpportunityRow
from app.evaluation.cache import EvalCache
from app.evaluation.provider import ProviderQuotaError
from app.evaluation.quota import Quota
from app.pipeline import repository as repo
from app.pipeline.compat import (
    AiState,
    Bucket,
    HardFilterResult,
    OpportunityStatus,
    RawItem,
)
from app.pipeline.scan import ScanAlreadyRunning, run_scan

NOW = lambda: datetime.now(timezone.utc)  # noqa: E731
THREAD = "Ask HN: Who is hiring? (November 2026)"

GOOD_OUTPUT = {
    "summary": "Remote paid contract, worldwide.",
    "work_type": "contract",
    "payment_status": "paid",
    "budget_min": 60.0,
    "budget_max": 90.0,
    "budget_currency": "USD",
    "remote_status": "remote",
    "ghana_eligibility": "yes",
    "skills": ["TypeScript", "React", "Python"],
    "matched_skills": ["TypeScript", "React", "Python"],
    "missing_requirements": [],
    "application_method": "email",
    "application_url": None,
    "organization": "Acme Labs",
    "fit_score": 85,
    "confidence": 0.9,
    "risk_flags": [],
    "evidence": [],
    "recommendation": "apply",
    "reason": "Strong skill match, remote, paid.",
}


# ------------------------------------------------------------------ fakes
class FixtureAdapter:
    """Implements the SourceAdapter protocol with canned RawItems."""
    source_id = "hackernews"

    def __init__(self, items, *, errors=None, raise_exc=None, honor_known_ids=False):
        self.items = list(items)
        self.errors = list(errors or [])
        self.raise_exc = raise_exc
        self.honor_known_ids = honor_known_ids

    async def fetch_new_items(self, known_ids=None, threads_per_type=2):
        if self.raise_exc is not None:
            raise self.raise_exc
        items = [
            i for i in self.items
            if not (self.honor_known_ids and known_ids and i.source_item_id in known_ids)
        ]
        return FetchResult(items=items, errors=list(self.errors), threads_checked=[THREAD])

    async def health_check(self):
        return SourceHealth(ok=True, message="fixture", checked_at=NOW())


class ScriptedProvider:
    """Stands in for Gemini. mode='ok' returns valid JSON; mode='quota' raises 429."""

    model_name = "scripted-model"

    def __init__(self, mode="ok"):
        self.mode = mode
        self.calls: list[str] = []

    def unavailable_reason(self):
        return None

    async def generate(self, system_prompt, user_prompt):
        self.calls.append(user_prompt)
        if self.mode == "quota":
            raise ProviderQuotaError("429 RESOURCE_EXHAUSTED: quota exceeded")
        return json.dumps(GOOD_OUTPUT)


def raw(item_id, text, hours_ago):
    return RawItem(
        source_id="hackernews",
        source_item_id=str(item_id),
        source_url=f"https://news.ycombinator.com/item?id={item_id}",
        thread=THREAD,
        author="poster",
        text=text,
        posted_at=NOW() - timedelta(hours=hours_ago),
    )


def mixed_items():
    return [
        # clearly good: remote worldwide, paid, matching stack, fresh
        raw(9001,
            "Acme Labs | Senior Full-Stack Engineer (TypeScript, React, Node.js, Python, "
            "FastAPI, PostgreSQL) | REMOTE (worldwide, any country) | Paid contract, $60-90/hr"
            "<p>We hire contractors from anywhere in the world, including Africa. "
            "You will build LLM integrations, AI agents and workflow automation. "
            "Apply by email: jobs@acmelabs.example",
            hours_ago=2),
        # also good, but older (24h) so a tighter freshness window can exclude it (test f)
        raw(9002,
            "Brightwave | Backend Engineer (Python, FastAPI, PostgreSQL, REST APIs) | "
            "Remote, worldwide | Freelance, paid $4,000/month"
            "<p>Fully remote team, we welcome applicants from any country. "
            "Send your portfolio to hello@brightwave.example",
            hours_ago=24),
        # clearly bad: onsite only, unpaid, work authorisation required
        raw(9003,
            "Dunder Corp | Office Assistant Intern | ONSITE in Chicago, IL only | "
            "Unpaid internship, no remote work"
            "<p>US work authorization required. Must be able to commute daily. "
            "Apply: intern@dundercorp.example",
            hours_ago=3),
    ]


# ------------------------------------------------------------------ fixtures
@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    repo.init_pipeline_db(engine)
    with Session(engine) as s:
        yield s
    engine.dispose()


async def _no_sleep(_seconds):
    return None


@pytest.fixture
def quota(tmp_path):
    return Quota(tmp_path / "quota.db", rpm=1000, rpd=1000, sleep=_no_sleep)


@pytest.fixture
def cache(tmp_path):
    c = EvalCache(tmp_path / "cache.db")
    yield c
    c.close()


def scan(session, adapter, provider, quota, cache, **kw):
    return asyncio.run(run_scan(session, adapter, provider, quota, cache, **kw))


def all_opps(session):
    return repo.list_opportunities(session, sort="newest")


def row_count(session):
    return session.scalar(select(func.count()).select_from(OpportunityRow))


# ------------------------------------------------------------------ a) full scan
def test_full_scan_saves_filters_evaluates_scores_buckets(session, quota, cache):
    provider = ScriptedProvider()
    result = scan(session, FixtureAdapter(mixed_items()), provider, quota, cache)

    assert result.state == "done", result.errors
    assert result.finished_at is not None
    assert result.counts["fetched"] == 3
    assert result.counts["new"] == 3
    assert result.counts["duplicates"] == 0
    assert result.errors == []

    opps = all_opps(session)
    assert len(opps) == 3
    assert all(o.hard_filter_result is not None for o in opps)
    assert all(o.filter_results for o in opps)

    ranked = [o for o in opps if o.bucket != Bucket.EXCLUDED]
    assert all(o.score is not None and o.bucket is not None for o in opps)
    assert any(o.bucket in (Bucket.STRONG, Bucket.POSSIBLE) for o in opps)
    assert any(o.bucket == Bucket.EXCLUDED for o in opps)

    assert result.counts["evaluated"] >= 1
    assert any(o.ai.state == AiState.DONE for o in ranked)
    bucket_total = sum(result.counts[k] for k in ("strong", "possible", "low", "excluded"))
    assert bucket_total == 3
    assert repo.get_latest_scan(session).id == result.id


# ------------------------------------------------------------------ b) second identical scan
@pytest.mark.parametrize("honor_known_ids", [False, True])
def test_second_identical_scan_adds_nothing(session, quota, cache, honor_known_ids):
    provider = ScriptedProvider()
    adapter = FixtureAdapter(mixed_items(), honor_known_ids=honor_known_ids)
    first = scan(session, adapter, provider, quota, cache)
    rows_after_first = row_count(session)
    calls_after_first = len(provider.calls)
    first_seen = {o.id: o.last_seen_at for o in all_opps(session)}

    second = scan(session, adapter, provider, quota, cache)

    assert second.state == "done", second.errors
    assert second.counts["new"] == 0
    assert row_count(session) == rows_after_first == first.counts["new"]
    if honor_known_ids:
        assert second.counts["fetched"] == 0 and second.counts["duplicates"] == 0
    else:
        assert second.counts["fetched"] == 3 and second.counts["duplicates"] == 3
        assert any(o.last_seen_at > first_seen[o.id] for o in all_opps(session))
    assert len(provider.calls) == calls_after_first  # DONE items are not re-evaluated


# ------------------------------------------------------------------ c) provider unavailable
def test_provider_quota_error_still_ranks_without_ai(session, quota, cache):
    provider = ScriptedProvider(mode="quota")
    result = scan(session, FixtureAdapter(mixed_items()), provider, quota, cache)

    assert result.state == "done"
    opps = all_opps(session)
    non_excluded = [o for o in opps if o.bucket != Bucket.EXCLUDED]
    assert non_excluded, "fixture should leave at least one non-excluded item"
    assert all(o.score is not None and o.bucket is not None for o in opps)
    assert not any(o.ai.state == AiState.DONE for o in opps)
    assert any(o.ai.state == AiState.UNAVAILABLE for o in non_excluded)
    assert result.counts["evaluated"] == 0


# ------------------------------------------------------------------ d) adapter errors
def test_adapter_errors_are_recorded_and_scan_still_done(session, quota, cache):
    adapter = FixtureAdapter(mixed_items(), errors=["algolia: HTTP 503 for thread 123"])
    result = scan(session, adapter, ScriptedProvider(), quota, cache)

    assert result.state == "done"
    assert "algolia: HTTP 503 for thread 123" in result.errors
    assert result.counts["new"] == 3
    assert row_count(session) == 3


def test_adapter_exception_is_recorded_not_raised(session, quota, cache):
    adapter = FixtureAdapter([], raise_exc=RuntimeError("network down"))
    result = scan(session, adapter, ScriptedProvider(), quota, cache)

    assert result.state == "done"
    assert any("network down" in e for e in result.errors)
    assert result.counts["fetched"] == 0


# ------------------------------------------------------------------ e) user status survives
def test_user_status_survives_rescan(session, quota, cache):
    adapter = FixtureAdapter(mixed_items())
    provider = ScriptedProvider()
    scan(session, adapter, provider, quota, cache)

    target = next(o for o in all_opps(session) if o.bucket != Bucket.EXCLUDED)
    repo.update_status(session, target.id, OpportunityStatus.APPLIED)

    scan(session, adapter, provider, quota, cache)
    scan(session, adapter, provider, quota, cache)

    after = repo.get_opportunity(session, target.id)
    assert after.status == OpportunityStatus.APPLIED
    assert after.score is not None  # still ranked, only status is protected


def test_dismissed_items_are_left_alone(session, quota, cache):
    adapter = FixtureAdapter(mixed_items())
    provider = ScriptedProvider()
    scan(session, adapter, provider, quota, cache)
    target = next(o for o in all_opps(session) if o.bucket != Bucket.EXCLUDED)
    repo.update_status(session, target.id, OpportunityStatus.DISMISSED)
    before = repo.get_opportunity(session, target.id)

    result = scan(session, adapter, provider, quota, cache)

    after = repo.get_opportunity(session, target.id)
    assert after.status == OpportunityStatus.DISMISSED
    assert after.bucket == before.bucket and after.score == before.score
    assert sum(result.counts[k] for k in ("strong", "possible", "low", "excluded")) == 2


# ------------------------------------------------------------------ f) profile edit
def test_profile_edit_changes_filters_without_new_ai_calls(session, quota, cache):
    adapter = FixtureAdapter(mixed_items())
    provider = ScriptedProvider()
    scan(session, adapter, provider, quota, cache)
    calls_before = len(provider.calls)

    brightwave_before = next(o for o in all_opps(session) if "Brightwave" in o.description_text)
    assert brightwave_before.hard_filter_result != HardFilterResult.FAIL
    assert brightwave_before.ai.state == AiState.DONE

    profile = repo.get_profile(session)
    version_before = profile.version
    profile.freshness_hours = 12   # the 24h-old listing is now stale
    saved = repo.save_profile(session, profile)
    assert saved.version == version_before + 1

    result = scan(session, adapter, provider, quota, cache)
    assert result.state == "done", result.errors

    brightwave_after = repo.get_opportunity(session, brightwave_before.id)

    # the edited profile value reached the filters (freshness is a soft signal in
    # this project's filters: stale -> "unknown", not a hard FAIL)
    freshness = next(f for f in brightwave_after.filter_results if f.filter_name == "freshness")
    assert "12-hour" in freshness.reason, freshness.reason

    # still ranked with the new profile, and a staler post never scores higher
    assert brightwave_after.score is not None and brightwave_after.bucket is not None
    assert brightwave_after.score.total <= brightwave_before.score.total

    # AI result kept, Gemini not called again
    assert brightwave_after.ai.state == AiState.DONE
    assert len(provider.calls) == calls_before
    assert result.counts["evaluated"] == 0


# ------------------------------------------------------------------ g) concurrency guard
def test_fresh_running_scan_blocks_new_scan(session, quota, cache):
    running = repo.create_scan(session, "hackernews")
    provider = ScriptedProvider()
    with pytest.raises(ScanAlreadyRunning):
        scan(session, FixtureAdapter(mixed_items()), provider, quota, cache)
    assert provider.calls == []
    assert repo.get_scan(session, running.id).state == "running"
    assert row_count(session) == 0


def test_stale_running_scan_is_failed_and_new_scan_proceeds(session, quota, cache):
    stale = repo.create_scan(
        session, "hackernews", started_at=NOW() - timedelta(minutes=31)
    )
    result = scan(session, FixtureAdapter(mixed_items()), ScriptedProvider(), quota, cache)

    assert result.state == "done"
    assert result.id != stale.id
    old = repo.get_scan(session, stale.id)
    assert old.state == "failed"
    assert any("stale" in e or "30 minutes" in e for e in old.errors)


# ------------------------------------------------------------------ h) FAIL never reaches Gemini
def test_hard_filter_fail_is_never_sent_to_provider(session, quota, cache):
    provider = ScriptedProvider()
    scan(session, FixtureAdapter(mixed_items()), provider, quota, cache)

    failed = [o for o in all_opps(session) if o.hard_filter_result == HardFilterResult.FAIL]
    assert failed, "fixture should produce at least one hard-filter FAIL"
    for opp in failed:
        assert opp.ai.state == AiState.PENDING
        assert not any("Dunder Corp" in prompt for prompt in provider.calls)
    assert provider.calls, "the good listings should have been evaluated"
    assert len(provider.calls) == len(
        [o for o in all_opps(session) if o.hard_filter_result != HardFilterResult.FAIL]
    )


# ------------------------------------------------------------------ i) max_evals
def test_max_evals_limits_provider_calls(session, quota, cache):
    provider = ScriptedProvider()
    result = scan(session, FixtureAdapter(mixed_items()), provider, quota, cache, max_evals=1)

    assert result.state == "done"
    assert len(provider.calls) == 1
    assert result.counts["evaluated"] == 1
    # everything else is still ranked, just without AI
    assert all(o.score is not None for o in all_opps(session))


# ------------------------------------------------------------------ job-seeker posts
def test_job_seeker_posts_are_skipped(session, quota, cache):
    seeker = raw(
        9100,
        "Location: Bangalore, India<p>Remote: Yes<p>Willing to relocate: No"
        "<p>Technologies: Python, React",
        5,
    )
    seeker.thread = "Ask HN: Who wants to be hired? (November 2026)"
    result = scan(session, FixtureAdapter([*mixed_items(), seeker]), ScriptedProvider(), quota, cache)

    assert result.state == "done", result.errors
    assert result.counts["fetched"] == 4
    assert result.counts["skipped_seekers"] == 1
    assert result.counts["new"] == 3
    assert not any(o.source_item_id == "9100" for o in all_opps(session))
