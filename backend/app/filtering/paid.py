"""Filter 1: is the gig explicitly paid?"""
from __future__ import annotations

import re
from datetime import datetime

from app.contracts import FilterOutcome, FilterResult, Opportunity, UserProfile

from ._common import is_negated_before, make_result, overlaps, window

NAME = "paid"

# Currency amounts: $150k, €50/hr, 60 USD, GBP 500 ...
_AMOUNT = re.compile(
    r"(?:[$€£]\s?\d[\d,]*(?:\.\d+)?(?:\s?(?P<s1>million|billion|[kmb]))?(?![\w])"
    r"|(?<![\w])\d[\d,]*(?:\.\d+)?\s?(?P<s2>[k])?\s?(?:USD|EUR|GBP)(?![\w])"
    r"|(?<![\w])(?:USD|EUR|GBP)\s?\d[\d,]*(?:\.\d+)?\s?[k]?(?![\w]))",
    re.I,
)
# Money that is clearly not pay (funding rounds, revenue ...).
_NOT_PAY_CONTEXT = re.compile(
    r"(?:raised|raising|funding|funded|valuation|valued|series\s+[a-e]|seed|arr|mrr|"
    r"revenue|backed|grant|prize)[^.|\n]{0,25}$",
    re.I,
)
_PAY_WORDS = re.compile(
    r"\b(?:salary|salaries|hourly rate|day rate|daily rate|pay rate|rate of pay|"
    r"paid (?:contract|position|role|gig|work|engagement|project|internship|freelance)|"
    r"competitive (?:salary|compensation|pay|rates?)|"
    r"(?:compensation|pay|salary) (?:range|band))\b",
    re.I,
)

_UNPAID = re.compile(
    r"\b(?:unpaid|volunteers?|volunteering|pro[- ]bono|"
    r"no (?:pay|salary|compensation|payment|stipend)|"
    r"without (?:pay|compensation|payment|salary)|not paid)\b",
    re.I,
)
_EQUITY_ONLY = re.compile(
    r"\b(?:equity[- ]only|only equity|equity (?:compensation )?only|"
    r"(?:paid|compensated) (?:solely|only|entirely|purely) (?:in|with|via) equity|"
    r"(?:compensation|pay|payment) (?:is|will be) (?:solely |only )?(?:in )?equity|"
    r"equity in lieu of (?:cash|salary|pay)|no cash|sweat equity|for equity (?:only|alone))\b",
    re.I,
)
_COMMISSION_ONLY = re.compile(
    r"\b(?:commission[- ]only|100% commission|straight commission|no base (?:salary|pay)|"
    r"(?:paid|compensated) (?:solely|only|entirely|purely) (?:on|by|via|through) commission)\b",
    re.I,
)


def _fails(text: str) -> list[tuple[str, re.Match[str]]]:
    out: list[tuple[str, re.Match[str]]] = []
    for kind, rx in (
        ("unpaid / volunteer", _UNPAID),
        ("equity-only", _EQUITY_ONLY),
        ("commission-only", _COMMISSION_ONLY),
    ):
        for m in rx.finditer(text):
            if not is_negated_before(text, m):
                out.append((kind, m))
    return out


def _pays(text: str, fail_spans: list[tuple[int, int]]) -> list[re.Match[str]]:
    out: list[re.Match[str]] = []
    for m in _AMOUNT.finditer(text):
        suffix = (m.group("s1") or "").lower()
        if suffix in {"m", "b", "million", "billion"}:
            continue  # "$5M" is funding/revenue, not a wage
        if _NOT_PAY_CONTEXT.search(text[max(0, m.start() - 40): m.start()]):
            continue
        out.append(m)
    for m in _PAY_WORDS.finditer(text):
        if not is_negated_before(text, m):
            out.append(m)
    return [m for m in out if not overlaps(m.span(), fail_spans)]


def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
    text = opp.description_text or ""
    fails = _fails(text)
    fail_spans = [m.span() for _, m in fails]
    pays = _pays(text, fail_spans)

    if fails and pays:
        return make_result(
            NAME, FilterOutcome.UNKNOWN,
            "Conflicting pay signals (unpaid/equity/commission language alongside pay terms); needs a human look.",
            [m.group(0) for _, m in fails] + [m.group(0) for m in pays],
        )
    if fails:
        kinds = sorted({k for k, _ in fails})
        return make_result(
            NAME, FilterOutcome.FAIL,
            f"Not paid in cash: {', '.join(kinds)}.",
            [window(text, m.start(), m.end(), before=15, after=15) for _, m in fails],
        )
    if pays:
        return make_result(
            NAME, FilterOutcome.PASS,
            "Explicit pay information found.",
            [m.group(0) for m in sorted(pays, key=lambda m: m.start())],
        )
    return make_result(NAME, FilterOutcome.UNKNOWN, "No explicit pay information in the post.")
