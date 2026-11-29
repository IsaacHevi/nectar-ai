"""Filter 5: does the post ask the applicant to pay (fees, courses, equipment)?"""
from __future__ import annotations

import re
from datetime import datetime

from app.contracts import FilterOutcome, FilterResult, Opportunity, UserProfile

from ._common import is_negated_before, make_result, window

NAME = "pay_to_apply"

_REQ = r"(?:must|required to|need to|needs to|have to|will need to|are required to|obliged to|expected to)"

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("application fee", re.compile(
        r"\b(?:application|registration|enrol\w*|processing|admin\w*|training|onboarding|placement|"
        r"screening|assessment|vetting|sign-?up|joining|membership|interview|recruitment|"
        r"certification|exam)\s+(?:fees?|charges?)\b", re.I)),
    ("fee to apply", re.compile(
        r"\b(?:pay|paying|payable)\b[^.\n|]{0,50}\b(?:to apply|to join|to get started|to start|"
        r"to be considered|upfront|up-front|before (?:starting|you start))\b", re.I)),
    ("upfront payment", re.compile(
        r"\b(?:up-?front (?:fee|payment|cost|investment)|(?:security|refundable) deposit|"
        r"fee (?:is )?required)\b", re.I)),
    ("paid course", re.compile(r"\bpaid (?:courses?|bootcamps?|certifications?)\b", re.I)),
    ("required course", re.compile(
        r"\b" + _REQ + r"\s+(?:\w+\s+){0,2}(?:buy|purchase|pay for|enrol\w*(?: in)?|enroll(?: in)?)\s+"
        r"(?:a |an |our |the |this )?(?:paid\s+)?(?:course|training|bootcamp|certification|programme?)\b", re.I)),
    ("required equipment purchase", re.compile(
        r"\b" + _REQ + r"\s+(?:buy|purchase|pay for|acquire)\b[^.\n|]{0,40}\b"
        r"(?:equipment|laptop|computer|hardware|device|phone|kit|tools?|software|licen[cs]es?)\b", re.I)),
    ("required equipment purchase", re.compile(
        r"\b(?:equipment|laptop|starter kit|kit)\s+(?:purchase|fee|deposit)\b", re.I)),
]


def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
    text = opp.description_text or ""
    kinds: list[str] = []
    evidence: list[str] = []
    for kind, rx in _PATTERNS:
        for m in rx.finditer(text):
            if is_negated_before(text, m):
                continue
            kinds.append(kind)
            evidence.append(window(text, m.start(), m.end(), before=0, after=0))
    if kinds:
        return make_result(NAME, FilterOutcome.FAIL,
                           "Applicant would have to pay: " + ", ".join(dict.fromkeys(kinds)) + ".", evidence)
    return make_result(NAME, FilterOutcome.PASS, "No fee language found.")
