"""RawItem -> Opportunity. No interpretation: unknown facts stay at defaults."""
from __future__ import annotations

from datetime import timezone

from app.contracts import Opportunity, RawItem
from app.normalization.clean_html import clean_html
from app.normalization.hashing import make_content_hash
from app.normalization.urls import canonicalize_url

MIN_TEXT_CHARS = 20
MAX_DESCRIPTION_CHARS = 8000
MAX_TITLE_CHARS = 200
EXCERPT_CHARS = 500


def _organization(first_line: str) -> str | None:
    # HN convention: "Company | Role | Location"
    if first_line.count(" | ") >= 2:
        return first_line.split(" | ", 1)[0].strip() or None
    return None


def normalize(raw: RawItem) -> Opportunity | None:
    cleaned = clean_html(raw.text)
    if len(cleaned) < MIN_TEXT_CHARS:
        return None

    description = cleaned[:MAX_DESCRIPTION_CHARS]
    first_line = next((ln for ln in cleaned.split("\n") if ln.strip()), "")

    posted_at = raw.posted_at
    if posted_at is not None and posted_at.tzinfo is None:
        posted_at = posted_at.replace(tzinfo=timezone.utc)

    return Opportunity(
        source_id=raw.source_id,
        source_item_id=raw.source_item_id,
        source_url=canonicalize_url(raw.source_url),
        title=first_line[:MAX_TITLE_CHARS],
        organization=_organization(first_line),
        description_text=description,
        source_excerpt=cleaned[:EXCERPT_CHARS],
        posted_at=posted_at,
        content_hash=make_content_hash(description),
    )
