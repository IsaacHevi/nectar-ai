"""Filter 7 (advisory, never fails): was the post made recently enough?"""
from __future__ import annotations

from datetime import datetime, timedelta

from app.contracts import FilterOutcome, FilterResult, Opportunity, UserProfile

from ._common import as_utc, make_result

NAME = "freshness"


def _fmt(delta: timedelta) -> str:
    hours = delta.total_seconds() / 3600
    if hours < 48:
        return f"{hours:.1f} hours"
    return f"{hours / 24:.1f} days"


def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
    if opp.posted_at is None:
        return make_result(NAME, FilterOutcome.UNKNOWN, "No posted date, so freshness is unknown.")
    age = as_utc(now) - as_utc(opp.posted_at)
    if age < timedelta(0):
        return make_result(NAME, FilterOutcome.UNKNOWN, "posted_at is later than the current time; cannot judge freshness.")
    limit = timedelta(hours=profile.freshness_hours)
    if age <= limit:
        return make_result(NAME, FilterOutcome.PASS,
                           f"Posted {_fmt(age)} ago, within the {profile.freshness_hours}-hour window.")
    return make_result(NAME, FilterOutcome.UNKNOWN,
                       f"Posted {_fmt(age)} ago, older than the {profile.freshness_hours}-hour window.")
