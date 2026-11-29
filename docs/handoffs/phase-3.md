# Phase 3 handoff: hard filters

## Files
__init__.py
__pycache__
_common.py
freshness.py
ghana.py
open_status.py
paid.py
pay_to_apply.py
relevance.py
remote.py
run_filters.py
test_filters_freshness.py
test_filters_ghana.py
test_filters_open_status.py
test_filters_paid.py
test_filters_pay_to_apply.py
test_filters_relevance.py
test_filters_remote.py
test_filters_run_filters.py

## Public functions
backend/app/filtering/freshness.py:13:def _fmt(delta: timedelta) -> str:
backend/app/filtering/freshness.py:20:def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
backend/app/filtering/pay_to_apply.py:38:def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
backend/app/filtering/remote.py:36:def _negated(text: str, m: re.Match[str]) -> bool:
backend/app/filtering/remote.py:40:def _interview_context(text: str, m: re.Match[str]) -> bool:
backend/app/filtering/remote.py:45:def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
backend/app/filtering/_common.py:22:def as_utc(dt: datetime) -> datetime:
backend/app/filtering/_common.py:29:def dedupe(items: list[str]) -> list[str]:
backend/app/filtering/_common.py:40:def make_result(
backend/app/filtering/_common.py:54:def window(text: str, start: int, end: int, before: int = 25, after: int = 0) -> str:
backend/app/filtering/_common.py:65:def is_negated_before(text: str, m: re.Match[str]) -> bool:
backend/app/filtering/_common.py:71:def overlaps(span: tuple[int, int], spans: list[tuple[int, int]]) -> bool:
backend/app/filtering/ghana.py:100:def _excluded_country_hit(text: str, country: str) -> str | None:
backend/app/filtering/ghana.py:114:def _is_ghana_or_africa(place: str) -> bool:
backend/app/filtering/ghana.py:119:def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
backend/app/filtering/open_status.py:27:def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
backend/app/filtering/paid.py:54:def _fails(text: str) -> list[tuple[str, re.Match[str]]]:
backend/app/filtering/paid.py:67:def _pays(text: str, fail_spans: list[tuple[int, int]]) -> list[re.Match[str]]:
backend/app/filtering/paid.py:82:def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
backend/app/filtering/run_filters.py:19:def run_filters(
backend/app/filtering/relevance.py:43:def _term_regex(term: str) -> re.Pattern[str]:
backend/app/filtering/relevance.py:49:def _skill_terms(skill: str) -> list[str]:
backend/app/filtering/relevance.py:54:def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:

## Run tests
cd /Users/isaachevi/Desktop/nectar-ai/backend && source .venv/bin/activate && pytest
