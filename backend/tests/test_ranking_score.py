import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.contracts import (
    AiAssessment, AiState, Bucket, FilterOutcome, FilterResult, HardFilterResult,
    Opportunity, WorkType, default_profile,
)
from app.ranking.score import apply_score, score_opportunity

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
PROFILE = default_profile()


def filters(paid="pass", ghana="pass", remote="pass"):
    out = []
    for name, val in (("paid", paid), ("ghana", ghana), ("remote", remote)):
        if val is not None:
            out.append(FilterResult(filter_name=name, outcome=FilterOutcome(val), reason="test"))
    return out


def perfect(**overrides) -> Opportunity:
    """All filters pass, AI done with every skill matched, fresh, budget, apply link."""
    base = dict(
        source_id="hackernews",
        source_item_id="1",
        source_url="https://news.ycombinator.com/item?id=1",
        title="Acme | Senior Backend Engineer | REMOTE",
        description_text="Acme | Senior Backend Engineer | REMOTE\n\nApply: https://acme.com/jobs/1",
        content_hash="hash-1",
        posted_at=NOW - timedelta(hours=5),
        work_type=WorkType.CONTRACT,
        budget_min=Decimal("100000"),
        budget_currency="USD",
        filter_results=filters(),
        hard_filter_result=HardFilterResult.PASS,
        ai=AiAssessment(
            state=AiState.DONE,
            skills=["Python", "FastAPI"],
            matched_skills=["Python", "FastAPI"],
            missing_requirements=[],
        ),
    )
    base.update(overrides)
    return Opportunity(**base)


def comp(opp, now=NOW, profile=PROFILE):
    return score_opportunity(opp, profile, now)[0]


# a) perfect post
def test_perfect_post_is_strong_and_within_100():
    breakdown, bucket = score_opportunity(perfect(), PROFILE, NOW)
    assert bucket == Bucket.STRONG
    assert breakdown.total <= 100
    assert breakdown.total == 100


# b) hard FAIL always excluded
def test_hard_fail_is_excluded_whatever_the_score():
    breakdown, bucket = score_opportunity(
        perfect(hard_filter_result=HardFilterResult.FAIL), PROFILE, NOW
    )
    assert breakdown.total == 100
    assert bucket == Bucket.EXCLUDED


# c) unknown ghana + REVIEW -> POSSIBLE even with a high score
def test_review_with_unknown_ghana_is_possible_despite_high_score():
    opp = perfect(
        filter_results=filters(ghana="unknown"),
        hard_filter_result=HardFilterResult.REVIEW,
    )
    breakdown, bucket = score_opportunity(opp, PROFILE, NOW)
    assert breakdown.total >= PROFILE.strong_threshold
    assert bucket == Bucket.POSSIBLE


# d) AI pending still works
def test_ai_pending_still_returns_valid_score_and_bucket():
    opp = perfect(
        ai=AiAssessment(state=AiState.PENDING),
        description_text="We use Python and FastAPI. Apply: https://acme.com/jobs/1",
    )
    breakdown, bucket = score_opportunity(opp, PROFILE, NOW)
    assert breakdown.skill_match == 12  # Python + FastAPI via keywords
    assert breakdown.seniority_fit == 5
    assert 0 <= breakdown.total <= 100
    assert bucket in set(Bucket)


def test_ai_unavailable_and_failed_fields_are_ignored():
    for state in (AiState.UNAVAILABLE, AiState.FAILED):
        opp = perfect(
            ai=AiAssessment(
                state=state, skills=["Python"], matched_skills=["Python"],
                missing_requirements=["a", "b", "c"], application_url="https://x.io",
                budget_min=Decimal("5"), work_type=WorkType.FULL_TIME,
            ),
            description_text="Nothing relevant here at all, just plain words and more words.",
            application_url=None, budget_min=None,
            work_type=WorkType.UNKNOWN,
        )
        b = comp(opp)
        assert b.skill_match == 0
        assert b.seniority_fit == 5
        assert b.application_route == 0
        assert b.payment_clarity == 8   # paid pass, AI budget ignored
        assert b.work_type == 5         # AI work type ignored


# e) caps hold on random-ish inputs
def test_every_component_stays_within_its_cap():
    rng = random.Random(1234)
    descriptions = [
        "",
        "Python FastAPI Postgres MongoDB React Next.js Node.js TypeScript JavaScript LLM AI agents "
        "workflow automation RESTful https://a.io me@a.io",
        "nothing relevant",
    ]
    outcomes = ["pass", "fail", "unknown", None]
    for _ in range(400):
        n_skills = rng.randint(0, 6)
        ai = AiAssessment(
            state=rng.choice(list(AiState)),
            skills=[f"s{i}" for i in range(n_skills)],
            matched_skills=[f"s{i}" for i in range(rng.randint(0, 9))],  # may exceed skills
            missing_requirements=["m"] * rng.randint(0, 12),
            work_type=rng.choice(list(WorkType)),
            budget_max=rng.choice([None, Decimal("10")]),
        )
        opp = perfect(
            description_text=rng.choice(descriptions) or "x" * 20,
            posted_at=rng.choice([None, NOW + timedelta(hours=3), NOW - timedelta(hours=rng.randint(0, 5000))]),
            work_type=rng.choice(list(WorkType)),
            budget_min=rng.choice([None, Decimal("1")]),
            application_url=rng.choice([None, "https://x.io"]),
            filter_results=filters(rng.choice(outcomes), rng.choice(outcomes), rng.choice(outcomes)),
            hard_filter_result=rng.choice([None, *list(HardFilterResult)]),
            ai=ai,
        )
        b, bucket = score_opportunity(opp, PROFILE, NOW)
        assert 0 <= b.skill_match <= 30
        assert 0 <= b.work_type <= 15
        assert 0 <= b.eligibility_clarity <= 15
        assert 0 <= b.payment_clarity <= 15
        assert 0 <= b.freshness <= 10
        assert 0 <= b.seniority_fit <= 10
        assert 0 <= b.application_route <= 5
        assert 0 <= b.total <= 100
        assert bucket in set(Bucket)


# f) posted_at None
def test_posted_at_none_gives_freshness_3():
    assert comp(perfect(posted_at=None)).freshness == 3


def test_freshness_bands():
    def f(**delta):
        return comp(perfect(posted_at=NOW - timedelta(**delta))).freshness
    assert f(hours=72) == 10
    assert f(hours=73) == 8
    assert f(days=7) == 8
    assert f(days=8) == 6
    assert f(days=14) == 6
    assert f(days=15) == 4
    assert f(days=31) == 4
    assert f(days=32) == 1


def test_naive_datetimes_are_treated_as_utc():
    naive_now = datetime(2026, 11, 29, 12, 0)
    opp = perfect(posted_at=datetime(2026, 11, 29, 1, 0))
    assert comp(opp, now=naive_now).freshness == 10


def test_skill_match_ai_ratio_and_rounding():
    def sm(skills, matched):
        return comp(perfect(ai=AiAssessment(state=AiState.DONE, skills=skills, matched_skills=matched))).skill_match
    assert sm(["a", "b", "c"], ["a", "b"]) == 20
    assert sm(["a", "b", "c", "d"], ["a"]) == 8       # 7.5 rounds half up
    assert sm(["a", "b", "c", "d"], ["a", "b", "c"]) == 23  # 22.5 rounds half up
    assert sm(["a"], ["a", "b", "c"]) == 30           # capped
    assert sm(["a", "b"], []) == 0


def test_skill_match_keyword_fallback_whole_words_and_aliases():
    pending = AiAssessment(state=AiState.PENDING)
    text = "Python and FastAPI with Postgres. Reactive systems, no frameworks."
    assert comp(perfect(ai=pending, description_text=text)).skill_match == 18  # not React
    many = "python fastapi postgres mongo nextjs nodejs typescript javascript react"
    assert comp(perfect(ai=pending, description_text=many)).skill_match == 30  # capped
    assert comp(perfect(ai=pending, description_text="PYTHON, python3")).skill_match == 6  # once, any case


def test_ai_done_with_empty_skills_falls_back_to_keywords():
    ai = AiAssessment(state=AiState.DONE, skills=[], matched_skills=[])
    opp = perfect(ai=ai, description_text="We need Python and Node.js engineers, remote.")
    assert comp(opp).skill_match == 12


def test_work_type_points():
    assert comp(perfect(work_type=WorkType.CONTRACT)).work_type == 15
    assert comp(perfect(work_type=WorkType.UNKNOWN, ai=AiAssessment(state=AiState.PENDING))).work_type == 5
    narrow = PROFILE.model_copy(update={"opportunity_types": [WorkType.FREELANCE]}) \
        if hasattr(PROFILE, "model_copy") else PROFILE.copy(update={"opportunity_types": [WorkType.FREELANCE]})
    assert comp(perfect(work_type=WorkType.FULL_TIME), profile=narrow).work_type == 0
    # unknown on the opportunity -> AI value used when DONE
    ai = AiAssessment(state=AiState.DONE, work_type=WorkType.FREELANCE, skills=["a"], matched_skills=["a"])
    assert comp(perfect(work_type=WorkType.UNKNOWN, ai=ai)).work_type == 15
    assert comp(perfect(work_type=WorkType.UNKNOWN, ai=ai), profile=narrow).work_type == 15
    ai2 = AiAssessment(state=AiState.DONE, work_type=WorkType.BOUNTY, skills=["a"], matched_skills=["a"])
    assert comp(perfect(work_type=WorkType.UNKNOWN, ai=ai2), profile=narrow).work_type == 0


def test_eligibility_clarity_points():
    assert comp(perfect(filter_results=filters("pass", "pass", "pass"))).eligibility_clarity == 15
    assert comp(perfect(filter_results=filters("pass", "unknown", "unknown"))).eligibility_clarity == 5
    assert comp(perfect(filter_results=filters("pass", "fail", "fail"))).eligibility_clarity == 0
    assert comp(perfect(filter_results=[])).eligibility_clarity == 5  # missing == unknown
    assert comp(perfect(filter_results=filters(ghana="pass", remote=None))).eligibility_clarity == 12


def test_payment_clarity_points_no_currency_comparison():
    assert comp(perfect()).payment_clarity == 15
    assert comp(perfect(budget_min=None)).payment_clarity == 8
    assert comp(perfect(filter_results=filters(paid="unknown"))).payment_clarity == 2
    assert comp(perfect(filter_results=filters(paid=None))).payment_clarity == 2
    assert comp(perfect(filter_results=filters(paid="fail"))).payment_clarity == 0
    # a budget in any currency counts; none is converted or compared
    assert comp(perfect(budget_currency="GHS")).payment_clarity == 15
    ai_budget = AiAssessment(state=AiState.DONE, budget_max=Decimal("90"), skills=["a"], matched_skills=["a"])
    assert comp(perfect(budget_min=None, ai=ai_budget)).payment_clarity == 15


def test_seniority_fit():
    def sf(n, state=AiState.DONE):
        return comp(perfect(ai=AiAssessment(state=state, missing_requirements=["m"] * n))).seniority_fit
    assert sf(0) == 10
    assert sf(3) == 4
    assert sf(6) == 0
    assert sf(0, AiState.PENDING) == 5


def test_application_route():
    plain = "Plain text with no contact details at all in it."
    pending = AiAssessment(state=AiState.PENDING)
    assert comp(perfect(description_text=plain, ai=pending)).application_route == 0
    assert comp(perfect(description_text=plain, ai=pending, application_url="https://a.io")).application_route == 5
    assert comp(perfect(description_text="Email jobs@acme.com today", ai=pending)).application_route == 5
    assert comp(perfect(description_text="Apply at https://acme.com/x", ai=pending)).application_route == 5
    done = AiAssessment(state=AiState.DONE, application_url="https://b.io", skills=["a"], matched_skills=["a"])
    assert comp(perfect(description_text=plain, ai=done)).application_route == 5
    unavailable = AiAssessment(state=AiState.UNAVAILABLE, application_url="https://b.io")
    assert comp(perfect(description_text=plain, ai=unavailable)).application_route == 0


# h) apply_score does not mutate
def test_apply_score_returns_copy_and_leaves_original_unchanged():
    original = perfect()
    before = original.model_dump() if hasattr(original, "model_dump") else original.dict()
    result = apply_score(original, PROFILE, NOW)
    after = original.model_dump() if hasattr(original, "model_dump") else original.dict()
    assert result is not original
    assert original.score is None and original.bucket is None
    assert before == after
    assert result.score is not None and result.bucket == Bucket.STRONG
    assert result.id == original.id and result.title == original.title


# i) thresholds respected
def test_thresholds_respected_when_profile_changes():
    opp = perfect(
        budget_min=None,                                      # -7
        posted_at=NOW - timedelta(days=10),                   # -4
        ai=AiAssessment(state=AiState.DONE, skills=["Python"], matched_skills=["Python"],
                        missing_requirements=["one"]),        # -2
    )
    total = comp(opp).total
    assert 80 <= total < 90
    assert score_opportunity(opp, PROFILE, NOW)[1] == Bucket.STRONG
    strict = PROFILE.model_copy(update={"strong_threshold": 90}) \
        if hasattr(PROFILE, "model_copy") else PROFILE.copy(update={"strong_threshold": 90})
    assert score_opportunity(opp, strict, NOW)[1] == Bucket.POSSIBLE
    new = {"strong_threshold": 98, "possible_threshold": 95}
    stricter = PROFILE.model_copy(update=new) if hasattr(PROFILE, "model_copy") else PROFILE.copy(update=new)
    assert score_opportunity(opp, stricter, NOW)[1] == Bucket.LOW


def test_bucket_rules_for_pass_review_none():
    low_text = "Plain words only here and nothing else to see."
    low = perfect(
        description_text=low_text, ai=AiAssessment(state=AiState.PENDING),
        filter_results=[], work_type=WorkType.UNKNOWN, budget_min=None,
        posted_at=NOW - timedelta(days=60),
    )
    assert comp(low).total < PROFILE.possible_threshold
    assert score_opportunity(low, PROFILE, NOW)[1] == Bucket.LOW
    review = low.model_copy(update={"hard_filter_result": HardFilterResult.REVIEW}) \
        if hasattr(low, "model_copy") else low.copy(update={"hard_filter_result": HardFilterResult.REVIEW})
    assert score_opportunity(review, PROFILE, NOW)[1] == Bucket.POSSIBLE
    # no hard filter result yet: never STRONG, even with a perfect score
    unfiltered = perfect(hard_filter_result=None)
    assert score_opportunity(unfiltered, PROFILE, NOW)[1] == Bucket.POSSIBLE
