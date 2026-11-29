import pytest
from pydantic import ValidationError

from app.contracts import (
    AiAssessment,
    Opportunity,
    ScoreBreakdown,
    UserProfile,
    default_profile,
)


def test_opportunity_validates_with_minimum_fields():
    opp = Opportunity(
        source_id="hackernews",
        source_url="https://news.ycombinator.com/item?id=1",
        title="Remote Python developer",
        description_text="Build APIs with FastAPI. Remote worldwide.",
        content_hash="abc123",
    )
    assert opp.status.value == "new"
    assert opp.ai.state.value == "pending"
    assert opp.score is None and opp.bucket is None
    assert opp.ghana_eligibility.value == "unknown"


def test_opportunity_requires_core_fields():
    with pytest.raises(ValidationError):
        Opportunity(source_id="hackernews")  # type: ignore[call-arg]


def test_score_breakdown_total_sums_all_parts():
    score = ScoreBreakdown(
        skill_match=30,
        work_type=15,
        eligibility_clarity=10,
        payment_clarity=5,
        freshness=10,
        seniority_fit=7,
        application_route=3,
    )
    assert score.total == 80
    assert ScoreBreakdown().total == 0


def test_score_breakdown_rejects_out_of_range_part():
    with pytest.raises(ValidationError):
        ScoreBreakdown(skill_match=31)


@pytest.mark.parametrize("bad", [-1, 101])
def test_fit_score_outside_0_100_is_rejected(bad):
    with pytest.raises(ValidationError):
        AiAssessment(fit_score=bad)


@pytest.mark.parametrize("good", [0, 50, 100])
def test_fit_score_inside_0_100_is_accepted(good):
    assert AiAssessment(fit_score=good).fit_score == good


def test_default_profile_is_valid():
    profile = default_profile()
    assert isinstance(profile, UserProfile)
    assert profile.base_country == "Ghana"
    assert "Python" in profile.skills
    assert profile.min_budget is None
