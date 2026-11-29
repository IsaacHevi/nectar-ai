"""Rank opportunities: bucket, then total score, then newest posted_at."""
from __future__ import annotations

from datetime import datetime, timezone

from app.contracts import Opportunity, UserProfile
from app.ranking.score import _BUCKET_ORDER, apply_score


def _timestamp(dt: datetime) -> float:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _sort_key(opp: Opportunity) -> tuple[int, int, int, float]:
    total = opp.score.total if opp.score is not None else 0
    has_date = opp.posted_at is not None
    return (
        _BUCKET_ORDER[opp.bucket],           # strong, possible, low, excluded
        -total,                              # higher score first
        0 if has_date else 1,                # undated last
        -_timestamp(opp.posted_at) if has_date else 0.0,  # newest first
    )


def rank(opps: list[Opportunity], profile: UserProfile, now: datetime) -> list[Opportunity]:
    """Score every item (on copies) and return them best-first. Ties beyond the
    sort key keep their input order."""
    scored = [apply_score(o, profile, now) for o in opps]
    return sorted(scored, key=_sort_key)
