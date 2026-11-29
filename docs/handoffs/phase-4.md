# Phase 4 handoff: Gemini evaluator

## Files
__init__.py
__pycache__
cache.py
config.py
evaluator.py
prompt.py
provider.py
quota.py
schema.py
test_evaluation_evaluator.py
test_evaluation_live.py
test_evaluation_provider.py
test_evaluation_quota.py

## Public functions
backend/app/evaluation/config.py:19:def _load_dotenv_once() -> None:
backend/app/evaluation/config.py:31:def _int(env: Mapping[str, str], name: str, default: int) -> int:
backend/app/evaluation/config.py:43:class EvalConfig:
backend/app/evaluation/config.py:61:def load_config(env: Mapping[str, str] | None = None) -> EvalConfig:
backend/app/evaluation/provider.py:20:class ProviderError(Exception):
backend/app/evaluation/provider.py:25:class ProviderQuotaError(ProviderError):
backend/app/evaluation/provider.py:30:class ProviderTransientError(ProviderError):
backend/app/evaluation/provider.py:38:def redact(text: str, secret: str | None = None) -> str:
backend/app/evaluation/provider.py:45:def classify_error(exc: BaseException) -> str:
backend/app/evaluation/provider.py:75:def _wrap(exc: BaseException, secret: str | None) -> ProviderError:
backend/app/evaluation/provider.py:84:class GeminiProvider(Protocol):
backend/app/evaluation/provider.py:97:class GenAIProvider:
backend/app/evaluation/provider.py:165:class MockProvider:
backend/app/evaluation/quota.py:19:def _utc_today() -> str:
backend/app/evaluation/quota.py:23:class Quota:
backend/app/evaluation/cache.py:9:def open_db(db_path: str | Path) -> sqlite3.Connection:
backend/app/evaluation/cache.py:16:def make_key(content_hash: str, profile_version: int, prompt_version: str) -> str:
backend/app/evaluation/cache.py:22:class EvalCache:
backend/app/evaluation/prompt.py:43:def prepare_listing(opp: Opportunity, max_chars: int) -> str:
backend/app/evaluation/prompt.py:54:def _profile_summary(profile: UserProfile) -> str:
backend/app/evaluation/prompt.py:65:def build_user_prompt(opp: Opportunity, profile: UserProfile, max_chars: int = 6000) -> str:
backend/app/evaluation/evaluator.py:39:def cache_key_for(opp: Opportunity, profile: UserProfile) -> str:
backend/app/evaluation/evaluator.py:43:def _norm(text: str) -> str:
backend/app/evaluation/evaluator.py:47:def _unavailable(reason: str) -> AiAssessment:
backend/app/evaluation/evaluator.py:51:def parse_output(raw: object) -> GeminiOutput:
backend/app/evaluation/evaluator.py:61:def _backoff_delay(attempt: int) -> float:
backend/app/evaluation/evaluator.py:65:def _finalise(output: GeminiOutput, listing_text: str, model_name: str | None) -> AiAssessment:
backend/app/evaluation/evaluator.py:102:def _provider_unavailable_reason(provider: object) -> str | None:
backend/app/evaluation/evaluator.py:107:def _cache_get(cache: EvalCache, key: str) -> AiAssessment | None:
backend/app/evaluation/evaluator.py:115:def _cache_put(cache: EvalCache, key: str, assessment: AiAssessment) -> None:
backend/app/evaluation/evaluator.py:122:def _error_text(exc: BaseException) -> str:
backend/app/evaluation/evaluator.py:130:async def _evaluate_core(
backend/app/evaluation/evaluator.py:202:async def evaluate(
backend/app/evaluation/evaluator.py:225:async def evaluate_many(
backend/app/evaluation/schema.py:25:class EvidenceItem(BaseModel):
backend/app/evaluation/schema.py:31:class GeminiOutput(BaseModel):

## Run tests
cd /Users/isaachevi/Desktop/nectar-ai/backend && source .venv/bin/activate && pytest
