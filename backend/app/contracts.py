"""
contracts.py -- shared data shapes for Nectar AI.

RULES
- Every phase imports from this file. No phase may redefine or change these models.
- If a model must change, change it HERE first, bump CONTRACT_VERSION, then update phases.
- Unknown facts stay None / "unknown". Never guess.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

CONTRACT_VERSION = 1


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- enums
class WorkType(str, Enum):
    FREELANCE = "freelance"
    CONTRACT = "contract"
    PART_TIME = "part_time"
    FULL_TIME = "full_time"
    BOUNTY = "bounty"
    UNKNOWN = "unknown"


class PaymentStatus(str, Enum):
    PAID = "paid"
    UNPAID = "unpaid"
    COMMISSION_ONLY = "commission_only"
    UNKNOWN = "unknown"


class RemoteStatus(str, Enum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"


class GhanaEligibility(str, Enum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class FilterOutcome(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"


class HardFilterResult(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    REVIEW = "review"  # no clear failure, but a critical fact is unknown


class OpportunityStatus(str, Enum):
    NEW = "new"
    REVIEWING = "reviewing"
    READY_TO_APPLY = "ready_to_apply"
    APPLIED = "applied"
    INTERVIEW = "interview"
    REJECTED = "rejected"
    WON = "won"
    CLOSED = "closed"
    DISMISSED = "dismissed"


class AiState(str, Enum):
    PENDING = "pending"          # not evaluated yet
    DONE = "done"
    UNAVAILABLE = "unavailable"  # quota exhausted / no key
    FAILED = "failed"            # invalid output twice -> manual review


# ---------------------------------------------------------------- Phase 1 output
class RawItem(BaseModel):
    """What a source adapter returns. Untrusted text. No interpretation yet."""
    source_id: str                      # e.g. "hackernews"
    source_item_id: str | None = None   # e.g. HN comment id
    source_url: str                     # direct link to the original post
    thread: str | None = None           # e.g. "Ask HN: Who is hiring? (November 2026)"
    author: str | None = None
    text: str                           # raw text (HTML allowed; Phase 2 cleans it)
    posted_at: datetime | None = None
    fetched_at: datetime = Field(default_factory=utcnow)
    extra: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------- shared small models
class Evidence(BaseModel):
    claim: str
    quote: str   # must be a short excerpt that really appears in the source text
    field: str = "description"


class FilterResult(BaseModel):
    """Phase 3 output: one per hard filter."""
    filter_name: str  # paid | remote | ghana | freshness | relevance | pay_to_apply | open_status
    outcome: FilterOutcome
    reason: str       # always filled
    evidence: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------- Phase 4 output
class AiAssessment(BaseModel):
    state: AiState = AiState.PENDING
    summary: str | None = None
    work_type: WorkType = WorkType.UNKNOWN
    payment_status: PaymentStatus = PaymentStatus.UNKNOWN
    budget_min: Decimal | None = None
    budget_max: Decimal | None = None
    budget_currency: str | None = None
    remote_status: RemoteStatus = RemoteStatus.UNKNOWN
    ghana_eligibility: GhanaEligibility = GhanaEligibility.UNKNOWN
    skills: list[str] = Field(default_factory=list)
    matched_skills: list[str] = Field(default_factory=list)
    missing_requirements: list[str] = Field(default_factory=list)
    application_method: str | None = None
    application_url: str | None = None
    organization: str | None = None
    fit_score: int | None = Field(default=None, ge=0, le=100)
    confidence: float | None = Field(default=None, ge=0, le=1)
    risk_flags: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    recommendation: Literal["apply", "review", "skip"] | None = None
    reason: str | None = None
    model_name: str | None = None
    prompt_version: str | None = None
    evaluated_at: datetime | None = None


# ---------------------------------------------------------------- Phase 5 output
class ScoreBreakdown(BaseModel):
    skill_match: int = Field(0, ge=0, le=30)
    work_type: int = Field(0, ge=0, le=15)
    eligibility_clarity: int = Field(0, ge=0, le=15)
    payment_clarity: int = Field(0, ge=0, le=15)
    freshness: int = Field(0, ge=0, le=10)
    seniority_fit: int = Field(0, ge=0, le=10)
    application_route: int = Field(0, ge=0, le=5)

    @property
    def total(self) -> int:
        return (self.skill_match + self.work_type + self.eligibility_clarity
                + self.payment_clarity + self.freshness + self.seniority_fit
                + self.application_route)


class Bucket(str, Enum):
    STRONG = "strong"      # 80-100 and hard filter pass
    POSSIBLE = "possible"  # 60-79 or hard filter review
    LOW = "low"            # below 60
    EXCLUDED = "excluded"  # hard filter fail


# ---------------------------------------------------------------- the canonical record
class Opportunity(BaseModel):
    """Phase 2 creates it from RawItem; Phases 3-5 fill in the rest; Phase 7 stores it."""
    id: UUID = Field(default_factory=uuid4)
    source_id: str
    source_item_id: str | None = None
    source_url: str                      # canonical URL
    title: str
    organization: str | None = None
    description_text: str                # cleaned plain text
    source_excerpt: str | None = None
    posted_at: datetime | None = None
    discovered_at: datetime = Field(default_factory=utcnow)
    last_seen_at: datetime = Field(default_factory=utcnow)
    last_checked_at: datetime | None = None
    application_deadline: datetime | None = None

    work_type: WorkType = WorkType.UNKNOWN
    payment_status: PaymentStatus = PaymentStatus.UNKNOWN
    budget_min: Decimal | None = None
    budget_max: Decimal | None = None
    budget_currency: str | None = None
    location_text: str | None = None
    remote_status: RemoteStatus = RemoteStatus.UNKNOWN
    eligible_countries: list[str] | None = None
    excluded_countries: list[str] | None = None
    ghana_eligibility: GhanaEligibility = GhanaEligibility.UNKNOWN
    skills: list[str] = Field(default_factory=list)
    seniority: str | None = None
    application_method: str | None = None
    application_url: str | None = None

    hard_filter_result: HardFilterResult | None = None
    filter_results: list[FilterResult] = Field(default_factory=list)
    ai: AiAssessment = Field(default_factory=AiAssessment)
    score: ScoreBreakdown | None = None
    bucket: Bucket | None = None

    content_hash: str
    status: OpportunityStatus = OpportunityStatus.NEW
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


# ---------------------------------------------------------------- profile
class UserProfile(BaseModel):
    """Editable. Seeded by default_profile(). Bump `version` on every edit (cache key)."""
    version: int = 1
    base_country: str = "Ghana"
    remote_only: bool = True
    allow_hybrid: bool = False
    availability: str = "full-time"
    portfolio_url: str = "https://isaachevi.vercel.app/"
    skills: list[str] = Field(default_factory=list)
    seniority: str | None = None
    opportunity_types: list[WorkType] = Field(default_factory=list)
    min_budget: Decimal | None = None       # unset until the user supplies one
    excluded_countries: list[str] = Field(default_factory=list)
    preferred_timezones: list[str] = Field(default_factory=list)
    freshness_hours: int = 72
    strong_threshold: int = 80
    possible_threshold: int = 60


def default_profile() -> UserProfile:
    return UserProfile(
        skills=[
            "JavaScript", "TypeScript", "React", "Next.js", "Node.js", "Python",
            "FastAPI", "PostgreSQL", "MongoDB", "REST APIs", "LLM integrations",
            "AI agents", "Workflow automation",
        ],
        opportunity_types=[
            WorkType.FREELANCE, WorkType.CONTRACT, WorkType.PART_TIME,
            WorkType.FULL_TIME, WorkType.BOUNTY,
        ],
    )
