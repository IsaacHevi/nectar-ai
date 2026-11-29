"""Score an Opportunity 0-100 and assign a Bucket.

Works without AI: AI fields are used only when opp.ai.state == AiState.DONE.
Nothing here guesses, converts currencies, or compares budgets.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from app.contracts import (
    AiState,
    Bucket,
    FilterOutcome,
    HardFilterResult,
    Opportunity,
    ScoreBreakdown,
    UserProfile,
    WorkType,
)

# Common spellings per profile skill (lowercase key). Skills not listed here are
# matched by their own name. Deliberately no ambiguous aliases ("rest", "js", "ts").
SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "javascript": ("javascript",),
    "typescript": ("typescript",),
    "react": ("react", "reactjs", "react.js"),
    "next.js": ("next.js", "nextjs", "next js"),
    "node.js": ("node.js", "nodejs", "node js", "node"),
    "python": ("python", "python3"),
    "fastapi": ("fastapi", "fast api"),
    "postgresql": ("postgresql", "postgres", "psql"),
    "mongodb": ("mongodb", "mongo"),
    "rest apis": ("rest api", "rest apis", "restful"),
    "llm integrations": (
        "llm", "llms", "llm integration", "llm integrations",
        "large language model", "large language models",
    ),
    "ai agents": ("ai agent", "ai agents", "agentic"),
    "workflow automation": ("workflow automation", "workflow automations"),
}

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")

_BUCKET_ORDER = {Bucket.STRONG: 0, Bucket.POSSIBLE: 1, Bucket.LOW: 2, Bucket.EXCLUDED: 3}

SKILL_POINTS_EACH = 6


# ---------------------------------------------------------------- helpers
def _aware(dt: datetime) -> datetime:
    """Naive datetimes are assumed to be UTC."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _ai_done(opp: Opportunity) -> bool:
    return opp.ai.state == AiState.DONE


def _clamp(value: int, cap: int) -> int:
    return max(0, min(cap, value))


@lru_cache(maxsize=512)
def _skill_pattern(skill: str) -> re.Pattern[str]:
    key = skill.strip().lower()
    aliases = SKILL_ALIASES.get(key, (key,))
    alt = "|".join(re.escape(a) for a in sorted(set(aliases) | {key}, key=len, reverse=True))
    return re.compile(rf"(?<![A-Za-z0-9])(?:{alt})(?![A-Za-z0-9])", re.IGNORECASE)


def _filter_outcome(opp: Opportunity, name: str) -> FilterOutcome:
    """Outcome of the named filter; missing counts as UNKNOWN. If duplicated,
    the most pessimistic entry wins (fail > unknown > pass)."""
    rank = {FilterOutcome.FAIL: 0, FilterOutcome.UNKNOWN: 1, FilterOutcome.PASS: 2}
    found = [r.outcome for r in opp.filter_results if r.filter_name.strip().lower() == name]
    if not found:
        return FilterOutcome.UNKNOWN
    return min(found, key=lambda o: rank[o])


# ---------------------------------------------------------------- components
def _skill_match(opp: Opportunity, profile: UserProfile) -> int:
    if _ai_done(opp) and opp.ai.skills:
        # round half up so 7.5 -> 8 consistently (Python's round() is banker's rounding)
        points = int(30 * len(opp.ai.matched_skills) / len(opp.ai.skills) + 0.5)
        return _clamp(points, 30)
    text = opp.description_text or ""
    seen = {s.strip().lower() for s in profile.skills if s.strip()}
    hits = sum(1 for s in seen if _skill_pattern(s).search(text))
    return _clamp(hits * SKILL_POINTS_EACH, 30)


def _work_type(opp: Opportunity, profile: UserProfile) -> int:
    wt = opp.work_type
    if wt == WorkType.UNKNOWN and _ai_done(opp):
        wt = opp.ai.work_type
    if wt == WorkType.UNKNOWN:
        return 5
    return 15 if wt in profile.opportunity_types else 0


def _eligibility_clarity(opp: Opportunity) -> int:
    ghana = {FilterOutcome.PASS: 10, FilterOutcome.UNKNOWN: 3, FilterOutcome.FAIL: 0}
    remote = {FilterOutcome.PASS: 5, FilterOutcome.UNKNOWN: 2, FilterOutcome.FAIL: 0}
    return ghana[_filter_outcome(opp, "ghana")] + remote[_filter_outcome(opp, "remote")]


def _has_budget(opp: Opportunity) -> bool:
    if opp.budget_min is not None or opp.budget_max is not None:
        return True
    return _ai_done(opp) and (opp.ai.budget_min is not None or opp.ai.budget_max is not None)


def _payment_clarity(opp: Opportunity) -> int:
    outcome = _filter_outcome(opp, "paid")
    if outcome == FilterOutcome.PASS:
        return 8 + (7 if _has_budget(opp) else 0)
    if outcome == FilterOutcome.UNKNOWN:
        return 2
    return 0


def _freshness(opp: Opportunity, now: datetime) -> int:
    if opp.posted_at is None:
        return 3
    age = _aware(now) - _aware(opp.posted_at)
    if age <= timedelta(hours=72):  # includes slightly-future timestamps
        return 10
    if age <= timedelta(days=7):
        return 8
    if age <= timedelta(days=14):
        return 6
    if age <= timedelta(days=31):
        return 4
    return 1


def _seniority_fit(opp: Opportunity) -> int:
    if _ai_done(opp):
        return _clamp(10 - 2 * len(opp.ai.missing_requirements), 10)
    return 5


def _application_route(opp: Opportunity) -> int:
    if opp.application_url:
        return 5
    if _ai_done(opp) and opp.ai.application_url:
        return 5
    text = opp.description_text or ""
    return 5 if (_URL_RE.search(text) or _EMAIL_RE.search(text)) else 0


# ---------------------------------------------------------------- bucket
def _bucket(opp: Opportunity, profile: UserProfile, total: int) -> Bucket:
    hard = opp.hard_filter_result
    if hard == HardFilterResult.FAIL:
        return Bucket.EXCLUDED
    if hard == HardFilterResult.PASS and total >= profile.strong_threshold:
        return Bucket.STRONG
    if hard == HardFilterResult.REVIEW or total >= profile.possible_threshold:
        return Bucket.POSSIBLE
    return Bucket.LOW


# ---------------------------------------------------------------- public API
def score_opportunity(
    opp: Opportunity, profile: UserProfile, now: datetime
) -> tuple[ScoreBreakdown, Bucket]:
    breakdown = ScoreBreakdown(
        skill_match=_skill_match(opp, profile),
        work_type=_work_type(opp, profile),
        eligibility_clarity=_clamp(_eligibility_clarity(opp), 15),
        payment_clarity=_clamp(_payment_clarity(opp), 15),
        freshness=_freshness(opp, now),
        seniority_fit=_seniority_fit(opp),
        application_route=_application_route(opp),
    )
    return breakdown, _bucket(opp, profile, breakdown.total)


def apply_score(opp: Opportunity, profile: UserProfile, now: datetime) -> Opportunity:
    """Return a copy with .score and .bucket filled in; the input is not mutated."""
    breakdown, bucket = score_opportunity(opp, profile, now)
    update = {"score": breakdown, "bucket": bucket}
    copier = getattr(opp, "model_copy", None)
    if copier is not None:  # pydantic v2
        return copier(update=update, deep=True)
    return opp.copy(update=update, deep=True)  # pydantic v1
