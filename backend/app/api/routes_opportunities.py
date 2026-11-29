from __future__ import annotations

from enum import Enum
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import fix_opportunity, get_db, parse_uuid
from app.contracts import Bucket, Opportunity, OpportunityStatus
from app.pipeline.repository import get_opportunity, list_opportunities, update_status

router = APIRouter(prefix="/api/opportunities", tags=["opportunities"])

E = TypeVar("E", bound=Enum)


class OpportunityList(BaseModel):
    items: list[Opportunity]
    total: int


class StatusUpdate(BaseModel):
    status: OpportunityStatus


def _enum_or_none(enum_cls: type[E], raw: str | None, label: str) -> E | None:
    # The frontend always sends bucket=&status=&q=&sort= (empty = "no filter").
    if raw is None or not raw.strip():
        return None
    try:
        return enum_cls(raw.strip())
    except ValueError:
        allowed = ", ".join(e.value for e in enum_cls)
        raise HTTPException(status_code=422, detail=f"Invalid {label}. Allowed: {allowed}.")


@router.get("", response_model=OpportunityList)
def list_items(
    bucket: str | None = None,
    status: str | None = None,
    q: str | None = None,
    sort: str | None = None,
    db: Session = Depends(get_db),
) -> OpportunityList:
    bucket_v = _enum_or_none(Bucket, bucket, "bucket")
    status_v = _enum_or_none(OpportunityStatus, status, "status")
    sort_v = (sort or "").strip() or "score"
    if sort_v not in ("score", "newest"):
        raise HTTPException(status_code=422, detail="Invalid sort. Allowed: score, newest.")
    q_v = (q or "").strip() or None
    items = list_opportunities(db, bucket=bucket_v, status=status_v, q=q_v, sort=sort_v)
    return OpportunityList(items=[fix_opportunity(o) for o in items], total=len(items))


@router.get("/{opp_id}", response_model=Opportunity)
def get_one(opp_id: str, db: Session = Depends(get_db)) -> Opportunity:
    uid = parse_uuid(opp_id)
    opp = get_opportunity(db, uid) if uid else None
    if opp is None:
        raise HTTPException(status_code=404, detail="Opportunity not found.")
    return fix_opportunity(opp)


@router.patch("/{opp_id}/status", response_model=Opportunity)
def patch_status(opp_id: str, body: StatusUpdate, db: Session = Depends(get_db)) -> Opportunity:
    uid = parse_uuid(opp_id)
    updated = update_status(db, uid, body.status) if uid else None
    if updated is None:
        raise HTTPException(status_code=404, detail="Opportunity not found.")
    return fix_opportunity(updated)
