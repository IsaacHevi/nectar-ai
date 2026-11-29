"""Gemini providers.

- GeminiProvider: the protocol the evaluator depends on.
- GenAIProvider: real implementation using the official `google-genai` SDK
  (`from google import genai`). The SDK is imported lazily, so importing this
  module never needs the package or a key.
- MockProvider: scripted responses for offline tests.

The API key is never logged, returned, or included in error messages.
"""
import asyncio
import re
from typing import Any, Awaitable, Callable, Protocol, runtime_checkable

from app.evaluation.config import EvalConfig
from app.evaluation.schema import GeminiOutput


# ---------------------------------------------------------------- errors
class ProviderError(Exception):
    """Non-retryable provider failure (bad key, bad model name, SDK missing...)."""
    kind = "fatal"


class ProviderQuotaError(ProviderError):
    """HTTP 429 / quota exhausted."""
    kind = "quota"


class ProviderTransientError(ProviderError):
    """5xx / timeout / network error: worth retrying."""
    kind = "transient"


_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{20,}")


def redact(text: str, secret: str | None = None) -> str:
    """Remove the API key (and anything shaped like a Google API key) from text."""
    if secret:
        text = text.replace(secret, "[redacted]")
    return _KEY_PATTERN.sub("[redacted]", text)


def classify_error(exc: BaseException) -> str:
    """Return "quota", "transient" or "fatal" for any exception."""
    if isinstance(exc, ProviderError):
        return exc.kind

    code = getattr(exc, "code", None)
    if not isinstance(code, int):
        code = getattr(exc, "status_code", None)
    if not isinstance(code, int):
        code = getattr(getattr(exc, "response", None), "status_code", None)
    if isinstance(code, int):
        if code == 429:
            return "quota"
        if code == 408 or code >= 500:
            return "transient"
        return "fatal"

    status = str(getattr(exc, "status", "") or "").upper()
    message = str(exc).lower()
    if status == "RESOURCE_EXHAUSTED" or "resource_exhausted" in message or "429" in message:
        return "quota"

    module = type(exc).__module__ or ""
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionError, OSError)) or module.startswith(
        ("httpx", "httpcore", "aiohttp")
    ):
        return "transient"
    return "fatal"


def _wrap(exc: BaseException, secret: str | None) -> ProviderError:
    kind = classify_error(exc)
    message = redact(f"{type(exc).__name__}: {exc}", secret)[:300]
    cls = {"quota": ProviderQuotaError, "transient": ProviderTransientError}.get(kind, ProviderError)
    return cls(message)


# ---------------------------------------------------------------- protocol
@runtime_checkable
class GeminiProvider(Protocol):
    model_name: str | None

    def unavailable_reason(self) -> str | None:
        """A human-readable reason the provider can't be used (e.g. missing key), else None."""
        ...

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Return the model's raw JSON text. May raise (see classify_error)."""
        ...


# ---------------------------------------------------------------- real provider
class GenAIProvider:
    def __init__(self, api_key: str | None, model: str | None, *, client: Any = None):
        self._api_key = api_key or None
        self._model = model or None
        self._client = client

    @classmethod
    def from_config(cls, config: EvalConfig) -> "GenAIProvider":
        return cls(config.api_key, config.model)

    def __repr__(self) -> str:  # never show the key
        return f"GenAIProvider(model={self._model!r})"

    @property
    def model_name(self) -> str | None:
        return self._model

    def unavailable_reason(self) -> str | None:
        missing = []
        if not self._api_key:
            missing.append("GEMINI_API_KEY")
        if not self._model:
            missing.append("GEMINI_MODEL")
        if missing:
            return "Gemini is not configured: set " + " and ".join(missing) + " in backend/.env"
        return None

    def _sdk(self) -> tuple[Any, Any]:
        try:
            from google import genai
            from google.genai import types
        except ImportError:
            raise ProviderError(
                "The google-genai package is not installed; run: pip install -r requirements.txt"
            ) from None
        if self._client is None:
            self._client = genai.Client(api_key=self._api_key)
        return self._client, types

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        reason = self.unavailable_reason()
        if reason:
            raise ProviderError(reason)
        client, types = self._sdk()
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=GeminiOutput,
            temperature=0.0,
        )
        try:
            response = await client.aio.models.generate_content(
                model=self._model,
                contents=user_prompt,
                config=config,
            )
        except Exception as exc:  # noqa: BLE001 - re-raised as a typed, redacted error
            raise _wrap(exc, self._api_key) from None
        try:
            return response.text or ""
        except Exception:  # noqa: BLE001 - blocked/empty candidates
            return ""


# ---------------------------------------------------------------- mock provider
MockResponse = str | BaseException | Callable[[str], str]


class MockProvider:
    """Scripted provider for tests.

    `responses` are consumed in order; the last one repeats. Each item is a raw
    string to return, an exception instance to raise, or a callable taking the
    user prompt and returning a string. Every call is recorded in `.calls` as
    (system_prompt, user_prompt).
    """

    def __init__(self, responses: list[MockResponse] | None = None, model_name: str = "mock-model"):
        self._responses = list(responses or [])
        self.model_name = model_name
        self.calls: list[tuple[str, str]] = []

    @property
    def call_count(self) -> int:
        return len(self.calls)

    def unavailable_reason(self) -> str | None:
        return None

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        if not self._responses:
            raise ProviderError("MockProvider has no response configured")
        item = self._responses.pop(0) if len(self._responses) > 1 else self._responses[0]
        if isinstance(item, BaseException):
            raise item
        if callable(item):
            return item(user_prompt)
        return item
