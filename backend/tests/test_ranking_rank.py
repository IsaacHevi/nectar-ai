from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.contracts import (
    AiAssessment, AiState, Bucket, FilterOutcome, FilterResult, HardFilterResult,
    Opportunity, WorkType, default_profile,
)
from app.ranking.rank import rank
from app.ranking.score import score_opportunity

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
PROFILE = default_profile()
_counter = [0]


def _filters(paid="pass", ghana="pass", remote="pass"):
    return [
        FilterResult(filter_name=n, outcome=FilterOutcome(v), reason="test")
        for n, v in (("paid", paid), ("ghana", ghana), ("remote", remote))
    ]


def make(**overrides) -> Opportunity:
    _counter[0] += 1
    n = _counter[0]
    base = dict(
        source_id="hackernews",
        source_item_id=str(n),
        source_url=f"https://news.ycombinator.com/item?id={n}",
        title=f"Post {n}",
        description_text="Apply: https://acme.com/jobs/1",
        content_hash=f"hash-{n}",
        posted_at=NOW - timedelta(hours=5),
        work_type=WorkType.CONTRACT,
        budget_min=Decimal("100000"),
        filter_results=_filters(),
        hard_filter_result=HardFilterResult.PASS,
        ai=AiAssessment(state=AiState.DONE, skills=["Python"], matched_skills=["Python"]),
    )
    base.update(overrides)
    return Opportunity(**base)


def strong(**kw):
    return make(**kw)


def possible(**kw):
    return make(hard_filter_result=HardFilterResult.REVIEW, **kw)


def low(**kw):
    base = dict(
        description_text="Plain words only here and nothing else to see.",
        ai=AiAssessment(state=AiState.PENDING), filter_results=[],
        work_type=WorkType.UNKNOWN, budget_min=None,
        posted_at=NOW - timedelta(days=60),
    )
    base.update(kw)
    return make(**base)


def excluded(**kw):
    return make(hard_filter_result=HardFilterResult.FAIL, **kw)


def total(o):
    return o.score.total


# g) bucket order, regardless of input order or score
def test_rank_orders_strong_possible_low_excluded():
    s, p, l, e = strong(), possible(), low(), excluded()
    ranked = rank([e, l, p, s], PROFILE, NOW)
    assert [o.bucket for o in ranked] == [Bucket.STRONG, Bucket.POSSIBLE, Bucket.LOW, Bucket.EXCLUDED]
    assert [o.id for o in ranked] == [s.id, p.id, l.id, e.id]


def test_excluded_with_top_score_never_outranks_non_excluded():
    e = excluded()                 # scores 100 but is excluded
    l = low()                      # scores far lower
    ranked = rank([e, l], PROFILE, NOW)
    assert total(ranked[1]) > total(ranked[0])
    assert ranked[0].id == l.id and ranked[1].id == e.id


# g) ties: score desc, then newest, None last
def test_ties_broken_by_score_then_newest_with_undated_last():
    newer = strong(posted_at=NOW - timedelta(hours=5))
    older = strong(posted_at=NOW - timedelta(hours=60))
    lower = strong(ai=AiAssessment(state=AiState.DONE, skills=["Python"], matched_skills=["Python"],
                                   missing_requirements=["a", "b"]))        # 96
    dated_93 = strong(budget_min=None)                                      # 93, dated
    undated_93 = strong(posted_at=None)                                     # 93, undated

    ranked = rank([undated_93, dated_93, lower, older, newer], PROFILE, NOW)
    totals = [total(o) for o in ranked]
    assert totals == [100, 100, 96, 93, 93]
    assert [o.id for o in ranked] == [newer.id, older.id, lower.id, dated_93.id, undated_93.id]


def test_rank_is_stable_for_complete_ties():
    same_time = NOW - timedelta(hours=5)
    items = [strong(posted_at=same_time) for _ in range(3)]
    ranked = rank(items, PROFILE, NOW)
    assert [o.id for o in ranked] == [i.id for i in items]


def test_rank_does_not_mutate_inputs():
    items = [low(), strong(), excluded()]
    snapshot = [(o.id, o.score, o.bucket) for o in items]
    order = [o.id for o in items]
    ranked = rank(items, PROFILE, NOW)
    assert [o.id for o in items] == order
    assert [(o.id, o.score, o.bucket) for o in items] == snapshot
    assert all(o.score is None and o.bucket is None for o in items)
    assert all(o.score is not None and o.bucket is not None for o in ranked)


def test_rank_scores_match_score_opportunity():
    items = [strong(), possible(), low(), excluded()]
    for o in rank(items, PROFILE, NOW):
        original = next(i for i in items if i.id == o.id)
        breakdown, bucket = score_opportunity(original, PROFILE, NOW)
        assert o.score.total == breakdown.total and o.bucket == bucket


def test_rank_empty_list():
    assert rank([], PROFILE, NOW) == []


def test_naive_and_aware_posted_at_sort_together():
    aware = strong(posted_at=NOW - timedelta(hours=5))
    naive = strong(posted_at=(NOW - timedelta(hours=2)).replace(tzinfo=None))
    ranked = rank([aware, naive], PROFILE, NOW)
    assert [o.id for o in ranked] == [naive.id, aware.id]
