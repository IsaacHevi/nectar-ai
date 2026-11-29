"""Filter 2: is remote work stated or allowed?"""
from __future__ import annotations

import re
from datetime import datetime

from app.contracts import FilterOutcome, FilterResult, Opportunity, UserProfile

from ._common import is_negated_before, make_result, window

NAME = "remote"

_REMOTE = re.compile(
    r"(?<![\w])(?:remote(?:ly)?(?![- ]?(?:sensing|controls?|servers?|desktop|repository|procedures?))"
    r"|work(?:ing)?\s+from\s+(?:home|anywhere)|wfh|telecommut\w*)(?![\w])",
    re.I,
)
_ONSITE = re.compile(
    r"(?<![\w])(?:on[- ]?site|in[- ]office|office[- ]based|in[- ]the[- ]office)(?![\w])"
    r"(?![- ]+(?:interviews?|visits?|days?|events?|meetups?|offsite))",
    re.I,
)
_HYBRID = re.compile(r"(?<![\w])hybrid(?![\w])", re.I)

# "remote is not available", "remote work isn't possible", "remote candidates will not ..."
_NEG_AFTER = re.compile(
    r"^[ \t]*(?:(?:work|working|positions?|roles?|candidates?|applicants?|options?|"
    r"is|are|will|be|can|do|does)[ \t]+){0,3}"
    r"(?:not\b|never\b|(?:is|are|do|does|was|were)n't|won't|can't|cannot\b)"
    r"|^[ \t]*[:\-][ \t]*(?:no|not)\b",
    re.I,
)
_INTERVIEW = re.compile(r"interview", re.I)


def _negated(text: str, m: re.Match[str]) -> bool:
    return is_negated_before(text, m) or bool(_NEG_AFTER.search(text[m.end(): m.end() + 40]))


def _interview_context(text: str, m: re.Match[str]) -> bool:
    ctx = text[max(0, m.start() - 40): m.end() + 15]
    return bool(_INTERVIEW.search(ctx))


def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
    text = opp.description_text or ""

    remote_yes: list[re.Match[str]] = []
    remote_no: list[re.Match[str]] = []
    for m in _REMOTE.finditer(text):
        if _interview_context(text, m):
            continue
        (remote_no if _negated(text, m) else remote_yes).append(m)
    onsite = [m for m in _ONSITE.finditer(text) if not _negated(text, m)]
    hybrid = [m for m in _HYBRID.finditer(text) if not _negated(text, m)]

    if remote_yes:
        extra = " (onsite/hybrid also mentioned, but remote is offered)" if (onsite or hybrid) else ""
        return make_result(
            NAME, FilterOutcome.PASS, f"Remote work is stated or allowed{extra}.",
            [remote_yes[0].group(0)],
        )
    if hybrid:
        if profile.allow_hybrid:
            return make_result(
                NAME, FilterOutcome.PASS, "Hybrid role and the profile allows hybrid.",
                [hybrid[0].group(0)],
            )
        return make_result(
            NAME, FilterOutcome.FAIL, "Hybrid role and the profile does not allow hybrid.",
            [hybrid[0].group(0)],
        )
    if onsite:
        return make_result(
            NAME, FilterOutcome.FAIL, "Onsite is required and remote is not offered.",
            [onsite[0].group(0)],
        )
    if remote_no:
        return make_result(
            NAME, FilterOutcome.FAIL, "The post says remote work is not offered.",
            [window(text, remote_no[0].start(), remote_no[0].end(), before=12, after=20)],
        )
    return make_result(NAME, FilterOutcome.UNKNOWN, "Post does not say whether the role is remote or onsite.")
