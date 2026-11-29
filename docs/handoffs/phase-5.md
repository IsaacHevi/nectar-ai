# Phase 5 handoff: ranking

## Files
__init__.py
__pycache__
rank.py
score.py
test_ranking_rank.py
test_ranking_score.py

## Public functions
backend/app/ranking/rank.py:10:def _timestamp(dt: datetime) -> float:
backend/app/ranking/rank.py:16:def _sort_key(opp: Opportunity) -> tuple[int, int, int, float]:
backend/app/ranking/rank.py:27:def rank(opps: list[Opportunity], profile: UserProfile, now: datetime) -> list[Opportunity]:
backend/app/ranking/score.py:53:def _aware(dt: datetime) -> datetime:
backend/app/ranking/score.py:58:def _ai_done(opp: Opportunity) -> bool:
backend/app/ranking/score.py:62:def _clamp(value: int, cap: int) -> int:
backend/app/ranking/score.py:67:def _skill_pattern(skill: str) -> re.Pattern[str]:
backend/app/ranking/score.py:74:def _filter_outcome(opp: Opportunity, name: str) -> FilterOutcome:
backend/app/ranking/score.py:85:def _skill_match(opp: Opportunity, profile: UserProfile) -> int:
backend/app/ranking/score.py:96:def _work_type(opp: Opportunity, profile: UserProfile) -> int:
backend/app/ranking/score.py:105:def _eligibility_clarity(opp: Opportunity) -> int:
backend/app/ranking/score.py:111:def _has_budget(opp: Opportunity) -> bool:
backend/app/ranking/score.py:117:def _payment_clarity(opp: Opportunity) -> int:
backend/app/ranking/score.py:126:def _freshness(opp: Opportunity, now: datetime) -> int:
backend/app/ranking/score.py:141:def _seniority_fit(opp: Opportunity) -> int:
backend/app/ranking/score.py:147:def _application_route(opp: Opportunity) -> int:
backend/app/ranking/score.py:157:def _bucket(opp: Opportunity, profile: UserProfile, total: int) -> Bucket:
backend/app/ranking/score.py:169:def score_opportunity(
backend/app/ranking/score.py:184:def apply_score(opp: Opportunity, profile: UserProfile, now: datetime) -> Opportunity:

## Run tests
cd /Users/isaachevi/Desktop/nectar-ai/backend && source .venv/bin/activate && pytest
