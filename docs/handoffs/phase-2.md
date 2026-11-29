# Phase 2 handoff: normalize and dedupe

## Files
__init__.py
__pycache__
clean_html.py
dedupe.py
hashing.py
normalize.py
urls.py
test_normalization_clean_html.py
test_normalization_dedupe.py
test_normalization_hashing.py
test_normalization_normalize.py
test_normalization_urls.py

## Public functions
backend/app/normalization/dedupe.py:10:class DedupeResult:
backend/app/normalization/dedupe.py:15:class _Index:
backend/app/normalization/dedupe.py:35:def dedupe(candidates: list[Opportunity], existing: list[Opportunity]) -> DedupeResult:
backend/app/normalization/normalize.py:17:def _organization(first_line: str) -> str | None:
backend/app/normalization/normalize.py:24:def normalize(raw: RawItem) -> Opportunity | None:
backend/app/normalization/clean_html.py:12:def clean_html(html: str) -> str:
backend/app/normalization/urls.py:9:def _drop(key: str) -> bool:
backend/app/normalization/urls.py:14:def canonicalize_url(url: str) -> str:
backend/app/normalization/hashing.py:7:def make_content_hash(text: str) -> str:

## Run tests
cd /Users/isaachevi/Desktop/nectar-ai/backend && source .venv/bin/activate && pytest
