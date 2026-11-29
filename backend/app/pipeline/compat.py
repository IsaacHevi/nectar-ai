"""Single place where the pipeline imports the shared contract.

contracts.py was pasted without its location. It is imported as
``app.contracts`` if that exists, otherwise as top-level ``contracts``.
If neither is right, fix it HERE and nowhere else.
"""
from __future__ import annotations

try:  # pragma: no cover - depends on project layout
    import app.contracts as _c
except ModuleNotFoundError:  # pragma: no cover
    import contracts as _c  # type: ignore[no-redef]

AiAssessment = _c.AiAssessment
AiState = _c.AiState
Bucket = _c.Bucket
HardFilterResult = _c.HardFilterResult
Opportunity = _c.Opportunity
OpportunityStatus = _c.OpportunityStatus
RawItem = _c.RawItem
ScoreBreakdown = _c.ScoreBreakdown
UserProfile = _c.UserProfile
default_profile = _c.default_profile
utcnow = _c.utcnow

__all__ = [
    "AiAssessment", "AiState", "Bucket", "HardFilterResult", "Opportunity",
    "OpportunityStatus", "RawItem", "ScoreBreakdown", "UserProfile",
    "default_profile", "utcnow",
]
