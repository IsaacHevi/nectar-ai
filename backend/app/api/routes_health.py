from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import text

from app.contracts import CONTRACT_VERSION

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def api_health(request: Request) -> dict[str, object]:
    db_ok = False
    try:
        with request.app.state.session_factory() as session:
            session.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        pass
    try:
        gemini_configured = not request.app.state.config_loader().missing()
    except Exception:
        gemini_configured = False
    # Booleans only: never the key, model name or any env value.
    return {
        "ok": True,
        "db_ok": db_ok,
        "gemini_configured": gemini_configured,
        "contract_version": CONTRACT_VERSION,
    }
