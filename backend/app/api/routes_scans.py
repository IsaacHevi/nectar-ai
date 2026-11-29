from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.deps import as_utc
from app.evaluation.provider import redact
from app.pipeline.repository import (
    ScanRun,
    finish_scan,
    get_latest_scan,
    list_running_scans,
)
from app.pipeline.scan import ScanAlreadyRunning, run_scan

logger = logging.getLogger("nectar.api.scans")
router = APIRouter(prefix="/api/scans", tags=["scans"])


# ---- shape the frontend expects (src/types/api.ts) --------------------------
class ScanCountsOut(BaseModel):
    fetched: int = 0
    new: int = 0
    duplicates: int = 0
    evaluated: int = 0
    strong: int = 0
    possible: int = 0
    low: int = 0
    excluded: int = 0


class ScanRunOut(BaseModel):
    id: str
    state: Literal["running", "done", "failed"]
    started_at: datetime
    finished_at: datetime | None
    counts: ScanCountsOut
    errors: list[str]


# Backend counts keys are a black box; accept the likely spellings.
_ALIASES = {
    "fetched": ("fetched", "found", "items_found"),
    "new": ("new", "items_new", "new_items"),
    "duplicates": ("duplicates", "duplicate", "dupes"),
    "evaluated": ("evaluated", "ai_evaluated", "evaluations"),
    "strong": ("strong",),
    "possible": ("possible",),
    "low": ("low",),
    "excluded": ("excluded",),
}


def _count(counts: dict[str, Any], names: tuple[str, ...]) -> int:
    for n in names:
        v = counts.get(n)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return int(v)
    return 0


def scan_to_out(scan: ScanRun) -> ScanRunOut:
    raw_state = str(scan.state)
    state = "running" if raw_state == "running" else ("failed" if raw_state in ("failed", "error") else "done")
    counts = scan.counts or {}
    return ScanRunOut(
        id=str(scan.id),
        state=state,
        started_at=as_utc(scan.started_at),
        finished_at=as_utc(scan.finished_at),
        counts=ScanCountsOut(**{k: _count(counts, a) for k, a in _ALIASES.items()}),
        errors=list(scan.errors or []),
    )


def _running_response(out: ScanRunOut) -> JSONResponse:
    return JSONResponse(status_code=409, content=out.model_dump(mode="json"))


# ---- background execution ----------------------------------------------------
def _fail_running(app: FastAPI, message: str) -> None:
    try:
        with app.state.session_factory() as s:
            for run in list_running_scans(s):
                if run.id is not None:
                    finish_scan(s, run.id, "failed", error=message)
    except Exception as exc:  # pragma: no cover
        logger.error("could not mark scan failed: %s", type(exc).__name__)


async def _background_scan(app: FastAPI) -> None:
    deps = None
    try:
        deps = app.state.scan_deps_factory()
        with app.state.session_factory() as session:
            await run_scan(
                session, deps.adapter, deps.provider, deps.quota, deps.cache,
                profile=None, max_evals=deps.max_evals,
            )
    except (ScanAlreadyRunning, asyncio.CancelledError):
        raise
    except Exception as exc:
        # Log the class and a redacted message only; never secrets.
        logger.error("scan crashed: %s: %s", type(exc).__name__, redact(str(exc)))
        _fail_running(app, f"Scan crashed ({type(exc).__name__}). See the server log.")
    finally:
        if deps is not None:
            deps.close()


def _swallow(task: asyncio.Task) -> None:
    if not task.cancelled():
        task.exception()  # marks it retrieved; poller reads it too


@router.post("", status_code=202, response_model=ScanRunOut, responses={409: {"model": ScanRunOut}})
async def start_scan(request: Request):
    app = request.app
    sf = app.state.session_factory
    async with app.state.scan_lock:
        with sf() as s:
            running = list_running_scans(s)
        if running:
            return _running_response(scan_to_out(running[0]))

        task = asyncio.create_task(_background_scan(app))
        app.state.scan_tasks.add(task)
        task.add_done_callback(app.state.scan_tasks.discard)
        task.add_done_callback(_swallow)

        loop = asyncio.get_running_loop()
        deadline = loop.time() + 5.0
        while loop.time() < deadline:
            with sf() as s:
                running = list_running_scans(s)
            if running:
                return scan_to_out(running[0])
            if task.done():
                exc = None if task.cancelled() else task.exception()
                with sf() as s:
                    running = list_running_scans(s)
                    latest = get_latest_scan(s)
                if isinstance(exc, ScanAlreadyRunning) and running:
                    return _running_response(scan_to_out(running[0]))
                if latest is not None:
                    return scan_to_out(latest)
                raise HTTPException(status_code=500, detail="The scan could not be started.")
            await asyncio.sleep(0.02)
        raise HTTPException(status_code=504, detail="The scan did not start in time.")


@router.get("/latest", response_model=ScanRunOut | None)
def latest_scan(request: Request):
    with request.app.state.session_factory() as s:
        scan = get_latest_scan(s)
    return scan_to_out(scan) if scan else None
