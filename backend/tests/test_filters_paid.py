import pytest

from app.contracts import FilterOutcome
from app.filtering.paid import check

P, F, U = FilterOutcome.PASS, FilterOutcome.FAIL, FilterOutcome.UNKNOWN


def run(make_opp, profile, now, text):
    return check(make_opp(text), profile, now)


@pytest.mark.parametrize(
    "text",
    [
        "Acme | Senior Backend Engineer | REMOTE (US only) | $150k-$180k | Python, Postgres",
        "Foo | Full-stack Engineer | REMOTE (Worldwide) | $60-80/hr contract | React, Node",
        "Bar | React Developer | REMOTE | competitive salary",
        "Dev wanted, EUR 4000 per month, 6 month paid contract",
        "Looking for a developer, 50 GBP/hr",
        "Salary: DOE, plus equity",
    ],
)
def test_explicit_pay_passes(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == P
    assert r.reason and r.evidence
    assert all(e in text for e in r.evidence)


def test_equity_alongside_salary_is_fine(make_opp, profile, now):
    r = run(make_opp, profile, now, "Founding engineer. $120k salary plus 1% equity.")
    assert r.outcome == P


@pytest.mark.parametrize(
    "text",
    [
        "Qux | Developer | Remote, anywhere in Africa | unpaid internship",
        "Open source maintainers wanted. This is a volunteer role.",
        "Cofounder wanted. Equity only, no cash for now.",
        "Sales developer, commission-only, uncapped earnings",
    ],
)
def test_unpaid_equity_or_commission_only_fails(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == F
    assert r.reason and r.evidence


def test_no_pay_info_is_unknown(make_opp, profile, now):
    r = run(make_opp, profile, now, "Zed | Backend Dev | REMOTE (EU)")
    assert r.outcome == U
    assert r.reason


def test_funding_amounts_are_not_pay(make_opp, profile, now):
    r = run(make_opp, profile, now, "We raised $5M in a seed round and are hiring a backend dev.")
    assert r.outcome == U


def test_paid_time_off_is_not_pay(make_opp, profile, now):
    r = run(make_opp, profile, now, "Great benefits: paid time off and paid vacation.")
    assert r.outcome == U


def test_negated_unpaid_does_not_fail(make_opp, profile, now):
    r = run(make_opp, profile, now, "This is not an unpaid role. $40/hr.")
    assert r.outcome == P


def test_conflicting_pay_signals_are_unknown(make_opp, profile, now):
    r = run(make_opp, profile, now, "Unpaid trial week, then $5000/month.")
    assert r.outcome == U
