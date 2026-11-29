"""Filter 6 (advisory unless it fails): has the post been filled or closed?"""
from __future__ import annotations

import re
from datetime import datetime

from app.contracts import FilterOutcome, FilterResult, Opportunity, UserProfile

from ._common import make_result

NAME = "open_status"

_NOUN = r"(?:position|role|job|opening|vacanc(?:y|ies)|posting|post|opportunity|listing|search|requisition|req)"
_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?<![\w])" + _NOUN + r"\s+(?:(?:has|have|is|are|was|were)\s+)?(?:(?:now|already|been|since)\s+)*(?:filled|closed)(?![\w])", re.I),
    re.compile(r"(?<![\w])we(?:'ve|\s+have)?\s+(?:now\s+|already\s+|just\s+)?filled(?![\w])", re.I),
    re.compile(r"(?<![\w])no\s+longer\s+(?:hiring|accepting|taking|recruiting|looking|open|available|seeking)(?![\w])", re.I),
    re.compile(r"(?<![\w])not\s+(?:hiring|accepting(?:\s+applications)?)\s+(?:anymore|any\s+more|any\s+longer)(?![\w])", re.I),
    re.compile(r"(?<![\w])stopped\s+(?:hiring|accepting)(?![\w])", re.I),
    re.compile(r"(?<![\w])(?:applications?|hiring|recruitment|recruiting)\s+(?:(?:is|are|has|have)\s+)?(?:(?:now|been)\s+)*closed(?![\w])", re.I),
    re.compile(r"\[\s*(?:filled|closed)\s*\]", re.I),
    re.compile(r"(?<![\w])(?:edit|update)\s*:\s*(?:this\s+)?(?:(?:position|role)\s+)?(?:is\s+)?(?:now\s+)?(?:filled|closed)(?![\w])", re.I),
    re.compile(r"^\s*(?:filled|closed)(?:\s*[:!.]|\s+-\s)", re.I),
]


def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
    text = opp.description_text or ""
    for rx in _PATTERNS:
        m = rx.search(text)
        if m:
            return make_result(NAME, FilterOutcome.FAIL,
                               "The post says the position is filled or closed.", [m.group(0)])
    return make_result(NAME, FilterOutcome.UNKNOWN,
                       "No sign the post is filled or closed, but it cannot be confirmed as still open.")
