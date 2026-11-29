"""Environment configuration for the Gemini evaluator.

Reads real environment variables first, then backend/.env (via python-dotenv).
The API key is stored with repr=False and is never logged or returned.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = BACKEND_DIR / "data" / "evaluation.sqlite3"

_dotenv_loaded = False


def _load_dotenv_once() -> None:
    global _dotenv_loaded
    if _dotenv_loaded:
        return
    _dotenv_loaded = True
    try:
        from dotenv import load_dotenv
    except ImportError:  # python-dotenv missing: fall back to real env only
        return
    load_dotenv(BACKEND_DIR / ".env", override=False)


def _int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        value = int(str(raw).strip())
    except ValueError:
        return default
    return value if value >= 1 else default


@dataclass(frozen=True)
class EvalConfig:
    api_key: str | None = field(default=None, repr=False)
    model: str | None = None
    rpm: int = 10
    rpd: int = 200
    max_evals_per_scan: int = 50
    max_input_chars: int = 6000
    db_path: Path = DEFAULT_DB_PATH

    def missing(self) -> list[str]:
        out = []
        if not self.api_key:
            out.append("GEMINI_API_KEY")
        if not self.model:
            out.append("GEMINI_MODEL")
        return out


def load_config(env: Mapping[str, str] | None = None) -> EvalConfig:
    """Build config. Pass `env` (a dict) in tests to skip .env and os.environ."""
    if env is None:
        _load_dotenv_once()
        env = os.environ
    db_raw = (env.get("EVAL_DB_PATH") or "").strip()
    if db_raw:
        db_path = Path(db_raw)
        if not db_path.is_absolute():
            db_path = BACKEND_DIR / db_path
    else:
        db_path = DEFAULT_DB_PATH
    return EvalConfig(
        api_key=(env.get("GEMINI_API_KEY") or "").strip() or None,
        model=(env.get("GEMINI_MODEL") or "").strip() or None,
        rpm=_int(env, "GEMINI_RPM", 10),
        rpd=_int(env, "GEMINI_RPD", 200),
        max_evals_per_scan=_int(env, "MAX_GEMINI_EVALUATIONS_PER_SCAN", 50),
        max_input_chars=_int(env, "MAX_INPUT_CHARS", 6000),
        db_path=db_path,
    )
