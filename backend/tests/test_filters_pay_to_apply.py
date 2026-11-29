import pytest

from app.contracts import FilterOutcome
from app.filtering.pay_to_apply import check

P, F = FilterOutcome.PASS, FilterOutcome.FAIL


def run(make_opp, profile, now, text):
    return check(make_opp(text), profile, now)


@pytest.mark.parametrize(
    "text",
    [
        "Remote developer needed. A $50 application fee is required.",
        "Join our paid course first, then we place you with clients.",
        "You must purchase a laptop and your own software licenses before starting.",
        "Pay a small registration fee to be considered.",
        "Refundable deposit required upfront.",
    ],
)
def test_fees_courses_equipment_fail(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == F
    assert r.reason and r.evidence
    assert all(e in text for e in r.evidence)


@pytest.mark.parametrize(
    "text",
    [
        "Foo | Full-stack Engineer | REMOTE (Worldwide) | $60-80/hr contract | React, Node",
        "There is no application fee. We never charge candidates.",
        "We do not charge any fee to apply.",
        "Company laptop provided. Bring your own coffee.",
    ],
)
def test_no_fee_language_passes(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == P
    assert "no fee language found" in r.reason.lower()
