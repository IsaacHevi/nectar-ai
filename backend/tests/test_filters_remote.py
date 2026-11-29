import pytest

from app.contracts import FilterOutcome
from app.filtering.remote import check

P, F, U = FilterOutcome.PASS, FilterOutcome.FAIL, FilterOutcome.UNKNOWN


def run(make_opp, profile, now, text):
    return check(make_opp(text), profile, now)


@pytest.mark.parametrize(
    "text",
    [
        "Acme | Senior Backend Engineer | REMOTE (US only) | $150k-$180k",
        "Bar | React Developer | REMOTE | competitive salary",
        "Fully remote team, work from anywhere",
        "SF office or REMOTE, your choice",
        "ONSITE | REMOTE | Python developer",
    ],
)
def test_remote_stated_or_allowed_passes(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == P
    assert r.reason and r.evidence
    assert all(e in text for e in r.evidence)


def test_onsite_without_remote_fails(make_opp, profile, now):
    r = run(make_opp, profile, now, "Baz | Hardware Engineer | ONSITE San Jose")
    assert r.outcome == F
    assert r.evidence == ["ONSITE"]


def test_remote_explicitly_not_offered_fails(make_opp, profile, now):
    r = run(make_opp, profile, now, "Backend developer, in San Jose. No remote.")
    assert r.outcome == F


def test_remote_not_available_fails(make_opp, profile, now):
    r = run(make_opp, profile, now, "Developer role. Remote is not available for this position.")
    assert r.outcome == F


def test_hybrid_fails_when_profile_disallows(make_opp, profile, now):
    assert profile.allow_hybrid is False
    r = run(make_opp, profile, now, "Acme | Engineer | Hybrid, Austin TX")
    assert r.outcome == F


def test_hybrid_passes_when_profile_allows(make_opp, profile, now):
    profile.allow_hybrid = True
    r = run(make_opp, profile, now, "Acme | Engineer | Hybrid, Austin TX")
    assert r.outcome == P


def test_no_location_info_is_unknown(make_opp, profile, now):
    r = run(make_opp, profile, now, "Acme | Python developer | $100k")
    assert r.outcome == U
    assert r.reason


def test_remote_interviews_do_not_count_as_remote_work(make_opp, profile, now):
    r = run(make_opp, profile, now, "ONSITE in Boston. Interviews are done remotely.")
    assert r.outcome == F
