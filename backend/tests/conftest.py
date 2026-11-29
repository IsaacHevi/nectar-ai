from datetime import datetime, timedelta, timezone

import pytest

from app.contracts import Opportunity, UserProfile, default_profile

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
_UNSET = object()


@pytest.fixture
def now() -> datetime:
    return NOW


@pytest.fixture
def profile() -> UserProfile:
    return default_profile()


@pytest.fixture
def make_opp():
    """Build an Opportunity from raw post text. posted_at defaults to 2 hours before NOW."""

    def _make(text: str, posted_at=_UNSET, title: str = "Test post") -> Opportunity:
        if posted_at is _UNSET:
            posted_at = NOW - timedelta(hours=2)
        return Opportunity(
            source_id="hackernews",
            source_url="https://news.ycombinator.com/item?id=1",
            title=title,
            description_text=text,
            posted_at=posted_at,
            content_hash="test-hash",
        )

    return _make
