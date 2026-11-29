"""Offline tests for app.pipeline.repository (in-memory SQLite)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.pipeline import repository as repo
from app.pipeline.compat import (
    Bucket,
    Opportunity,
    OpportunityStatus,
    ScoreBreakdown,
    default_profile,
)


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    repo.init_pipeline_db(engine)
    with Session(engine) as s:
        yield s
    engine.dispose()


def make_opp(n: int, **kw) -> Opportunity:
    return Opportunity(
        source_id=kw.pop("source_id", "hackernews"),
        source_item_id=kw.pop("source_item_id", str(n)),
        source_url=f"https://news.ycombinator.com/item?id={n}",
        title=kw.pop("title", f"Job {n}"),
        description_text=kw.pop("description_text", f"description {n}"),
        content_hash=f"hash{n}",
        **kw,
    )


def test_save_and_get_roundtrip(session):
    opp = make_opp(1, title="Python contractor", organization="Acme")
    repo.save_opportunity(session, opp)
    got = repo.get_opportunity(session, opp.id)
    assert got is not None
    assert got.id == opp.id and got.title == "Python contractor"
    assert got.organization == "Acme"


def test_save_twice_updates_not_duplicates(session):
    opp = make_opp(1)
    repo.save_opportunity(session, opp)
    opp.title = "Renamed"
    repo.save_opportunity(session, opp)
    assert len(repo.list_opportunities(session)) == 1
    assert repo.get_opportunity(session, opp.id).title == "Renamed"


def test_get_missing_returns_none(session):
    assert repo.get_opportunity(session, "00000000-0000-0000-0000-000000000000") is None


def test_known_source_item_ids(session):
    repo.save_opportunity(session, make_opp(1, source_item_id="111"))
    repo.save_opportunity(session, make_opp(2, source_item_id="222"))
    repo.save_opportunity(session, make_opp(3, source_item_id=None))
    repo.save_opportunity(session, make_opp(4, source_id="other", source_item_id="999"))
    assert repo.known_source_item_ids(session, "hackernews") == {"111", "222"}
    assert repo.known_source_item_ids(session, "other") == {"999"}


def test_update_status(session):
    opp = make_opp(1)
    repo.save_opportunity(session, opp)
    updated = repo.update_status(session, opp.id, OpportunityStatus.APPLIED)
    assert updated is not None and updated.status == OpportunityStatus.APPLIED
    assert repo.get_opportunity(session, opp.id).status == OpportunityStatus.APPLIED
    assert repo.list_opportunities(session, status=OpportunityStatus.APPLIED)[0].id == opp.id
    assert repo.update_status(session, "nope", OpportunityStatus.APPLIED) is None


def test_list_filters_sort_and_search(session):
    now = datetime.now(timezone.utc)
    strong = make_opp(
        1, title="Senior Python dev", organization="Acme",
        posted_at=now - timedelta(hours=5),
        bucket=Bucket.STRONG,
        score=ScoreBreakdown(skill_match=30, work_type=15, eligibility_clarity=15,
                             payment_clarity=15, freshness=10, seniority_fit=5),
    )
    low = make_opp(
        2, title="Junior designer", description_text="figma and sketch only",
        posted_at=now - timedelta(hours=1),
        bucket=Bucket.LOW, score=ScoreBreakdown(skill_match=10),
    )
    unscored = make_opp(3, title="Unscored thing", posted_at=now - timedelta(hours=9))
    for o in (strong, low, unscored):
        repo.save_opportunity(session, o)

    by_score = [o.id for o in repo.list_opportunities(session, sort="score")]
    assert by_score[:2] == [strong.id, low.id]       # unscored (NULL) last
    assert by_score[-1] == unscored.id

    newest = [o.id for o in repo.list_opportunities(session, sort="newest")]
    assert newest == [low.id, strong.id, unscored.id]

    assert [o.id for o in repo.list_opportunities(session, bucket=Bucket.LOW)] == [low.id]
    assert {o.id for o in repo.list_opportunities(session, status=OpportunityStatus.NEW)} == {
        strong.id, low.id, unscored.id}

    assert [o.id for o in repo.list_opportunities(session, q="PYTHON")] == [strong.id]
    assert [o.id for o in repo.list_opportunities(session, q="figma")] == [low.id]   # description text
    assert repo.list_opportunities(session, q="nothing-matches") == []

    assert len(repo.list_opportunities(session, limit=2)) == 2
    assert len(repo.list_opportunities(session, limit=2, offset=2)) == 1
    with pytest.raises(ValueError):
        repo.list_opportunities(session, sort="bogus")  # type: ignore[arg-type]


def test_profile_versioning(session):
    assert repo.get_profile(session) is None
    seeded = repo.save_profile(session, default_profile(), bump=False)
    assert seeded.version == 1
    assert repo.get_profile(session).version == 1

    edited = repo.get_profile(session)
    edited.excluded_countries = ["India"]
    saved = repo.save_profile(session, edited)
    assert saved.version == 2
    loaded = repo.get_profile(session)
    assert loaded.version == 2 and loaded.excluded_countries == ["India"]

    assert repo.save_profile(session, loaded).version == 3


def test_scan_lifecycle(session):
    assert repo.get_latest_scan(session) is None
    scan = repo.create_scan(session, "hackernews")
    assert scan.id is not None and scan.state == "running" and scan.finished_at is None
    assert [r.id for r in repo.list_running_scans(session)] == [scan.id]

    done = repo.finish_scan(
        session, scan.id, "done",
        counts={"fetched": 3, "new": 2}, errors=["algolia: 503"],
    )
    assert done.state == "done" and done.finished_at is not None
    assert done.counts == {"fetched": 3, "new": 2}
    assert done.errors == ["algolia: 503"]
    assert repo.list_running_scans(session) == []

    second = repo.create_scan(session, "hackernews")
    assert repo.get_latest_scan(session).id == second.id
    assert repo.get_scan(session, scan.id).counts["fetched"] == 3
