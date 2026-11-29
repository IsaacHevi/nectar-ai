from app.contracts import RawItem
from app.normalization.dedupe import dedupe
from app.normalization.normalize import normalize


def make(text, item_id="1", url=None, source_id="hackernews"):
    return normalize(RawItem(
        source_id=source_id,
        source_item_id=item_id,
        source_url=url or f"https://news.ycombinator.com/item?id={item_id}",
        text=text,
    ))


POST = "Acme | Backend Engineer | REMOTE<p>We build payments tools in Python."


def test_different_jobs_same_company_not_merged():
    a = make("Acme | Backend Engineer | REMOTE<p>Python payments work, contract.", item_id="1")
    b = make("Acme | Backend Engineer | REMOTE<p>Go infrastructure work, full time.", item_id="2")
    res = dedupe([a, b], [])
    assert res.new == [a, b]
    assert res.duplicates == []


def test_repost_in_later_thread_duplicate_by_hash():
    old = make(POST, item_id="100")
    repost = make(POST, item_id="999")
    res = dedupe([repost], [old])
    assert res.new == []
    assert res.duplicates == [(repost, old)]


def test_same_source_item_id_duplicate():
    old = make(POST, item_id="100")
    edited = make("Acme | Backend Engineer | REMOTE<p>Edited text, now different.", item_id="100")
    res = dedupe([edited], [old])
    assert res.duplicates == [(edited, old)]


def test_same_item_id_different_source_not_duplicate():
    a = make(POST, item_id="5", source_id="hackernews", url="https://a.example/1")
    b = make("Totally different post text here for lobsters.", item_id="5",
             source_id="lobsters", url="https://b.example/1")
    assert dedupe([b], [a]).new == [b]


def test_same_canonical_url_duplicate():
    old = make(POST, item_id=None, url="https://acme.com/jobs/1")
    cand = make("Different text but the same listing page, updated.", item_id=None,
                url="https://acme.com/jobs/1/?utm_source=x")
    assert dedupe([cand], [old]).duplicates == [(cand, old)]


def test_duplicates_within_same_batch():
    first = make(POST, item_id="1")
    second = make(POST, item_id="2")
    res = dedupe([first, second], [])
    assert res.new == [first]
    assert res.duplicates == [(second, first)]


def test_null_item_ids_do_not_match_each_other():
    a = make("First unrelated post about React work.", item_id=None, url="https://x.com/a")
    b = make("Second unrelated post about Go work.", item_id=None, url="https://x.com/b")
    assert dedupe([a, b], []).new == [a, b]


def test_empty_inputs():
    res = dedupe([], [])
    assert res.new == [] and res.duplicates == []
