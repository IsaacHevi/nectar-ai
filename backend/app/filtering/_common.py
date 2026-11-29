"""Shared helpers for the Phase 3 hard filters.

Pure and deterministic: no network, no database, no AI calls.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from app.contracts import FilterOutcome, FilterResult

MAX_EVIDENCE = 3

# "no X", "not X", "without X", "never charge X" ... up to two words before the match.
_NEG_BEFORE = re.compile(
    r"\b(?:no|not|non|never|without|zero|cannot|can't|isn't|aren't|doesn't|don't|free of)\b"
    r"[\s-]*(?:[\w']+[\s-]+){0,2}$",
    re.I,
)


def as_utc(dt: datetime) -> datetime:
    """Treat naive datetimes as UTC so comparisons never raise."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        item = item.strip()
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def make_result(
    name: str,
    outcome: FilterOutcome,
    reason: str,
    evidence: list[str] | None = None,
) -> FilterResult:
    return FilterResult(
        filter_name=name,
        outcome=outcome,
        reason=reason,
        evidence=dedupe(evidence or [])[:MAX_EVIDENCE],
    )


def window(text: str, start: int, end: int, before: int = 25, after: int = 0) -> str:
    """Exact substring of `text` around [start, end), trimmed to whole words."""
    s = max(0, start - before)
    e = min(len(text), end + after)
    while s > 0 and s < start and text[s - 1].isalnum() and text[s].isalnum():
        s += 1
    while e < len(text) and e > end and text[e].isalnum() and text[e - 1].isalnum():
        e -= 1
    return text[s:e].strip()


def is_negated_before(text: str, m: re.Match[str]) -> bool:
    """True if the match is directly preceded by a negation ("no", "not", ...)."""
    before = text[max(0, m.start() - 30): m.start()]
    return bool(_NEG_BEFORE.search(before))


def overlaps(span: tuple[int, int], spans: list[tuple[int, int]]) -> bool:
    return any(span[0] < b and a < span[1] for a, b in spans)
