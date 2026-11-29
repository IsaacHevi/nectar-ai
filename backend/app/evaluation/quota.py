"""Daily counter (persisted in SQLite, resets by UTC date) + per-minute throttle.

`acquire()` is called before every provider request. It sleeps (never fails)
to respect requests-per-minute, and returns False if the daily limit is hit or
`stop()` was called for this run.

`clock`, `sleep` and `today` are injectable so tests run instantly.
"""
import asyncio
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

from app.evaluation.cache import open_db


def _utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


class Quota:
    def __init__(
        self,
        db_path: str | Path,
        rpm: int = 10,
        rpd: int = 200,
        *,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
        today: Callable[[], str] | None = None,
    ):
        self.rpm = max(1, int(rpm))
        self.rpd = max(1, int(rpd))
        self._clock = clock or time.monotonic
        self.sleep = sleep or asyncio.sleep  # also used by the evaluator for backoff
        self._today = today or _utc_today
        self._conn = open_db(db_path)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS quota_daily (day TEXT PRIMARY KEY, count INTEGER NOT NULL)"
        )
        self._conn.commit()
        self._window: deque[float] = deque()
        self._stopped = False
        self._stop_reason: str | None = None
        self._lock: asyncio.Lock | None = None
        self._lock_loop: asyncio.AbstractEventLoop | None = None

    # ---- run-level stop
    def stop(self, reason: str = "quota exhausted") -> None:
        self._stopped = True
        self._stop_reason = reason

    def reset_run(self) -> None:
        self._stopped = False
        self._stop_reason = None

    @property
    def stopped(self) -> bool:
        return self._stopped

    @property
    def stop_reason(self) -> str | None:
        return self._stop_reason

    # ---- daily counter
    def used_today(self) -> int:
        row = self._conn.execute(
            "SELECT count FROM quota_daily WHERE day = ?", (self._today(),)
        ).fetchone()
        return int(row[0]) if row else 0

    def remaining_today(self) -> int:
        return max(0, self.rpd - self.used_today())

    @property
    def exhausted(self) -> bool:
        return self._stopped or self.used_today() >= self.rpd

    def _increment(self) -> None:
        self._conn.execute(
            "INSERT INTO quota_daily (day, count) VALUES (?, 1) "
            "ON CONFLICT(day) DO UPDATE SET count = count + 1",
            (self._today(),),
        )
        self._conn.commit()

    # ---- main entry
    def _get_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not loop:
            self._lock = asyncio.Lock()
            self._lock_loop = loop
        return self._lock

    async def acquire(self) -> bool:
        """Reserve one request. Sleeps for the per-minute limit; False if not allowed."""
        async with self._get_lock():
            if self._stopped:
                return False
            if self.used_today() >= self.rpd:
                return False
            while True:
                now = self._clock()
                while self._window and now - self._window[0] >= 60.0:
                    self._window.popleft()
                if len(self._window) < self.rpm:
                    break
                wait = 60.0 - (now - self._window[0]) + 0.01
                await self.sleep(max(wait, 0.0))
            self._window.append(self._clock())
            self._increment()
            return True
