"""Content hashing for duplicate detection."""
from __future__ import annotations

import hashlib


def make_content_hash(text: str) -> str:
    """sha256 hex of text after lowercasing and collapsing all whitespace."""
    folded = " ".join((text or "").lower().split())
    return hashlib.sha256(folded.encode("utf-8")).hexdigest()
