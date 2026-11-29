#!/usr/bin/env python3
"""Run one real Nectar AI scan and print a summary.

Usage (from the backend/ folder):
    python scripts/run_scan.py

Exit code 1 if the scan failed or another scan is already running.
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def load_env_file(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE, # comments, optional quotes).
    Real environment variables win over the file."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if not os.environ.get(key):  # unset OR empty -> the file fills it in
            os.environ[key] = value


def main() -> int:
    # .env must be loaded BEFORE app.db.session is imported (it reads DATABASE_URL at import).
    load_env_file(BACKEND_DIR / ".env")

    from sqlalchemy.orm import Session

    from app.adapters.hackernews import HackerNewsAdapter
    from app.db.session import make_engine
    from app.evaluation.cache import EvalCache
    from app.evaluation.config import load_config
    from app.evaluation.provider import GenAIProvider
    from app.evaluation.quota import Quota
    from app.pipeline import repository as repo
    from app.pipeline.compat import Bucket, OpportunityStatus
    from app.pipeline.scan import ScanAlreadyRunning, run_scan

    config = load_config(os.environ)
    missing = config.missing()
    if missing:
        print(f"! Gemini not configured (missing: {', '.join(missing)}). "
              "Scan will run without AI.")

    engine = make_engine()
    repo.init_pipeline_db(engine)

    provider = GenAIProvider.from_config(config)
    quota = Quota(config.db_path, rpm=config.rpm, rpd=config.rpd)
    cache = EvalCache(config.db_path)
    adapter = HackerNewsAdapter()

    try:
        with Session(engine) as session:
            try:
                scan = asyncio.run(
                    run_scan(session, adapter, provider, quota, cache,
                             max_evals=config.max_evals_per_scan)
                )
            except ScanAlreadyRunning as exc:
                print(f"Scan not started: {exc}")
                return 1

            print(f"\nScan #{scan.id}: {scan.state.upper()}")
            if scan.finished_at:
                secs = (scan.finished_at - scan.started_at).total_seconds()
                print(f"Duration: {secs:.1f}s")
            print("\nCounts:")
            for key, value in scan.counts.items():
                print(f"  {key:<11} {value}")
            print(f"\nErrors ({len(scan.errors)}):")
            for err in scan.errors:
                print(f"  - {err}")
            if not scan.errors:
                print("  none")

            inactive = {OpportunityStatus.DISMISSED, OpportunityStatus.CLOSED}
            ranked = [
                o for o in repo.list_opportunities(session, sort="score")
                if o.bucket is not None
                and o.bucket != Bucket.EXCLUDED
                and o.status not in inactive
            ][:10]
            print(f"\nTop {len(ranked)} opportunities:")
            if not ranked:
                print("  (none)")
            for i, o in enumerate(ranked, 1):
                total = o.score.total if o.score else 0
                print(f"{i:>2}. [{o.bucket.value:<8}] {total:>3}  {o.title[:90]}")
                print(f"      {o.source_url}")

            return 0 if scan.state == "done" else 1
    finally:
        cache.close()


if __name__ == "__main__":
    sys.exit(main())
