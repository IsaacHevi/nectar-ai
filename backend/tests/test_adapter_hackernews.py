"""Offline tests for the Hacker News adapter.

Everything runs through httpx.MockTransport: no internet needed. Test data is
hand-written in the same shape as the real Algolia samples (comment fields:
id, author, text, created_at, created_at_i, parent_id, story_id, children).
If tests/fixtures/ holds files saved by scripts/save_fixtures.py, one extra
test replays those real responses too.
"""
from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.adapters.base import FetchResult, SourceHealth
from app.adapters.hackernews import (
    USER_AGENT,
    HackerNewsAdapter,
    _is_seeking_freelancer,
    classify_title,
)
from app.contracts import RawItem

FIXTURES = Path(__file__).parent / "fixtures"

TS = 1793640368  # 2026-11-02T17:26:08Z, same as the real sample's created_at_i
HIRING_TITLE = "Ask HN: Who is hiring? (November 2026)"
HIRING_OLD_TITLE = "Ask HN: Who is hiring? (October 2026)"
WANTED_TITLE = "Ask HN: Who wants to be hired? (November 2026)"
FREELANCER_TITLE = "Ask HN: Freelancer? Seeking freelancer? (November 2026)"
FREELANCER_OLD_TITLE = "Ask HN: Freelancer? Seeking freelancer? (October 2026)"

RAW_TEXT = (
    "Acme | Backend &amp; Infra | REMOTE | $150k&#x2F;yr<p>We build things."
    "<p>Email: jobs&#64;acme.com"
)


# ---------------------------------------------------------------- data builders
def iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def comment(cid: int, text: str | None = RAW_TEXT, author: str | None = "alice",
            ts: int = TS, children: list | None = None, **extra: Any) -> dict:
    data = {
        "author": author, "children": children or [], "created_at": iso(ts),
        "created_at_i": ts, "id": cid, "options": [], "parent_id": 1, "points": None,
        "story_id": 100, "text": text, "title": None, "type": "comment", "url": None,
    }
    data.update(extra)
    return data


def thread(tid: int, title: str, children: list) -> dict:
    return {
        "author": "whoishiring", "children": children, "created_at": iso(TS),
        "created_at_i": TS, "id": tid, "options": [], "parent_id": None,
        "points": 300, "story_id": tid, "text": None, "title": title,
        "type": "story", "url": None,
    }


def hit(oid: int, title: str, created: str) -> dict:
    return {"objectID": str(oid), "title": title, "created_at": created,
            "author": "whoishiring", "_tags": ["story", "author_whoishiring"]}


NOV, OCT = "2026-11-02T08:00:00.000Z", "2026-10-01T08:00:00.000Z"


def default_hiring_children() -> list:
    return [
        comment(1001, children=[comment(1002, text="Nested reply, must be excluded", author="carol")]),
        comment(1003, text="Globex | Python | REMOTE<p>Hiring.", author="bob", ts=TS + 60),
        comment(1004, text=None, author=None, ),                  # deleted (Algolia: null author/text)
        comment(1005, text="Dead post", dead=True),                # dead
        comment(1006, text=""),                                    # empty text
        comment(1007, text="<p>"),                                 # tags only, no text
    ]


def default_freelancer_children() -> list:
    return [
        comment(2001, text="SEEKING FREELANCER | React dev | Remote<p>Need a dashboard.",
                children=[comment(2007, text="SEEKING FREELANCER nested reply")]),
        comment(2002, text="SEEKING WORK | Bob | Accra<p>Available now."),
        comment(2003, text="seeking freelancer: Python API<p>Details inside."),
        comment(2004, text="<p>SEEKING FREELANCER | Go<p>Leading paragraph tag."),
        comment(2005, text="Hello there<p>SEEKING FREELANCER only on the second line"),
        comment(2006, text=None, author=None),
    ]


class FakeHN:
    """Callable for httpx.MockTransport that imitates the Algolia and Firebase APIs."""

    def __init__(self, hiring_hits=(), freelancer_hits=(), items=None, firebase=None):
        self.hiring_hits = list(hiring_hits)
        self.freelancer_hits = list(freelancer_hits)
        self.items = items or {}
        self.firebase = firebase or {}
        self.requests: list[httpx.Request] = []
        self.fail_next: dict[str, list] = {}   # kind -> actions to play first
        self.fail_always: dict[str, Any] = {}  # kind -> action for every request

    @staticmethod
    def kind(request: httpx.Request) -> str:
        if request.url.host == "hacker-news.firebaseio.com":
            return "firebase"
        if request.url.path.endswith("/search_by_date"):
            return "search"
        if "/items/" in request.url.path:
            return "items"
        return "other"

    def count(self, kind: str) -> int:
        return sum(1 for r in self.requests if self.kind(r) == kind)

    def fail_all(self, action: Any) -> None:
        for kind in ("search", "items", "firebase"):
            self.fail_always[kind] = action

    @staticmethod
    def _play(action: Any) -> httpx.Response:
        if isinstance(action, Exception):
            raise action
        if isinstance(action, httpx.Response):
            return action
        return httpx.Response(action)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        kind = self.kind(request)
        queue = self.fail_next.get(kind)
        if queue:
            return self._play(queue.pop(0))
        if kind in self.fail_always:
            return self._play(self.fail_always[kind])
        if kind == "search":
            query = request.url.params.get("query", "")
            hits = self.hiring_hits if "hiring" in query else self.freelancer_hits
            return httpx.Response(200, json={"hits": hits})
        if kind == "items":
            tid = request.url.path.rsplit("/", 1)[1]
            if tid in self.items:
                return httpx.Response(200, json=self.items[tid])
            return httpx.Response(404, json={"error": "not found"})
        if kind == "firebase":
            key = request.url.path.removeprefix("/v0/").removesuffix(".json")
            return httpx.Response(
                200, content=json.dumps(self.firebase.get(key)).encode(),
                headers={"content-type": "application/json"},
            )
        return httpx.Response(404)

    def item_ids_requested(self) -> list[str]:
        return [r.url.path.rsplit("/", 1)[1] for r in self.requests if self.kind(r) == "items"]


def standard_fake(hiring_children=None, freelancer_children=None) -> FakeHN:
    return FakeHN(
        hiring_hits=[
            hit(100, HIRING_TITLE, NOV),
            hit(90, WANTED_TITLE, NOV),  # must be ignored
            hit(80, HIRING_OLD_TITLE, OCT),
        ],
        freelancer_hits=[hit(200, FREELANCER_TITLE, NOV), hit(190, FREELANCER_OLD_TITLE, OCT)],
        items={
            "100": thread(100, HIRING_TITLE, hiring_children if hiring_children is not None
                          else default_hiring_children()),
            "80": thread(80, HIRING_OLD_TITLE, [comment(801, text="Old hiring post", ts=TS - 86400 * 30)]),
            "200": thread(200, FREELANCER_TITLE, freelancer_children if freelancer_children is not None
                          else default_freelancer_children()),
            "190": thread(190, FREELANCER_OLD_TITLE,
                          [comment(1901, text="SEEKING FREELANCER | Old", ts=TS - 86400 * 30)]),
        },
    )


# ---------------------------------------------------------------- runners
def run_fetch(fake: FakeHN, *, adapter_kw: dict | None = None, **fetch_kw: Any):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    async def go() -> FetchResult:
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client:
            adapter = HackerNewsAdapter(client=client, sleep=fake_sleep, **(adapter_kw or {}))
            return await adapter.fetch_new_items(**fetch_kw)

    return asyncio.run(go()), sleeps


def run_health(fake: FakeHN) -> SourceHealth:
    async def go() -> SourceHealth:
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client:
            return await HackerNewsAdapter(client=client, sleep=_no_sleep).health_check()

    return asyncio.run(go())


async def _no_sleep(_: float) -> None:
    return None


def by_id(items: list[RawItem]) -> dict[str, RawItem]:
    return {i.source_item_id: i for i in items}


def ids(items: list[RawItem], thread_type: str | None = None) -> set[str]:
    return {i.source_item_id for i in items
            if thread_type is None or i.extra["thread_type"] == thread_type}


# ---------------------------------------------------------------- core behaviour
def test_normal_thread_items_have_correct_fields():
    result, _ = run_fetch(standard_fake(), threads_per_type=1)
    assert result.errors == []
    item = by_id(result.items)["1001"]
    assert isinstance(item, RawItem)
    assert item.source_id == "hackernews"
    assert item.source_item_id == "1001"
    assert item.source_url == "https://news.ycombinator.com/item?id=1001"
    assert item.thread == HIRING_TITLE
    assert item.author == "alice"
    assert item.text == RAW_TEXT  # raw HTML, unchanged
    assert item.extra == {"thread_id": "100", "thread_type": "hiring"}
    assert result.threads_checked == [
        f"{HIRING_TITLE} (id 100)",
        f"{FREELANCER_TITLE} (id 200)",
    ]


def test_nested_replies_are_excluded():
    result, _ = run_fetch(standard_fake(), threads_per_type=1)
    assert "1002" not in ids(result.items)   # reply in the hiring thread
    assert "2007" not in ids(result.items)   # reply in the freelancer thread


def test_deleted_dead_and_empty_are_skipped():
    result, _ = run_fetch(standard_fake(), threads_per_type=1)
    assert ids(result.items, "hiring") == {"1001", "1003"}


def test_known_ids_are_skipped():
    result, _ = run_fetch(standard_fake(), known_ids={"1001", "2001"}, threads_per_type=1)
    assert "1001" not in ids(result.items)
    assert "2001" not in ids(result.items)
    assert {"1003", "2003"} <= ids(result.items)


def test_freelancer_thread_keeps_only_seeking_freelancer():
    result, _ = run_fetch(standard_fake(), threads_per_type=1)
    assert ids(result.items, "freelancer") == {"2001", "2003", "2004"}
    assert all(i.extra["thread_type"] == "freelancer" for i in result.items if i.source_item_id.startswith("20"))


def test_posted_at_is_timezone_aware_utc():
    result, _ = run_fetch(standard_fake(), threads_per_type=1)
    first = by_id(result.items)["1001"]
    assert first.posted_at == datetime(2026, 11, 2, 17, 26, 8, tzinfo=timezone.utc)
    for item in result.items:
        assert item.posted_at is not None
        assert item.posted_at.tzinfo is not None
        assert item.posted_at.utcoffset() == timedelta(0)


def test_posted_at_falls_back_to_created_at_string():
    fake = standard_fake(hiring_children=[comment(1008, created_at_i=None)])
    result, _ = run_fetch(fake, threads_per_type=1)
    assert by_id(result.items)["1008"].posted_at == datetime(2026, 11, 2, 17, 26, 8, tzinfo=timezone.utc)


def test_latest_threads_per_type_and_wanted_thread_ignored():
    fake = standard_fake()
    result, _ = run_fetch(fake, threads_per_type=2)
    assert result.errors == []
    requested = fake.item_ids_requested()
    assert requested == ["100", "80", "200", "190"]      # newest first, sequential
    assert "90" not in requested                         # "Who wants to be hired?" ignored
    assert {"801", "1901"} <= ids(result.items)


def test_threads_per_type_must_be_positive():
    fake = standard_fake()
    result, _ = run_fetch(fake, threads_per_type=0)
    assert result.items == [] and result.errors
    assert fake.requests == []


def test_malformed_comments_do_not_sink_the_thread():
    children = [comment(1001), "garbage", {"text": "no id", "type": "comment"}, comment(1003)]
    result, _ = run_fetch(standard_fake(hiring_children=children), threads_per_type=1)
    assert ids(result.items, "hiring") == {"1001", "1003"}
    assert any("malformed" in e for e in result.errors)


def test_user_agent_is_sent():
    fake = standard_fake()
    run_fetch(fake, threads_per_type=1)
    assert fake.requests
    assert all(r.headers["user-agent"] == USER_AGENT for r in fake.requests)
    assert USER_AGENT == "NectarAI/0.1 (personal job tool)"


# ---------------------------------------------------------------- retries and failures
def test_500_then_success_is_retried():
    fake = standard_fake()
    fake.fail_next["items"] = [500]
    result, sleeps = run_fetch(fake, threads_per_type=1)
    assert result.errors == []
    assert fake.item_ids_requested().count("100") == 2
    assert ids(result.items, "hiring") == {"1001", "1003"}
    assert len(sleeps) == 1 and 0 < sleeps[0] <= 3  # backoff 1s + up to 1s jitter


def test_429_honours_retry_after():
    fake = standard_fake()
    fake.fail_next["search"] = [httpx.Response(429, headers={"Retry-After": "7"})]
    result, sleeps = run_fetch(fake, threads_per_type=1)
    assert result.errors == []
    assert sleeps == [7.0]


def test_retry_after_is_capped():
    fake = standard_fake()
    fake.fail_next["search"] = [httpx.Response(429, headers={"Retry-After": "9999"})]
    _, sleeps = run_fetch(fake, threads_per_type=1)
    assert sleeps == [60.0]


@pytest.mark.parametrize("failure", [500, httpx.ConnectError("boom"), httpx.ReadTimeout("slow")])
def test_total_failure_fills_errors_and_never_raises(failure):
    fake = standard_fake()
    fake.fail_all(failure)
    result, _ = run_fetch(fake, threads_per_type=1)
    assert result.items == []
    assert result.threads_checked == []
    assert result.errors
    # 1 try + 3 retries per Algolia search, for each of the 2 thread types
    assert fake.count("search") == 8


def test_invalid_json_is_reported_not_raised():
    fake = standard_fake()
    fake.fail_next["search"] = [httpx.Response(200, content=b"<html>oops</html>")]
    result, _ = run_fetch(fake, threads_per_type=1)
    assert result.errors  # hiring discovery failed (and Firebase had nothing)
    assert ids(result.items, "freelancer") == {"2001", "2003", "2004"}  # other type unaffected


def test_missing_thread_type_still_returns_the_other():
    fake = standard_fake()
    fake.freelancer_hits = []
    result, _ = run_fetch(fake, threads_per_type=1)
    assert any("Freelancer? Seeking freelancer?" in e and "No" in e for e in result.errors)
    assert ids(result.items, "hiring") == {"1001", "1003"}
    assert result.threads_checked == [f"{HIRING_TITLE} (id 100)"]


# ---------------------------------------------------------------- Firebase fallback
def firebase_data() -> dict:
    return {
        "item/100": {"id": 100, "type": "story", "title": HIRING_TITLE, "time": TS, "kids": [1001, 1003, 1004]},
        "item/1001": {"id": 1001, "type": "comment", "by": "alice", "text": RAW_TEXT, "time": TS, "parent": 100},
        "item/1003": {"id": 1003, "type": "comment", "by": "bob", "text": "Globex | Python", "time": TS + 60},
        "item/1004": {"id": 1004, "type": "comment", "deleted": True, "time": TS},
    }


def test_firebase_fallback_when_algolia_thread_fetch_fails():
    fake = standard_fake()
    fake.firebase = firebase_data()
    fake.fail_always["items"] = 500
    result, _ = run_fetch(fake, threads_per_type=1)
    assert ids(result.items, "hiring") == {"1001", "1003"}
    item = by_id(result.items)["1001"]
    assert item.author == "alice"
    assert item.text == RAW_TEXT
    assert item.posted_at == datetime(2026, 11, 2, 17, 26, 8, tzinfo=timezone.utc)
    assert any("Firebase fallback" in e for e in result.errors)  # the freelancer thread has no Firebase data


def test_firebase_fallback_skips_known_ids_without_requesting_them():
    fake = standard_fake()
    fake.firebase = firebase_data()
    fake.fail_always["items"] = 500
    result, _ = run_fetch(fake, known_ids={"1003"}, threads_per_type=1)
    requested = [r.url.path for r in fake.requests if fake.kind(r) == "firebase"]
    assert "/v0/item/1003.json" not in requested
    assert ids(result.items, "hiring") == {"1001"}


def test_firebase_fallback_for_thread_discovery():
    fake = standard_fake()
    fake.fail_always["search"] = 500
    fake.firebase = {
        "user/whoishiring": {"submitted": [200, 100, 90]},
        "item/200": {"id": 200, "type": "story", "title": FREELANCER_TITLE, "time": TS},
        "item/100": {"id": 100, "type": "story", "title": HIRING_TITLE, "time": TS},
        "item/90": {"id": 90, "type": "story", "title": WANTED_TITLE, "time": TS},
    }
    result, _ = run_fetch(fake, threads_per_type=1)
    assert result.threads_checked == [f"{HIRING_TITLE} (id 100)", f"{FREELANCER_TITLE} (id 200)"]
    assert ids(result.items, "hiring") == {"1001", "1003"}
    assert any("Algolia thread search" in e for e in result.errors)
    assert "90" not in fake.item_ids_requested()


# ---------------------------------------------------------------- health check
def test_health_check_ok():
    health = run_health(standard_fake())
    assert health.ok is True
    assert health.checked_at.tzinfo is not None


def test_health_check_failure_is_reported_not_raised():
    fake = standard_fake()
    fake.fail_all(500)
    health = run_health(fake)
    assert health.ok is False
    assert health.message
    assert fake.count("search") == 1  # one light request, no retries


# ---------------------------------------------------------------- small units
@pytest.mark.parametrize("title,expected", [
    ("Ask HN: Who is hiring? (November 2026)", "hiring"),
    ("Ask HN: Freelancer? Seeking freelancer? (November 2026)", "freelancer"),
    ("Ask HN: Who wants to be hired? (November 2026)", "wanted"),
    ("Show HN: my project", None),
])
def test_classify_title(title, expected):
    assert classify_title(title) == expected


@pytest.mark.parametrize("text,expected", [
    ("SEEKING FREELANCER | React", True),
    ("seeking freelancer | react", True),
    ("<p>SEEKING FREELANCER | Go<p>x", True),
    ("SEEKING WORK | me", False),
    ("Hi<p>SEEKING FREELANCER later", False),
])
def test_seeking_freelancer_rule(text, expected):
    assert _is_seeking_freelancer(text) is expected


# ---------------------------------------------------------------- saved real fixtures (optional)
def _load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.skipif(
    not (FIXTURES / "thread_hiring.json").exists(),
    reason="run `python scripts/save_fixtures.py` to save real fixtures first",
)
def test_saved_real_fixtures_replay_cleanly():
    hiring = _load("thread_hiring.json")
    freelancer_present = (FIXTURES / "thread_freelancer.json").exists()
    items = {str(hiring["id"]): hiring}
    freelancer_hits: list = []
    if (FIXTURES / "threads_freelancer.json").exists():
        freelancer_hits = _load("threads_freelancer.json")["hits"]
    if freelancer_present:
        freelancer = _load("thread_freelancer.json")
        items[str(freelancer["id"])] = freelancer
    fake = FakeHN(hiring_hits=_load("threads_hiring.json")["hits"],
                  freelancer_hits=freelancer_hits, items=items)

    result, _ = run_fetch(fake, threads_per_type=1)

    assert not any("failed" in e or "Could not fetch" in e or "malformed" in e for e in result.errors), result.errors
    assert result.items
    top_level = {str(c["id"]) for t in items.values() for c in t["children"]}
    seen = [i.source_item_id for i in result.items]
    assert len(seen) == len(set(seen))
    for item in result.items:
        assert item.source_item_id in top_level
        assert item.source_url == f"https://news.ycombinator.com/item?id={item.source_item_id}"
        assert item.text.strip()
        assert item.posted_at is not None and item.posted_at.utcoffset() == timedelta(0)
        if item.extra["thread_type"] == "freelancer":
            assert _is_seeking_freelancer(item.text)


# ---------------------------------------------------------------- live (skipped by default)
@pytest.mark.live
@pytest.mark.skipif(
    os.environ.get("NECTAR_LIVE") != "1",
    reason="live network test: run with NECTAR_LIVE=1 pytest -m live",
)
def test_live_hacker_news_smoke():
    async def go():
        adapter = HackerNewsAdapter()
        return await adapter.health_check(), await adapter.fetch_new_items(threads_per_type=1)

    health, result = asyncio.run(go())
    assert health.ok, health.message
    assert result.threads_checked
    assert result.items
    assert all(i.posted_at and i.posted_at.utcoffset() == timedelta(0) for i in result.items)
