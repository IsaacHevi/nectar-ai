import pytest

from app.evaluation import GenAIProvider, load_config
from app.evaluation.provider import (
    ProviderError,
    ProviderQuotaError,
    ProviderTransientError,
    classify_error,
    redact,
)
from helpers import FakeApiError, run


def test_classify_error():
    assert classify_error(FakeApiError(429)) == "quota"
    assert classify_error(FakeApiError(503)) == "transient"
    assert classify_error(FakeApiError(500)) == "transient"
    assert classify_error(FakeApiError(400)) == "fatal"
    assert classify_error(FakeApiError(403)) == "fatal"
    assert classify_error(RuntimeError("429 Too Many Requests")) == "quota"
    assert classify_error(RuntimeError("RESOURCE_EXHAUSTED")) == "quota"
    assert classify_error(ConnectionError("reset")) == "transient"
    assert classify_error(TimeoutError()) == "transient"
    assert classify_error(ValueError("weird")) == "fatal"
    assert classify_error(ProviderQuotaError("x")) == "quota"
    assert classify_error(ProviderTransientError("x")) == "transient"
    assert classify_error(ProviderError("x")) == "fatal"


def test_redact_removes_key():
    assert "SECRET123" not in redact("failed for key SECRET123 here", "SECRET123")
    assert "AIzaSyA1234567890abcdefghijklmnopqrstuv" not in redact(
        "bad key AIzaSyA1234567890abcdefghijklmnopqrstuv", None
    )


def test_provider_repr_hides_key():
    assert "SECRET123" not in repr(GenAIProvider("SECRET123", "some-model"))
    assert "SECRET123" not in repr(load_config({"GEMINI_API_KEY": "SECRET123", "GEMINI_MODEL": "m"}))


def test_provider_reports_missing_config():
    assert GenAIProvider(None, "m").unavailable_reason() == (
        "Gemini is not configured: set GEMINI_API_KEY in backend/.env"
    )
    assert "GEMINI_MODEL" in GenAIProvider("k", None).unavailable_reason()
    assert GenAIProvider("k", "m").unavailable_reason() is None
    with pytest.raises(ProviderError):
        run(GenAIProvider(None, None).generate("s", "u"))


def test_config_defaults_and_overrides():
    cfg = load_config({})
    assert (cfg.rpm, cfg.rpd, cfg.max_evals_per_scan, cfg.max_input_chars) == (10, 200, 50, 6000)
    assert cfg.missing() == ["GEMINI_API_KEY", "GEMINI_MODEL"]
    cfg = load_config({"GEMINI_RPM": "5", "GEMINI_RPD": "bad", "MAX_INPUT_CHARS": "1000",
                       "MAX_GEMINI_EVALUATIONS_PER_SCAN": "7"})
    assert (cfg.rpm, cfg.rpd, cfg.max_evals_per_scan, cfg.max_input_chars) == (5, 200, 7, 1000)
