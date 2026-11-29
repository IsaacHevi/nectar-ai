"""SQLAlchemy tables for Nectar AI.

Key fields are real columns (so later phases can filter and sort in SQL).
The full contract object lives in the `data` JSON column, which is the source
of truth when reloading: nothing in contracts.py is lost or reinterpreted.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.contracts import Opportunity, UserProfile, utcnow


class Base(DeclarativeBase):
    pass


class OpportunityRow(Base):
    __tablename__ = "opportunities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(64), index=True)
    source_item_id: Mapped[str | None] = mapped_column(String(128), index=True)
    source_url: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    organization: Mapped[str | None] = mapped_column(Text)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), index=True)
    hard_filter_result: Mapped[str | None] = mapped_column(String(16))
    bucket: Mapped[str | None] = mapped_column(String(16), index=True)
    score_total: Mapped[int | None] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(128), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data: Mapped[dict[str, Any]] = mapped_column(JSON)

    @classmethod
    def from_contract(cls, opp: Opportunity) -> "OpportunityRow":
        row = cls(id=str(opp.id))
        row.update_from_contract(opp)
        return row

    def update_from_contract(self, opp: Opportunity) -> None:
        self.source_id = opp.source_id
        self.source_item_id = opp.source_item_id
        self.source_url = opp.source_url
        self.title = opp.title
        self.organization = opp.organization
        self.posted_at = opp.posted_at
        self.discovered_at = opp.discovered_at
        self.status = opp.status.value
        self.hard_filter_result = (
            opp.hard_filter_result.value if opp.hard_filter_result else None
        )
        self.bucket = opp.bucket.value if opp.bucket else None
        self.score_total = opp.score.total if opp.score else None
        self.content_hash = opp.content_hash
        self.created_at = opp.created_at
        self.updated_at = opp.updated_at
        self.data = opp.model_dump(mode="json")

    def to_contract(self) -> Opportunity:
        return Opportunity.model_validate(self.data)


class ScanRunRow(Base):
    __tablename__ = "scan_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="running")
    items_found: Mapped[int] = mapped_column(Integer, default=0)
    items_new: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)


class ProfileRow(Base):
    __tablename__ = "profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    @classmethod
    def from_contract(cls, profile: UserProfile) -> "ProfileRow":
        return cls(version=profile.version, data=profile.model_dump(mode="json"))

    def to_contract(self) -> UserProfile:
        return UserProfile.model_validate(self.data)
