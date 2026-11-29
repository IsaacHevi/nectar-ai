"""Phase 4: evaluate Opportunities with Gemini. Public API: evaluate, evaluate_many.

Nothing here raises: every failure becomes an AiAssessment with a state and a reason.
"""
import json
import logging
import random
import re
from uuid import UUID

from app.contracts import (
    AiAssessment,
    AiState,
    GhanaEligibility,
    HardFilterResult,
    Opportunity,
    UserProfile,
    utcnow,
)
from app.evaluation.cache import EvalCache, make_key
from app.evaluation.config import load_config
from app.evaluation.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt, prepare_listing
from app.evaluation.provider import ProviderError, classify_error
from app.evaluation.quota import Quota
from app.evaluation.schema import GeminiOutput

__all__ = ["evaluate", "evaluate_many", "cache_key_for", "parse_output"]

log = logging.getLogger("nectar.evaluation")

MAX_INVALID_ATTEMPTS = 2      # first try + one retry
MAX_TRANSIENT_RETRIES = 2
ELIGIBILITY_KEYWORDS = (
    "ghana", "africa", "worldwide", "anywhere", "global", "any country", "all countries",
)


# ---------------------------------------------------------------- helpers
def cache_key_for(opp: Opportunity, profile: UserProfile) -> str:
    return make_key(opp.content_hash, profile.version, PROMPT_VERSION)


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def _unavailable(reason: str) -> AiAssessment:
    return AiAssessment(state=AiState.UNAVAILABLE, reason=reason)


def parse_output(raw: object) -> GeminiOutput:
    """Raw model text -> validated GeminiOutput. Raises ValueError on any problem."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("empty response")
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    return GeminiOutput.model_validate(json.loads(text))


def _backoff_delay(attempt: int) -> float:
    return min(30.0, 1.0 * (2 ** attempt)) + random.uniform(0.0, 0.5)


def _finalise(output: GeminiOutput, listing_text: str, model_name: str | None) -> AiAssessment:
    """Apply the evidence and eligibility rules, then fill metadata."""
    assessment = output.to_assessment()
    flags = list(assessment.risk_flags)

    listing_norm = _norm(listing_text)
    kept = []
    dropped = False
    for ev in assessment.evidence:
        quote = _norm(ev.quote)
        if quote and quote in listing_norm:
            kept.append(ev)
        else:
            dropped = True
    if dropped:
        flags.append("unverified_quote_removed")

    eligibility = assessment.ghana_eligibility
    if eligibility == GhanaEligibility.YES:
        supported = any(k in _norm(ev.quote) for ev in kept for k in ELIGIBILITY_KEYWORDS)
        if not supported:
            eligibility = GhanaEligibility.UNKNOWN
            flags.append("eligibility_unsupported")

    return assessment.model_copy(
        update={
            "evidence": kept,
            "ghana_eligibility": eligibility,
            "risk_flags": list(dict.fromkeys(flags)),
            "state": AiState.DONE,
            "model_name": model_name,
            "prompt_version": PROMPT_VERSION,
            "evaluated_at": utcnow(),
        }
    )


def _provider_unavailable_reason(provider: object) -> str | None:
    fn = getattr(provider, "unavailable_reason", None)
    return fn() if callable(fn) else None


def _cache_get(cache: EvalCache, key: str) -> AiAssessment | None:
    try:
        return cache.get(key)
    except Exception as exc:  # noqa: BLE001
        log.warning("cache read failed (%s)", type(exc).__name__)
        return None


def _cache_put(cache: EvalCache, key: str, assessment: AiAssessment) -> None:
    try:
        cache.put(key, assessment)
    except Exception as exc:  # noqa: BLE001
        log.warning("cache write failed (%s)", type(exc).__name__)


def _error_text(exc: BaseException) -> str:
    # Only our own (already redacted) messages are shown; for anything else, just the type.
    if isinstance(exc, ProviderError):
        return str(exc)
    return type(exc).__name__


# ---------------------------------------------------------------- core
async def _evaluate_core(
    opp: Opportunity,
    profile: UserProfile,
    provider,
    quota: Quota,
    cache: EvalCache,
    max_input_chars: int,
    allow_call: bool,
) -> tuple[AiAssessment, bool]:
    """Returns (assessment, whether a provider request was attempted)."""
    reason = _provider_unavailable_reason(provider)
    if reason:
        return _unavailable(reason), False

    key = cache_key_for(opp, profile)
    cached = _cache_get(cache, key)
    if cached is not None:
        return cached, False

    if not allow_call:
        return AiAssessment(state=AiState.PENDING), False
    if quota.stopped:
        return _unavailable(quota.stop_reason or "Gemini quota exhausted for this run"), False

    listing = prepare_listing(opp, max_input_chars)
    user_prompt = build_user_prompt(opp, profile, max_input_chars)
    model_name = getattr(provider, "model_name", None)

    called = False
    invalid_attempts = 0
    transient_retries = 0
    last_problem = "invalid output"

    while True:
        if not await quota.acquire():
            return _unavailable(quota.stop_reason or "Gemini daily request limit reached"), called
        called = True
        try:
            raw = await provider.generate(SYSTEM_PROMPT, user_prompt)
        except Exception as exc:  # noqa: BLE001 - classified below
            kind = classify_error(exc)
            if kind == "quota":
                quota.stop("Gemini quota exhausted (HTTP 429)")
                return _unavailable("Gemini quota exhausted (HTTP 429); stopping further calls this run"), called
            if kind == "transient":
                if transient_retries >= MAX_TRANSIENT_RETRIES:
                    return _unavailable(
                        f"Gemini temporarily unavailable after retries ({_error_text(exc)})"
                    ), called
                await quota.sleep(_backoff_delay(transient_retries))
                transient_retries += 1
                continue
            return _unavailable(f"Gemini request failed ({_error_text(exc)})"), called

        try:
            output = parse_output(raw)
        except ValueError as exc:
            invalid_attempts += 1
            last_problem = type(exc).__name__
            if invalid_attempts >= MAX_INVALID_ATTEMPTS:
                return AiAssessment(
                    state=AiState.FAILED,
                    reason=f"Gemini returned invalid output twice ({last_problem}); needs manual review",
                ), called
            continue

        result = _finalise(output, listing, model_name)
        _cache_put(cache, key, result)
        return result, called


# ---------------------------------------------------------------- public API
async def evaluate(
    opp: Opportunity,
    profile: UserProfile,
    provider,
    quota: Quota,
    cache: EvalCache,
    *,
    max_input_chars: int | None = None,
) -> AiAssessment:
    """Evaluate one opportunity. Never raises."""
    try:
        limit = max_input_chars if max_input_chars is not None else load_config().max_input_chars
        result, _ = await _evaluate_core(opp, profile, provider, quota, cache, limit, allow_call=True)
    except Exception as exc:  # noqa: BLE001
        log.error("unexpected evaluator error for %s (%s)", opp.id, type(exc).__name__)
        return AiAssessment(
            state=AiState.FAILED,
            reason=f"Unexpected evaluator error ({type(exc).__name__}); needs manual review",
        )
    log.info("evaluated %s -> %s", opp.id, result.state.value)
    return result


async def evaluate_many(
    opps: list[Opportunity],
    profile: UserProfile,
    provider,
    quota: Quota,
    cache: EvalCache,
    max_evals: int,
    *,
    max_input_chars: int | None = None,
) -> dict[UUID, AiAssessment]:
    """Evaluate every opp whose hard filter is PASS or REVIEW. Never raises.

    - FAIL (or unset) opps are skipped and do not appear in the result.
    - Cache hits are free and do not count toward `max_evals`.
    - Once `max_evals` provider-backed evaluations have started, the rest stay PENDING.
    - If quota is hit (429, stop(), or daily cap), the rest become UNAVAILABLE.
    """
    results: dict[UUID, AiAssessment] = {}
    halted: AiAssessment | None = None
    started = 0
    consecutive_unavailable = 0

    try:
        limit = max_input_chars if max_input_chars is not None else load_config().max_input_chars
    except Exception:  # noqa: BLE001
        limit = 6000

    for opp in opps:
        if opp.hard_filter_result not in (HardFilterResult.PASS, HardFilterResult.REVIEW):
            continue
        try:
            allow = halted is None and started < max_evals
            result, called = await _evaluate_core(
                opp, profile, provider, quota, cache, limit, allow_call=allow
            )
            if result.state == AiState.PENDING and halted is not None:
                result = halted
        except Exception as exc:  # noqa: BLE001
            log.error("unexpected evaluator error for %s (%s)", opp.id, type(exc).__name__)
            result, called = (
                AiAssessment(
                    state=AiState.FAILED,
                    reason=f"Unexpected evaluator error ({type(exc).__name__}); needs manual review",
                ),
                False,
            )
        results[opp.id] = result

        if called:
            started += 1
        if result.state == AiState.UNAVAILABLE and halted is None:
            if quota.exhausted:
                halted = result
            elif called:
                consecutive_unavailable += 1
                if consecutive_unavailable >= 2:
                    halted = result
        elif result.state in (AiState.DONE, AiState.FAILED):
            consecutive_unavailable = 0

    log.info("evaluate_many: %d results, %d provider-backed", len(results), started)
    return results
