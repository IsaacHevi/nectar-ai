"""Duplicate detection by exact identity only (never by title or company)."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.contracts import Opportunity


@dataclass
class DedupeResult:
    new: list[Opportunity] = field(default_factory=list)
    duplicates: list[tuple[Opportunity, Opportunity]] = field(default_factory=list)  # (candidate, match)


class _Index:
    def __init__(self) -> None:
        self.by_source: dict[tuple[str, str], Opportunity] = {}
        self.by_url: dict[str, Opportunity] = {}
        self.by_hash: dict[str, Opportunity] = {}

    def add(self, o: Opportunity) -> None:
        if o.source_item_id is not None:
            self.by_source.setdefault((o.source_id, o.source_item_id), o)
        self.by_url.setdefault(o.source_url, o)
        self.by_hash.setdefault(o.content_hash, o)

    def find(self, o: Opportunity) -> Opportunity | None:
        if o.source_item_id is not None:
            hit = self.by_source.get((o.source_id, o.source_item_id))
            if hit is not None:
                return hit
        return self.by_url.get(o.source_url) or self.by_hash.get(o.content_hash)


def dedupe(candidates: list[Opportunity], existing: list[Opportunity]) -> DedupeResult:
    index = _Index()
    for e in existing:
        index.add(e)

    result = DedupeResult()
    for c in candidates:
        match = index.find(c)
        if match is not None:
            result.duplicates.append((c, match))
        else:
            result.new.append(c)
            index.add(c)
    return result
