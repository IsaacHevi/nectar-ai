"""The ONE place that builds the real adapter, Gemini provider, quota and cache.

Used by the HTTP API (app/api) and by run_scan.py. Reads settings from the
environment (and backend/.env if python-dotenv is installed). It never logs or
returns the API key.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from app.adapters.hackernews import HackerNewsAdapter
from app.evaluation.cache import EvalCache
from app.evaluation.config import EvalConfig, load_config
from app.evaluation.provider import GenAIProvider
from app.evaluation.quota import Quota


def load_eval_config(env: Mapping[str, str] | None = None) -> EvalConfig:
    if env is None:
        try:  # optional: pick up backend/.env without overriding real env vars
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass
    return load_config(env)


@dataclass
class ScanDeps:
    adapter: Any
    provider: Any
    quota: Any
    cache: Any
    max_evals: int | None = None

    def close(self) -> None:
        try:
            self.cache.close()
        except Exception:  # closing must never mask a scan result
            pass


def build_adapter() -> HackerNewsAdapter:
    return HackerNewsAdapter()


def build_scan_deps(config: EvalConfig | None = None) -> ScanDeps:
    cfg = config or load_eval_config()
    return ScanDeps(
        adapter=build_adapter(),
        provider=GenAIProvider.from_config(cfg),
        quota=Quota(cfg.db_path, rpm=cfg.rpm, rpd=cfg.rpd),
        cache=EvalCache(cfg.db_path),
        max_evals=cfg.max_evals_per_scan,
    )
