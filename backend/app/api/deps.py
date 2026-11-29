"""Shared FastAPI dependencies and small helpers."""
from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from uuid import UUID

from fastapi import Request
from sqlalchemy.orm import Session

from app.contracts import Opportunity


def get_db(request: Request) -> Iterator[Session]:
    """One DB session per request, taken from the app's session factory."""
    with request.app.state.session_factory() as session:
        yield session


def parse_uuid(raw: str) -> UUID | None:
    try:
        return UUID(raw)
    except (ValueError, AttributeError, TypeError):
        return None


def as_utc(dt: datetime | None) -> datetime | None:
    """SQLite drops tzinfo. Browsers read a naive ISO string as LOCAL time, so
    always send UTC-aware datetimes."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


_DT_FIELDS = (
    "posted_at", "discovered_at", "last_seen_at", "last_checked_at",
    "application_deadline", "created_at", "updated_at",
)


def fix_opportunity(opp: Opportunity) -> Opportunity:
    updates: dict[str, object] = {}
    for name in _DT_FIELDS:
        v = getattr(opp, name)
        if v is not None and v.tzinfo is None:
            updates[name] = as_utc(v)
    ev = opp.ai.evaluated_at
    if ev is not None and ev.tzinfo is None:
        updates["ai"] = opp.ai.model_copy(update={"evaluated_at": as_utc(ev)})
    return opp.model_copy(update=updates) if updates else opp
