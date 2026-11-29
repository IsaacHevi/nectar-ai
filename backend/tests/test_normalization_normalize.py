from datetime import datetime, timezone

from app.contracts import (
    GhanaEligibility, PaymentStatus, RawItem, RemoteStatus, WorkType,
)
from app.normalization.normalize import normalize

HN_COMMENT = (
    'Acme | Senior Backend Engineer | REMOTE (US) | $150k<p>We build payments '
    'tools.<p>Apply: <a href="https:&#x2F;&#x2F;acme.com&#x2F;jobs&#x2F;123" '
    'rel="nofollow">https:&#x2F;&#x2F;acme.com&#x2F;jobs&#x2F;12...</a><p>'
    'Email: jobs at acme.com'
)


def raw(text=HN_COMMENT, **kw):
    base = dict(
        source_id="hackernews",
        source_item_id="100",
        source_url="https://news.ycombinator.com/item?id=100&utm_source=x",
        text=text,
    )
    base.update(kw)
    return RawItem(**base)


def test_realistic_hn_comment():
    opp = normalize(raw())
    assert opp is not None
    assert opp.organization == "Acme"
    assert opp.title == "Acme | Senior Backend Engineer | REMOTE (US) | $150k"
    assert "https://acme.com/jobs/123" in opp.description_text
    assert "tools.\n\nApply:" in opp.description_text
    assert opp.source_url == "https://news.ycombinator.com/item?id=100"
    assert opp.source_id == "hackernews"
    assert opp.source_item_id == "100"
    assert opp.source_excerpt == opp.description_text[:500]


def test_unknown_fields_left_at_defaults():
    opp = normalize(raw())
    assert opp.work_type == WorkType.UNKNOWN
    assert opp.payment_status == PaymentStatus.UNKNOWN
    assert opp.remote_status == RemoteStatus.UNKNOWN
    assert opp.ghana_eligibility == GhanaEligibility.UNKNOWN
    assert opp.skills == []
    assert opp.budget_min is None and opp.budget_currency is None


def test_empty_or_deleted_returns_none():
    assert normalize(raw(text="")) is None
    assert normalize(raw(text="<p>  </p>")) is None
    assert normalize(raw(text="[deleted]")) is None  # under 20 chars


def test_posted_at_none_stays_none():
    assert normalize(raw(posted_at=None)).posted_at is None


def test_naive_posted_at_assumed_utc():
    opp = normalize(raw(posted_at=datetime(2026, 11, 3, 12, 0)))
    assert opp.posted_at == datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc)


def test_aware_posted_at_unchanged():
    dt = datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc)
    assert normalize(raw(posted_at=dt)).posted_at == dt


def test_organization_needs_two_separators():
    opp = normalize(raw(text="Acme | Backend Engineer\nWe are hiring a backend engineer."))
    assert opp.organization is None
    opp = normalize(raw(text="We are hiring a backend engineer, remote, contract work."))
    assert opp.organization is None


def test_caps():
    long_text = "Acme | Dev | Remote " + "x" * 300 + "<p>" + "y" * 9000
    opp = normalize(raw(text=long_text))
    assert len(opp.description_text) == 8000
    assert len(opp.title) == 200
    assert len(opp.source_excerpt) == 500


def test_hash_matches_description():
    from app.normalization.hashing import make_content_hash
    opp = normalize(raw())
    assert opp.content_hash == make_content_hash(opp.description_text)
