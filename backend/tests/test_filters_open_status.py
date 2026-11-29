import pytest

from app.contracts import FilterOutcome
from app.filtering.open_status import check

F, U = FilterOutcome.FAIL, FilterOutcome.UNKNOWN


def run(make_opp, profile, now, text):
    return check(make_opp(text), profile, now)


@pytest.mark.parametrize(
    "text",
    [
        "Acme | Backend Engineer | REMOTE. EDIT: position filled, thanks all!",
        "[FILLED] Foo | Developer | REMOTE",
        "We are no longer hiring for this role.",
        "This role has been closed.",
        "Applications are closed.",
    ],
)
def test_filled_or_closed_fails(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == F
    assert r.reason and r.evidence
    assert all(e in text for e in r.evidence)


@pytest.mark.parametrize(
    "text",
    [
        "Bar | React Developer | REMOTE | competitive salary",
        "We just closed our Series A and are hiring a backend engineer.",
        "Closed-source product, React frontend.",
    ],
)
def test_otherwise_unknown(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == U
    assert r.reason
