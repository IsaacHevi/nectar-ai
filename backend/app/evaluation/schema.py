"""GeminiOutput: exactly what Gemini must return. Maps to contracts.AiAssessment.

Notes for the google-genai structured-output converter:
- No default values (every field is required; nullable ones are `X | None`).
- Enums are expressed as Literal strings; they are mapped to contract enums here.
- Budgets are floats here (Decimal is not a JSON-schema primitive) and become
  Decimal in the AiAssessment.
"""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.contracts import (
    AiAssessment,
    AiState,
    Evidence,
    GhanaEligibility,
    PaymentStatus,
    RemoteStatus,
    WorkType,
)


class EvidenceItem(BaseModel):
    claim: str
    quote: str
    field: str


class GeminiOutput(BaseModel):
    summary: str
    work_type: Literal["freelance", "contract", "part_time", "full_time", "bounty", "unknown"]
    payment_status: Literal["paid", "unpaid", "commission_only", "unknown"]
    budget_min: float | None
    budget_max: float | None
    budget_currency: str | None
    remote_status: Literal["remote", "hybrid", "onsite", "unknown"]
    ghana_eligibility: Literal["yes", "no", "unknown"]
    skills: list[str]
    matched_skills: list[str]
    missing_requirements: list[str]
    application_method: str | None
    application_url: str | None
    organization: str | None
    fit_score: int = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    risk_flags: list[str]
    evidence: list[EvidenceItem]
    recommendation: Literal["apply", "review", "skip"]
    reason: str

    def to_assessment(self) -> AiAssessment:
        """Map to the shared contract. Metadata (model, version, time) is added by the evaluator."""

        def clean(items: list[str]) -> list[str]:
            return [s.strip() for s in items if s and s.strip()]

        def dec(value: float | None) -> Decimal | None:
            return None if value is None else Decimal(str(value))

        return AiAssessment(
            state=AiState.DONE,
            summary=self.summary.strip() or None,
            work_type=WorkType(self.work_type),
            payment_status=PaymentStatus(self.payment_status),
            budget_min=dec(self.budget_min),
            budget_max=dec(self.budget_max),
            budget_currency=(self.budget_currency or "").strip().upper() or None,
            remote_status=RemoteStatus(self.remote_status),
            ghana_eligibility=GhanaEligibility(self.ghana_eligibility),
            skills=clean(self.skills),
            matched_skills=clean(self.matched_skills),
            missing_requirements=clean(self.missing_requirements),
            application_method=(self.application_method or "").strip() or None,
            application_url=(self.application_url or "").strip() or None,
            organization=(self.organization or "").strip() or None,
            fit_score=self.fit_score,
            confidence=self.confidence,
            risk_flags=clean(self.risk_flags),
            evidence=[
                Evidence(claim=e.claim, quote=e.quote, field=e.field or "description")
                for e in self.evidence
            ],
            recommendation=self.recommendation,
            reason=self.reason.strip() or None,
        )
