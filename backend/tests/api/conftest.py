from __future__ import annotations

import itertools
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.adapters.base import FetchResult, SourceHealth
from app.contracts import (
    Bucket, HardFilterResult, Opportunity, OpportunityStatus, ScoreBreakdown,
)
from app.db.session import init_db
from app.evaluation.cache import EvalCache
from app.evaluation.config import EvalConfig
from app.evaluation.quota import Quota
from app.main import create_app
from app.pipeline.factory import ScanDeps
from app.pipeline.repository import init_pipeline_db, save_opportunity

SECRET_KEY = "AIzaSy-TEST-SECRET-KEY-do-not-leak-123456"
SECRET_MODEL = "gemini-secret-model-name"


class NullAdapter:
    source_id = "hackernews"

    async def fetch_new_items(self, known_ids=None, threads_per_type=2):
        return FetchResult()

    async def health_check(self):
        return SourceHealth(ok=True, message="fake", checked_at=datetime.now(timezone.utc))


class FakeProvider:
    """No Gemini calls in tests: reports itself unavailable."""
    model_name = "fake-model"

    def unavailable_reason(self):
        return "Fake provider: no Gemini calls in tests."

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        raise RuntimeError("FakeProvider.generate must not be called")


@pytest.fixture
def secrets():
    return {"key": SECRET_KEY, "model": SECRET_MODEL}


@pytest.fixture
def engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    init_db(eng)
    init_pipeline_db(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def make_client(engine, tmp_path):
    """make_client(adapter=None, config=None) -> TestClient (lifespan running, so
    background scan tasks keep running between requests)."""
    opened: list[TestClient] = []

    def _make(adapter=None, config=None) -> TestClient:
        adapter = adapter or NullAdapter()
        db_file = tmp_path / "eval.db"

        def deps_factory() -> ScanDeps:
            return ScanDeps(
                adapter=adapter, provider=FakeProvider(),
                quota=Quota(db_file, rpm=1000, rpd=1000),
                cache=EvalCache(db_file), max_evals=5,
            )

        cfg = config if config is not None else EvalConfig(api_key=SECRET_KEY, model=SECRET_MODEL)
        app = create_app(engine, scan_deps_factory=deps_factory, config_loader=lambda: cfg)
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        return client

    yield _make
    for c in opened:
        c.__exit__(None, None, None)


_n = itertools.count(1)


def build_opp(title, bucket, parts, *, hours_ago, status=OpportunityStatus.NEW,
              skills=("Python",), budget_min=None, description="Remote contract work."):
    when = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    n = next(_n)
    return Opportunity(
        source_id="hackernews", source_item_id=f"item-{n}",
        source_url=f"https://news.ycombinator.com/item?id={1000 + n}",
        title=title, description_text=description, posted_at=when, discovered_at=when,
        skills=list(skills), budget_min=budget_min,
        budget_max=(budget_min + Decimal("20")) if budget_min is not None else None,
        budget_currency="USD" if budget_min is not None else None,
        hard_filter_result=HardFilterResult.PASS, score=ScoreBreakdown(**parts),
        bucket=bucket, status=status, content_hash=f"hash-{n}",
    )


@pytest.fixture
def seeded(session_factory):
    """A=strong (total 90, oldest), B=possible (70), C=low (40, applied, newest)."""
    a = build_opp("Alpha strong role", Bucket.STRONG,
                  dict(skill_match=30, work_type=15, eligibility_clarity=15, payment_clarity=15,
                       freshness=10, seniority_fit=5, application_route=0), hours_ago=72)
    b = build_opp("Zebra Labs FastAPI contractor", Bucket.POSSIBLE,
                  dict(skill_match=20, work_type=10, eligibility_clarity=10, payment_clarity=10,
                       freshness=10, seniority_fit=5, application_route=5),
                  hours_ago=24, budget_min=Decimal("60.50"), skills=("FastAPI", "Python"))
    c = build_opp("Gamma low-fit gig", Bucket.LOW,
                  dict(skill_match=10, work_type=5, eligibility_clarity=5, payment_clarity=5,
                       freshness=5, seniority_fit=5, application_route=5),
                  hours_ago=2, status=OpportunityStatus.APPLIED)
    with session_factory() as s:
        for o in (a, b, c):
            save_opportunity(s, o)
    return {"A": a, "B": b, "C": c}
