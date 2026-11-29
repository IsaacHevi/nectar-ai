"""Phase 2: normalization and deduplication. Pure functions; no AI, network, or DB."""
from app.normalization.clean_html import clean_html
from app.normalization.dedupe import DedupeResult, dedupe
from app.normalization.hashing import make_content_hash
from app.normalization.normalize import normalize
from app.normalization.urls import canonicalize_url

__all__ = [
    "clean_html",
    "canonicalize_url",
    "make_content_hash",
    "normalize",
    "dedupe",
    "DedupeResult",
]
