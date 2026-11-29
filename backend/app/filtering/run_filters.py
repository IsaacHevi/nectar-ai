"""Run all Phase 3 hard filters and combine them into one HardFilterResult."""
from __future__ import annotations

from datetime import datetime

from app.contracts import FilterOutcome, FilterResult, HardFilterResult, Opportunity, UserProfile

from . import freshness, ghana, open_status, paid, pay_to_apply, relevance, remote

# Order of the returned results.
_FILTERS = (paid, remote, ghana, relevance, pay_to_apply, open_status, freshness)

# A FAIL from any of these makes the overall result FAIL.
_FAIL_FILTERS = {"paid", "remote", "ghana", "relevance", "pay_to_apply", "open_status"}
# An UNKNOWN from any of these makes the overall result REVIEW.
_REVIEW_FILTERS = {"paid", "remote", "ghana"}


def run_filters(
    opp: Opportunity, profile: UserProfile, now: datetime
) -> tuple[list[FilterResult], HardFilterResult]:
    results = [f.check(opp, profile, now) for f in _FILTERS]

    if any(r.outcome == FilterOutcome.FAIL and r.filter_name in _FAIL_FILTERS for r in results):
        return results, HardFilterResult.FAIL
    if any(r.outcome == FilterOutcome.UNKNOWN and r.filter_name in _REVIEW_FILTERS for r in results):
        return results, HardFilterResult.REVIEW
    return results, HardFilterResult.PASS
