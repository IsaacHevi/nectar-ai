from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import field_validator, model_validator
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.contracts import UserProfile, default_profile
from app.pipeline.repository import get_profile, save_profile

router = APIRouter(prefix="/api/profile", tags=["profile"])


class ProfileIn(UserProfile):
    """UserProfile plus API-level validation (contracts.py stays untouched)."""

    @field_validator("portfolio_url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        if not v.startswith(("http://", "https://")):
            raise ValueError("portfolio_url must start with http:// or https://")
        return v

    @field_validator("freshness_hours")
    @classmethod
    def _fresh(cls, v: int) -> int:
        if v < 1:
            raise ValueError("freshness_hours must be at least 1")
        return v

    @field_validator("strong_threshold", "possible_threshold")
    @classmethod
    def _range(cls, v: int) -> int:
        if not 0 <= v <= 100:
            raise ValueError("thresholds must be between 0 and 100")
        return v

    @model_validator(mode="after")
    def _order(self) -> "ProfileIn":
        if self.possible_threshold >= self.strong_threshold:
            raise ValueError("possible_threshold must be lower than strong_threshold")
        return self


@router.get("", response_model=UserProfile)
def read_profile(db: Session = Depends(get_db)) -> UserProfile:
    return get_profile(db) or default_profile()


@router.put("", response_model=UserProfile)
def write_profile(body: ProfileIn, db: Session = Depends(get_db)) -> UserProfile:
    profile = UserProfile.model_validate(body.model_dump())
    return save_profile(db, profile, bump=True)
