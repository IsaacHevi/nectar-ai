import pytest

from app.contracts import FilterOutcome
from app.filtering.relevance import check

P, F = FilterOutcome.PASS, FilterOutcome.FAIL


def run(make_opp, profile, now, text):
    return check(make_opp(text), profile, now)


@pytest.mark.parametrize(
    "text",
    [
        "Foo | Full-stack Engineer | REMOTE (Worldwide) | $60-80/hr contract | React, Node",
        "Acme | Senior Backend Engineer | REMOTE (US only) | $150k-$180k | Python, Postgres",
        "We use NextJS and Mongo on the web side",
        "Looking for JS wizards",
        "Building LLM agents and workflow automation",
        "Zed | Backend Dev | REMOTE (EU)",
    ],
)
def test_matching_skills_or_keywords_pass(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == P
    assert r.reason and r.evidence
    assert all(e.lower() in text.lower() for e in r.evidence)


def test_aliases_match_profile_skills(make_opp, profile, now):
    profile.skills = ["Next.js", "PostgreSQL"]
    assert run(make_opp, profile, now, "Experience with nextjs required").outcome == P
    assert run(make_opp, profile, now, "We run postgres in production").outcome == P


@pytest.mark.parametrize(
    "text",
    [
        "Baz | Hardware Engineer | ONSITE San Jose",
        "Acme | Account Executive | Sales, quota carrying",
        "Recruiting coordinator for our people team",
    ],
)
def test_no_match_fails(make_opp, profile, now, text):
    r = run(make_opp, profile, now, text)
    assert r.outcome == F
    assert r.reason


def test_ai_keyword_is_case_sensitive(make_opp, profile, now):
    assert run(make_opp, profile, now, "We build AI products").outcome == P
    assert run(make_opp, profile, now, "Please email us, we wait a day").outcome == F
