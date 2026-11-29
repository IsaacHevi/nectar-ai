"""Shared shapes for source adapters (Phase 1).

An adapter finds raw posts and returns them untouched. It never cleans,
filters or scores anything; later phases do that.
"""
from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field

from app.contracts import RawItem


class FetchResult(BaseModel):
    """What one scan of a source returns. Errors never raise; they land here."""

    items: list[RawItem] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    threads_checked: list[str] = Field(default_factory=list)


class SourceHealth(BaseModel):
    ok: bool
    message: str
    checked_at: datetime


@runtime_checkable
class SourceAdapter(Protocol):
    """The minimum every source adapter offers."""

    source_id: str

    async def fetch_new_items(
        self, known_ids: set[str] | None = None, threads_per_type: int = 2
    ) -> FetchResult: ...

    async def health_check(self) -> SourceHealth: ...
