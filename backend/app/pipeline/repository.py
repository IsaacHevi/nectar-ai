"""Database access for the scan pipeline.

Wraps the existing tables in app.db (OpportunityRow, ScanRunRow, ProfileRow).
Functions take a SQLAlchemy Session. Write functions commit by default;
pass commit=False to batch several writes into one commit.

ScanRunRow needs two extra JSON columns (``counts``, ``errors``). They are
attached to the mapped class here if models.py does not have them yet
(see _ensure_scan_columns) and added to an existing SQLite file by
ensure_schema(). Use init_pipeline_db() instead of init_db() to get both.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import JSON, Column, inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db.models import OpportunityRow, ProfileRow, ScanRunRow
from app.db.session import init_db
from app.pipeline.compat import Opportunity, OpportunityStatus, UserProfile, utcnow

ScanState = Literal["running", "done", "failed"]


# ------------------------------------------------------------ schema helpers
def _ensure_scan_columns() -> None:
    """Attach counts/errors JSON columns to ScanRunRow if models.py lacks them.

    Runs at import time, i.e. before any create_all(). Harmless once the
    columns are added to models.py properly (hasattr is then True).
    """
    if not hasattr(ScanRunRow, "counts"):
        ScanRunRow.counts = Column("counts", JSON, nullable=True)  # type: ignore[attr-defined]
    if not hasattr(ScanRunRow, "errors"):
        ScanRunRow.errors = Column("errors", JSON, nullable=True)  # type: ignore[attr-defined]


_ensure_scan_columns()

_NEW_SCAN_COLUMNS = ("counts", "errors")


def ensure_schema(engine: Engine) -> None:
    """Add missing scan columns to an EXISTING database file (SQLite ALTER)."""
    table = ScanRunRow.__tablename__
    insp = inspect(engine)
    if table not in insp.get_table_names():
        return
    have = {c["name"] for c in insp.get_columns(table)}
    with engine.begin() as conn:
        for col in _NEW_SCAN_COLUMNS:
            if col not in have:
                conn.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{col}" JSON'))


def init_pipeline_db(engine: Engine) -> None:
    """create_all via the existing init_db, then patch old files if needed."""
    init_db(engine)
    ensure_schema(engine)


# ------------------------------------------------------------ small helpers
def _val(x: Any) -> Any:
    return x.value if isinstance(x, Enum) else x


def _aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; everything we store is UTC."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


# ------------------------------------------------------------ ScanRun
class ScanRun(BaseModel):
    id: int | None = None
    source_id: str
    state: ScanState = "running"
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None
    counts: dict[str, int] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)


def _row_to_scan(row: ScanRunRow) -> ScanRun:
    counts = dict(getattr(row, "counts", None) or {})
    if not counts and (row.items_found or row.items_new):
        counts = {"fetched": row.items_found or 0, "new": row.items_new or 0}
    return ScanRun(
        id=row.id,
        source_id=row.source_id,
        state=row.status if row.status in ("running", "done", "failed") else "failed",
        started_at=_aware(row.started_at) or utcnow(),
        finished_at=_aware(row.finished_at),
        counts=counts,
        errors=list(getattr(row, "errors", None) or []),
    )


def create_scan(
    session: Session,
    source_id: str,
    *,
    started_at: datetime | None = None,
    commit: bool = True,
) -> ScanRun:
    row = ScanRunRow(
        source_id=source_id,
        status="running",
        started_at=started_at or utcnow(),
        items_found=0,
        items_new=0,
    )
    row.counts = {}
    row.errors = []
    session.add(row)
    session.flush()
    if commit:
        session.commit()
    return _row_to_scan(row)


def get_scan(session: Session, scan_id: int) -> ScanRun | None:
    row = session.get(ScanRunRow, scan_id)
    return _row_to_scan(row) if row else None


def get_latest_scan(session: Session, source_id: str | None = None) -> ScanRun | None:
    stmt = select(ScanRunRow)
    if source_id is not None:
        stmt = stmt.where(ScanRunRow.source_id == source_id)
    stmt = stmt.order_by(ScanRunRow.started_at.desc(), ScanRunRow.id.desc()).limit(1)
    row = session.scalars(stmt).first()
    return _row_to_scan(row) if row else None


def list_running_scans(session: Session) -> list[ScanRun]:
    stmt = select(ScanRunRow).where(ScanRunRow.status == "running")
    return [_row_to_scan(r) for r in session.scalars(stmt)]


def finish_scan(
    session: Session,
    scan_id: int,
    state: ScanState,
    *,
    counts: dict[str, int] | None = None,
    errors: list[str] | None = None,
    error: str | None = None,
    finished_at: datetime | None = None,
    commit: bool = True,
) -> ScanRun:
    row = session.get(ScanRunRow, scan_id)
    if row is None:
        raise LookupError(f"scan run {scan_id} not found")
    row.status = state
    row.finished_at = finished_at or utcnow()
    if counts is not None:
        row.counts = dict(counts)
        row.items_found = int(counts.get("fetched", 0))
        row.items_new = int(counts.get("new", 0))
    if errors is not None:
        row.errors = list(errors)
    row.error = error
    session.flush()
    if commit:
        session.commit()
    return _row_to_scan(row)


# ------------------------------------------------------------ Opportunity
def save_opportunity(
    session: Session,
    opp: Opportunity,
    *,
    commit: bool = True,
    keep_stored_status: bool = False,
) -> Opportunity:
    """Insert or update. With keep_stored_status the status already in the
    database wins over opp.status (used by scans so a user's choice is never
    overwritten by a stale in-memory copy)."""
    row = session.get(OpportunityRow, str(opp.id))
    if row is None:
        row = OpportunityRow.from_contract(opp)
        session.add(row)
    else:
        if keep_stored_status and row.status:
            opp.status = OpportunityStatus(row.status)
        row.update_from_contract(opp)
    session.flush()
    if commit:
        session.commit()
    return opp


def get_opportunity(session: Session, opp_id: UUID | str) -> Opportunity | None:
    row = session.get(OpportunityRow, str(opp_id))
    return row.to_contract() if row else None


def list_opportunities(
    session: Session,
    *,
    bucket: Any = None,
    status: Any = None,
    q: str | None = None,
    sort: Literal["score", "newest"] = "score",
    limit: int | None = None,
    offset: int = 0,
) -> list[Opportunity]:
    stmt = select(OpportunityRow)
    if bucket is not None:
        stmt = stmt.where(OpportunityRow.bucket == _val(bucket))
    if status is not None:
        stmt = stmt.where(OpportunityRow.status == _val(status))
    if sort == "score":
        stmt = stmt.order_by(
            OpportunityRow.score_total.desc().nulls_last(),
            OpportunityRow.posted_at.desc().nulls_last(),
        )
    elif sort == "newest":
        stmt = stmt.order_by(
            OpportunityRow.posted_at.desc().nulls_last(),
            OpportunityRow.discovered_at.desc(),
        )
    else:
        raise ValueError(f"unknown sort: {sort!r}")

    needle = (q or "").strip().lower()
    if not needle:
        if offset:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return [r.to_contract() for r in session.scalars(stmt)]

    # Text search also covers description/skills, which live in the JSON blob,
    # so it is done in Python (fine for a private local database).
    matches: list[Opportunity] = []
    for row in session.scalars(stmt):
        opp = row.to_contract()
        hay = " ".join(
            p for p in (opp.title, opp.organization, opp.description_text, " ".join(opp.skills)) if p
        ).lower()
        if needle in hay:
            matches.append(opp)
    end = None if limit is None else offset + limit
    return matches[offset:end]


def known_source_item_ids(session: Session, source_id: str) -> set[str]:
    stmt = select(OpportunityRow.source_item_id).where(
        OpportunityRow.source_id == source_id,
        OpportunityRow.source_item_id.is_not(None),
    )
    return {i for i in session.scalars(stmt) if i}


def update_status(
    session: Session,
    opp_id: UUID | str,
    status: OpportunityStatus | str,
    *,
    commit: bool = True,
) -> Opportunity | None:
    row = session.get(OpportunityRow, str(opp_id))
    if row is None:
        return None
    opp = row.to_contract()
    opp.status = OpportunityStatus(_val(status))
    opp.updated_at = utcnow()
    row.update_from_contract(opp)
    session.flush()
    if commit:
        session.commit()
    return opp


# ------------------------------------------------------------ UserProfile
def get_profile(session: Session) -> UserProfile | None:
    row = session.scalars(select(ProfileRow).order_by(ProfileRow.id.desc()).limit(1)).first()
    return row.to_contract() if row else None


def save_profile(
    session: Session,
    profile: UserProfile,
    *,
    bump: bool = True,
    commit: bool = True,
) -> UserProfile:
    """Save the profile (single logical row). Bumps version by 1 unless
    bump=False (used only to seed the default profile at version 1)."""
    to_save = profile.model_copy(update={"version": profile.version + 1}) if bump else profile
    fresh = ProfileRow.from_contract(to_save)
    row = session.scalars(select(ProfileRow).order_by(ProfileRow.id.desc()).limit(1)).first()
    if row is None:
        session.add(fresh)
    else:
        row.version = fresh.version
        row.data = fresh.data
        row.updated_at = utcnow()
    session.flush()
    if commit:
        session.commit()
    return to_save
