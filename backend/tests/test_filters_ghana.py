import pytest

from app.contracts import FilterOutcome
from app.filtering.ghana import check

P, F, U = FilterOutcome.PASS, FilterOutcome.FAIL, FilterOutcome.UNKNOWN


def run(make_opp, profile, now, text):
    return check(make_opp(text), profile, now)


@pytest.mark.parametrize(
    "text",
    [
        "Acme | Senior Backend Engineer | REMOTE (US only) | $150k-$180k | Python, Postgres",
        "Zed | Backend Dev | REMOTE (EU)",
        "Dev needed. UK only.",
        "Must reside in Canada. Remote friendly.",
        "Work authorization in the US is required.",
        "Candidates must be located in Germany.",
        "Remote - Europe, backend engineer",
    ],
)
def test_restriction_to_other_places_fails(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == F
    assert r.reason and r.evidence
    assert all(e in text for e in r.evidence)


@pytest.mark.parametrize(
    "text",
    [
        "Foo | Full-stack Engineer | REMOTE (Worldwide) | $60-80/hr contract | React, Node",
        "Qux | Developer | Remote, anywhere in Africa | unpaid internship",
        "Remote from Ghana welcome. Python dev.",
        "Work from anywhere in the world. We are hiring a backend dev.",
        "REMOTE (Global) | Node developer",
    ],
)
def test_ghana_africa_or_worldwide_passes(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == P
    assert r.reason and r.evidence


def test_plain_remote_is_unknown_not_pass(make_opp, profile, now):
    r = run(make_opp, profile, now, "Bar | React Developer | REMOTE | competitive salary")
    assert r.outcome == U
    assert r.reason


def test_ghana_explicitly_excluded_fails(make_opp, profile, now):
    r = run(make_opp, profile, now, "Worldwide remote, except Ghana and Nigeria.")
    assert r.outcome == F


def test_profile_excluded_country_fails(make_opp, profile, now):
    profile.excluded_countries = ["Germany"]
    r = run(make_opp, profile, now, "Berlin startup, REMOTE | candidates in Germany only | Python")
    assert r.outcome == F


def test_worldwide_with_conflicting_restriction_is_unknown(make_opp, profile, now):
    r = run(make_opp, profile, now, "REMOTE (Worldwide). Must reside in the United States.")
    assert r.outcome == U


def test_clients_in_africa_is_not_eligibility(make_opp, profile, now):
    r = run(make_opp, profile, now, "Fintech serving clients in Africa. Python developer.")
    assert r.outcome == U
