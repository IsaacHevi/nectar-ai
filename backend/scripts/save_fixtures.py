"""Save real Hacker News API responses as test fixtures. Run it ONCE.

    cd backend
    python scripts/save_fixtures.py

It makes 4 sequential requests to the Algolia HN API (2 thread searches,
2 thread fetches) and writes to tests/fixtures/:

    threads_hiring.json       search_by_date response for "Who is hiring?"
    threads_freelancer.json   search_by_date response for "Freelancer? Seeking freelancer?"
    thread_hiring.json        /items/{id} for the newest hiring thread
    thread_freelancer.json    /items/{id} for the newest freelancer thread

Threads are trimmed to the first --max-comments top-level comments (with
their replies) so the repo stays small. Use --full to keep everything.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.adapters.hackernews import (  # noqa: E402
    ALGOLIA_BASE,
    THREAD_TYPES,
    HackerNewsAdapter,
    SourceError,
    classify_title,
    search_params,
)

FIXTURES = BACKEND / "tests" / "fixtures"


def _save(name: str, data: Any) -> Path:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    path = FIXTURES / name
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


async def main(max_comments: int | None) -> int:
    adapter = HackerNewsAdapter()
    problems = 0
    async with adapter.session() as client:
        for thread_type in THREAD_TYPES:
            try:
                search = await adapter.get_json(
                    client, f"{ALGOLIA_BASE}/search_by_date", params=search_params(thread_type, 2)
                )
                path = _save(f"threads_{thread_type}.json", search)
                hits = [h for h in search.get("hits", []) if classify_title(h.get("title", "")) == thread_type]
                print(f"saved {path.relative_to(BACKEND)}  ({len(hits)} matching threads)")
                if not hits:
                    print(f"  WARNING: no '{thread_type}' thread found; nothing to fetch for it")
                    problems += 1 if thread_type == "hiring" else 0
                    continue

                await asyncio.sleep(1.0)  # be polite
                newest = max(hits, key=lambda h: h.get("created_at", ""))
                thread = await adapter.get_json(client, f"{ALGOLIA_BASE}/items/{newest['objectID']}")
                total = len(thread.get("children", []))
                if max_comments is not None:
                    thread["children"] = thread["children"][:max_comments]
                path = _save(f"thread_{thread_type}.json", thread)
                print(
                    f"saved {path.relative_to(BACKEND)}  "
                    f"('{thread.get('title')}', {len(thread['children'])} of {total} top-level comments)"
                )
                await asyncio.sleep(1.0)
            except SourceError as exc:
                print(f"  ERROR for '{thread_type}': {exc}")
                problems += 1
    return 1 if problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--max-comments", type=int, default=60, help="top-level comments to keep per thread")
    parser.add_argument("--full", action="store_true", help="keep every comment (large files)")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(None if args.full else args.max_comments)))
