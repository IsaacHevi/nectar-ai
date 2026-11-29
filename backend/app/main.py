"""FastAPI app. Run locally ONLY:

    uvicorn app.main:app --host 127.0.0.1 --port 8000

No authentication. Never bind to 0.0.0.0.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.api import routes_health, routes_opportunities, routes_profile, routes_scans
from app.db.session import init_db, make_engine
from app.pipeline.factory import ScanDeps, build_scan_deps, load_eval_config
from app.pipeline.repository import finish_scan, init_pipeline_db, list_running_scans

logger = logging.getLogger("nectar.api")

ALLOWED_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]


def _fail_interrupted_scans(app: FastAPI) -> None:
    """A scan row left 'running' by a crash/restart would block 'Scan now' forever
    (single local process, so nothing else can legitimately own it)."""
    with app.state.session_factory() as s:
        for run in list_running_scans(s):
            if run.id is not None:
                finish_scan(s, run.id, "failed", error="Interrupted by a server restart.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db(app.state.engine)
    init_pipeline_db(app.state.engine)
    _fail_interrupted_scans(app)
    yield
    tasks = list(app.state.scan_tasks)
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


def create_app(
    engine: Engine | None = None,
    *,
    scan_deps_factory: Callable[[], ScanDeps] | None = None,
    config_loader: Callable[[], object] | None = None,
) -> FastAPI:
    app = FastAPI(title="Nectar AI", lifespan=lifespan)
    app.state.engine = engine or make_engine()
    app.state.session_factory = sessionmaker(bind=app.state.engine, expire_on_commit=False)
    app.state.scan_deps_factory = scan_deps_factory or build_scan_deps
    app.state.config_loader = config_loader or load_eval_config
    app.state.scan_lock = asyncio.Lock()
    app.state.scan_tasks = set()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    app.include_router(routes_health.router)
    app.include_router(routes_opportunities.router)
    app.include_router(routes_scans.router)
    app.include_router(routes_profile.router)

    @app.get("/health")
    def health() -> dict[str, object]:  # kept from earlier phases
        return {"status": "ok"}

    return app


app = create_app()
