from decimal import Decimal

import pytest
from sqlalchemy.orm import sessionmaker

from app.contracts import (
    AiAssessment,
    AiState,
    Bucket,
    Evidence,
    FilterOutcome,
    FilterResult,
    HardFilterResult,
    Opportunity,
    PaymentStatus,
    RemoteStatus,
    ScoreBreakdown,
    WorkType,
    default_profile,
)
from app.db.models import OpportunityRow, ProfileRow
from app.db.session import init_db, make_engine


@pytest.fixture()
def Session(tmp_path):
    """A throwaway SQLite file, so tests never touch nectar.db."""
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    init_db(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


def _full_opportunity() -> Opportunity:
    return Opportunity(
        source_id="hackernews",
        source_item_id="42",
        source_url="https://news.ycombinator.com/item?id=42",
        title="Remote FastAPI contractor",
        organization="Acme",
        description_text="Contract role, paid, remote worldwide.",
        work_type=WorkType.CONTRACT,
        payment_status=PaymentStatus.PAID,
        budget_min=Decimal("50.50"),
        budget_max=Decimal("80"),
        budget_currency="USD",
        remote_status=RemoteStatus.REMOTE,
        skills=["Python", "FastAPI"],
        hard_filter_result=HardFilterResult.PASS,
        filter_results=[
            FilterResult(filter_name="paid", outcome=FilterOutcome.PASS, reason="states pay")
        ],
        ai=AiAssessment(
            state=AiState.DONE,
            fit_score=88,
            evidence=[Evidence(claim="paid", quote="paid")],
        ),
        score=ScoreBreakdown(skill_match=30, work_type=15, freshness=10),
        bucket=Bucket.STRONG,
        content_hash="hash-42",
    )


def test_save_and_reload_one_opportunity(Session):
    original = _full_opportunity()

    with Session() as s:
        s.add(OpportunityRow.from_contract(original))
        s.commit()

    with Session() as s:
        row = s.get(OpportunityRow, str(original.id))
        assert row is not None
        # key fields are real columns
        assert row.title == "Remote FastAPI contractor"
        assert row.status == "new"
        assert row.bucket == "strong"
        assert row.score_total == 55
        reloaded = row.to_contract()

    assert reloaded == original
    assert reloaded.budget_min == Decimal("50.50")
    assert reloaded.created_at.tzinfo is not None


def test_update_existing_opportunity(Session):
    opp = _full_opportunity()
    with Session() as s:
        s.add(OpportunityRow.from_contract(opp))
        s.commit()

    opp.title = "Renamed"
    with Session() as s:
        row = s.get(OpportunityRow, str(opp.id))
        row.update_from_contract(opp)
        s.commit()

    with Session() as s:
        assert s.get(OpportunityRow, str(opp.id)).to_contract().title == "Renamed"


def test_profile_round_trip(Session):
    profile = default_profile()
    with Session() as s:
        s.add(ProfileRow.from_contract(profile))
        s.commit()
    with Session() as s:
        assert s.query(ProfileRow).one().to_contract() == profile
