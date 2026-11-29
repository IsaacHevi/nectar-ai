"""Nectar AI backend. Phase 0: health check only."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.contracts import CONTRACT_VERSION
from app.db.session import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Nectar AI", lifespan=lifespan)


@app.get("/api/health")
def health() -> dict[str, object]:
    return {"status": "ok", "contract_version": CONTRACT_VERSION}
