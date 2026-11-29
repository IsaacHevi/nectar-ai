from datetime import timedelta

from app.contracts import FilterOutcome
from app.filtering.freshness import check

P, U = FilterOutcome.PASS, FilterOutcome.UNKNOWN


def test_recent_post_passes(make_opp, profile, now):
    r = check(make_opp("Python dev", posted_at=now - timedelta(hours=5)), profile, now)
    assert r.outcome == P
    assert r.reason


def test_exactly_at_the_limit_passes(make_opp, profile, now):
    r = check(make_opp("Python dev", posted_at=now - timedelta(hours=profile.freshness_hours)), profile, now)
    assert r.outcome == P


def test_old_post_is_unknown_with_age_in_reason(make_opp, profile, now):
    r = check(make_opp("Python dev", posted_at=now - timedelta(days=10)), profile, now)
    assert r.outcome == U
    assert "10.0 days" in r.reason


def test_missing_posted_at_is_unknown(make_opp, profile, now):
    r = check(make_opp("Python dev", posted_at=None), profile, now)
    assert r.outcome == U
    assert r.reason


def test_never_fails_even_for_ancient_posts(make_opp, profile, now):
    r = check(make_opp("Python dev", posted_at=now - timedelta(days=3650)), profile, now)
    assert r.outcome != FilterOutcome.FAIL


def test_respects_profile_window(make_opp, profile, now):
    profile.freshness_hours = 6
    r = check(make_opp("Python dev", posted_at=now - timedelta(hours=7)), profile, now)
    assert r.outcome == U
    assert "6-hour" in r.reason


def test_naive_datetimes_are_treated_as_utc(make_opp, profile, now):
    naive = (now - timedelta(hours=1)).replace(tzinfo=None)
    r = check(make_opp("Python dev", posted_at=naive), profile, now)
    assert r.outcome == P
