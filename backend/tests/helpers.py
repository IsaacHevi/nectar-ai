"""Shared test helpers (no pytest plugins needed: async code runs via asyncio.run)."""
import asyncio
import hashlib
import json
from uuid import uuid4

from app.contracts import HardFilterResult, Opportunity

DEFAULT_TEXT = (
    "Acme Labs | Python contractor | REMOTE worldwide | $60-80/hr\n"
    "3-month paid contract. Contractors from anywhere in the world are welcome. "
    "Stack: Python, FastAPI, PostgreSQL. Apply by email."
)


def run(coro):
    return asyncio.run(coro)


def make_opp(text: str = DEFAULT_TEXT, title: str = "Acme Labs - Python contractor",
             hard: HardFilterResult | None = HardFilterResult.PASS, **kw) -> Opportunity:
    oid = uuid4()
    return Opportunity(
        id=oid,
        source_id="hackernews",
        source_url="https://news.ycombinator.com/item?id=1",
        title=title,
        description_text=text,
        content_hash=hashlib.sha256(f"{oid}{title}{text}".encode()).hexdigest(),
        hard_filter_result=hard,
        **kw,
    )


def valid_payload(**over) -> dict:
    base = {
        "summary": "Paid 3-month Python contract, remote worldwide, $60-80/hr.",
        "work_type": "contract",
        "payment_status": "paid",
        "budget_min": 60,
        "budget_max": 80,
        "budget_currency": "usd",
        "remote_status": "remote",
        "ghana_eligibility": "yes",
        "skills": ["Python", "FastAPI", "PostgreSQL"],
        "matched_skills": ["Python", "FastAPI", "PostgreSQL"],
        "missing_requirements": [],
        "application_method": "email",
        "application_url": None,
        "organization": "Acme Labs",
        "fit_score": 88,
        "confidence": 0.9,
        "risk_flags": [],
        "evidence": [
            {"claim": "Open to any country",
             "quote": "Contractors from anywhere in the world are welcome",
             "field": "description"},
            {"claim": "Pay rate", "quote": "$60-80/hr", "field": "description"},
        ],
        "recommendation": "apply",
        "reason": "Strong skill match, paid, remote and open to Ghana.",
    }
    base.update(over)
    return base


def valid_json(**over) -> str:
    return json.dumps(valid_payload(**over))


class FakeApiError(Exception):
    """Looks like an SDK HTTP error: has .code and a message."""

    def __init__(self, code: int, message: str = "error"):
        super().__init__(f"{code} {message}")
        self.code = code


class FakeClock:
    """Injected clock + sleep: sleeping advances time instantly."""

    def __init__(self):
        self.t = 1000.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds
