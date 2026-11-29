from app.evaluation import Quota
from helpers import run


# l) per-minute throttle sleeps (fake clock, so the test is instant)
def test_per_minute_throttle_sleeps(db_path, clock):
    quota = Quota(db_path, rpm=2, rpd=1000, clock=clock.monotonic, sleep=clock.sleep)

    async def go():
        return [await quota.acquire() for _ in range(3)]

    assert run(go()) == [True, True, True]
    assert len(clock.sleeps) == 1
    assert 59.9 <= clock.sleeps[0] <= 60.1  # waited for the first request to leave the window


def test_no_sleep_under_the_limit(db_path, clock):
    quota = Quota(db_path, rpm=5, rpd=1000, clock=clock.monotonic, sleep=clock.sleep)

    async def go():
        return [await quota.acquire() for _ in range(5)]

    assert all(run(go()))
    assert clock.sleeps == []


def test_daily_limit_is_persisted(db_path, clock):
    q1 = Quota(db_path, rpm=1000, rpd=2, clock=clock.monotonic, sleep=clock.sleep)

    async def take(q, n):
        return [await q.acquire() for _ in range(n)]

    assert run(take(q1, 3)) == [True, True, False]
    q2 = Quota(db_path, rpm=1000, rpd=2, clock=clock.monotonic, sleep=clock.sleep)  # new process, same file
    assert q2.used_today() == 2 and q2.exhausted
    assert run(take(q2, 1)) == [False]


def test_daily_count_resets_by_utc_date(db_path, clock):
    day = {"value": "2026-11-29"}
    q = Quota(db_path, rpm=1000, rpd=1, clock=clock.monotonic, sleep=clock.sleep, today=lambda: day["value"])

    async def take():
        return await q.acquire()

    assert run(take()) is True
    assert run(take()) is False
    day["value"] = "2026-11-30"
    assert run(take()) is True


def test_stop_blocks_further_calls(db_path, clock):
    q = Quota(db_path, rpm=1000, rpd=1000, clock=clock.monotonic, sleep=clock.sleep)
    q.stop("429")

    async def take():
        return await q.acquire()

    assert run(take()) is False and q.stopped and q.stop_reason == "429"
    q.reset_run()
    assert run(take()) is True
