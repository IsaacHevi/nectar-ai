"""Try the Gemini evaluator on two fake HN posts, using the real provider and backend/.env.

Usage (from backend/):
    python scripts/try_gemini.py            # uses the persistent cache + daily counter
    python scripts/try_gemini.py --fresh    # temporary database: forces real calls
"""
import argparse
import asyncio
import hashlib
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.contracts import HardFilterResult, Opportunity, default_profile  # noqa: E402
from app.evaluation import EvalCache, GenAIProvider, Quota, evaluate_many, load_config  # noqa: E402

POSTS = [
    (
        "Acme Labs | Senior Python / FastAPI contractor | REMOTE (worldwide) | $60-80/hr",
        "Acme Labs is hiring a contractor for a 3-month paid engagement building LLM-powered "
        "internal tools. Stack: Python, FastAPI, PostgreSQL, some LLM integrations. "
        "We hire contractors from any country, including Africa, and pay in USD via Wise. "
        "Rate: $60-80/hr depending on experience. Apply: email careers@acmelabs.example "
        "with a link to your portfolio.",
    ),
    (
        "Brightwave Inc | Full-stack Engineer | ONSITE Austin, TX | US only",
        "Brightwave is hiring a full-time full-stack engineer (React, Node.js) in our Austin office. "
        "Onsite five days a week. You must be authorized to work in the United States; "
        "we cannot sponsor visas. Salary $140k-$170k plus equity. "
        "Apply at https://brightwave.example/jobs/42",
    ),
]


def make_opp(title: str, text: str) -> Opportunity:
    return Opportunity(
        source_id="hackernews",
        source_url="https://news.ycombinator.com/item?id=0",
        title=title,
        description_text=text,
        content_hash=hashlib.sha256((title + text).encode()).hexdigest(),
        hard_filter_result=HardFilterResult.PASS,
    )


async def main(fresh: bool) -> int:
    config = load_config()
    if config.missing():
        print("Not configured: set " + " and ".join(config.missing()) + " in backend/.env")
        print("(copy backend/.env.example to backend/.env and fill it in)")
        return 1

    db_path = Path(tempfile.mkdtemp()) / "try.sqlite3" if fresh else config.db_path
    provider = GenAIProvider.from_config(config)
    quota = Quota(db_path, rpm=config.rpm, rpd=config.rpd)
    cache = EvalCache(db_path)
    opps = [make_opp(title, text) for title, text in POSTS]

    print(f"Model: {config.model}  |  daily requests used: {quota.used_today()}/{config.rpd}\n")
    results = await evaluate_many(opps, default_profile(), provider, quota, cache,
                                  max_evals=config.max_evals_per_scan)
    for opp in opps:
        print("=" * 72)
        print(opp.title)
        print("=" * 72)
        print(results[opp.id].model_dump_json(indent=2))
        print()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true", help="use a temporary DB (ignore cache and daily count)")
    sys.exit(asyncio.run(main(parser.parse_args().fresh)))
