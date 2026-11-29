import asyncio
import time
from datetime import datetime, timezone
from threading import Event

from app.adapters.base import FetchResult, SourceHealth
from app.contracts import RawItem

COUNT_KEYS = {"fetched", "new", "duplicates", "evaluated", "strong", "possible", "low", "excluded"}


def sample_raw() -> RawItem:
    now = datetime.now(timezone.utc)
    return RawItem(
        source_id="hackernews", source_item_id="900001",
        source_url="https://news.ycombinator.com/item?id=900001",
        thread="Ask HN: Who is hiring? (November 2026)", author="acme_hr",
        text=("Acme Labs | Senior Python / FastAPI Developer | REMOTE (worldwide) | Contract | $60-80/hr"
              "<p>We are hiring a contract developer to build LLM integrations and REST APIs with "
              "Python, FastAPI and PostgreSQL. Fully remote, open to candidates in any country. "
              "Apply: jobs@acme-labs.example"),
        posted_at=now,
    )


class FakeAdapter:
    source_id = "hackernews"

    def __init__(self, gate: Event | None = None):
        self.gate = gate

    async def fetch_new_items(self, known_ids=None, threads_per_type=2):
        if self.gate is not None:
            for _ in range(1000):  # <= 10 s safety net
                if self.gate.is_set():
                    break
                await asyncio.sleep(0.01)
        return FetchResult(items=[sample_raw()], errors=[],
                           threads_checked=["Ask HN: Who is hiring? (November 2026)"])

    async def health_check(self):
        return SourceHealth(ok=True, message="fake", checked_at=datetime.now(timezone.utc))


def wait_done(client, timeout=10.0) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        s = client.get("/api/scans/latest").json()
        if s and s["state"] != "running":
            return s
        time.sleep(0.05)
    raise AssertionError("scan did not finish in time")


def test_post_returns_running_immediately_then_409_while_running(make_client):
    gate = Event()
    client = make_client(adapter=FakeAdapter(gate))
    t0 = time.time()
    r1 = client.post("/api/scans")
    assert time.time() - t0 < 3, "POST must not wait for the scan to finish"
    assert r1.status_code == 202
    first = r1.json()
    assert first["state"] == "running" and first["finished_at"] is None
    assert isinstance(first["id"], str)
    assert set(first["counts"]) == COUNT_KEYS

    r2 = client.post("/api/scans")
    assert r2.status_code == 409
    assert r2.json()["id"] == first["id"] and r2.json()["state"] == "running"

    gate.set()
    done = wait_done(client)
    assert done["id"] == first["id"] and done["state"] == "done"
    assert done["finished_at"] is not None


def test_latest_is_null_before_any_scan_then_latest_after(make_client):
    client = make_client()
    r = client.get("/api/scans/latest")
    assert r.status_code == 200 and r.json() is None
    first = client.post("/api/scans").json()
    done = wait_done(client)
    assert done["id"] == first["id"]
    assert set(done["counts"]) == COUNT_KEYS
    assert all(isinstance(v, int) for v in done["counts"].values())
    assert datetime.fromisoformat(done["started_at"]).tzinfo is not None


def test_scan_through_api_produces_visible_opportunities(make_client):
    # Depends on app.normalization.normalize accepting sample_raw(); if it returns
    # None for it, adjust the sample text above.
    client = make_client(adapter=FakeAdapter())
    assert client.get("/api/opportunities").json()["total"] == 0
    client.post("/api/scans")
    done = wait_done(client)
    assert done["state"] == "done", done
    body = client.get("/api/opportunities").json()
    assert body["total"] >= 1
    item = body["items"][0]
    assert item["source_id"] == "hackernews"
    assert client.get(f"/api/opportunities/{item['id']}").status_code == 200
