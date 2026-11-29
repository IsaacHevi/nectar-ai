"""Filter 3: can someone in Ghana take this job?

PASS  : Ghana/Africa explicitly included, or worldwide/anywhere/global with no conflicting restriction.
FAIL  : Ghana/Africa excluded, the post limits to other places, or a profile.excluded_countries
        country is named as a location.
UNKNOWN: anything else (plain "REMOTE" with no country info is UNKNOWN, never PASS).
"""
from __future__ import annotations

import re
from datetime import datetime

from app.contracts import FilterOutcome, FilterResult, Opportunity, UserProfile

from ._common import make_result, window

NAME = "ghana"

# ------------------------------------------------------------------ places other than Ghana/Africa
_ABBR = r"(?-i:US|USA|U\.S\.A?\.?|UK|U\.K\.|EU|E\.U\.|EMEA|EEA|LATAM|APAC)"
_NAMES = (
    r"United States(?: of America)?|North America|America|Europe|European Union|United Kingdom|Britain|"
    r"Canada|Australia|New Zealand|Germany|France|Spain|Portugal|Italy|Netherlands|Ireland|Poland|"
    r"Sweden|Norway|Denmark|Finland|Switzerland|Austria|Belgium|India|Israel|Singapore|Japan|Brazil|"
    r"Mexico|Argentina|Colombia|Latin America|Asia|Middle East|Turkey|Ukraine|Estonia|Lithuania|"
    r"Czech(?:ia| Republic)|Romania|Philippines|China|UAE|South Africa|Nigeria|Kenya|Egypt"
)
_REGION = r"(?<![\w])(?:" + _ABBR + r"|(?:" + _NAMES + r"))(?![\w])"
_REGION_RE = re.compile(_REGION, re.I)
_PLACE = r"(?-i:[A-Z][\w.]*)(?:\s+(?-i:[A-Z][\w.]*))?"

# ------------------------------------------------------------------ Ghana / Africa
_AFRICA = re.compile(
    r"(?<![\w])(?:ghana(?:ian)?s?|(?:(?:west|east|north|central|sub-saharan)\s+)?(?<!south\s)africa(?:n)?s?)(?![\w])",
    re.I,
)
_EXCLUDED = re.compile(
    r"\b(?:not|no|except(?:ing)?|excluding|excl\.?|outside(?:\s+of)?|without)\s+(?:\w+\s+){0,3}?"
    r"(?:ghana|(?<!south\s)africa)\b"
    r"|\b(?:ghana|(?<!south\s)africa)\w*\s+(?:is\s+|are\s+)?(?:excluded|"
    r"not\s+(?:eligible|supported|allowed|accepted|permitted|considered))\b",
    re.I,
)
_ELIG_BEFORE = re.compile(
    r"\b(?:remote|anywhere|based|located|reside|residing|living|live|hiring|hire|candidates?|"
    r"developers?|engineers?|applicants?|eligible|eligibility|welcome|open to|including|includes?|"
    r"locations?|countr(?:y|ies)|regions?|time ?zones?|gmt|utc|worldwide|work(?:ing)? from)\b",
    re.I,
)
_ELIG_AFTER = re.compile(
    r"^(?:[- ]?based|\s+(?:ok|okay|welcome|friendly|eligible|candidates?|developers?|engineers?|"
    r"residents?|time ?zones?))\b",
    re.I,
)
_COMMERCIAL = re.compile(
    r"\b(?:customers?|clients?|users?|markets?|expand\w*|offices?|revenue|serving|serves?|"
    r"mission|impact|operations?)\b",
    re.I,
)

# ------------------------------------------------------------------ worldwide
_ANYWHERE = r"anywhere(?!\s+(?:in|within)\s+(?:the\s+)?(?!world\b)\w)"
_WORLDWIDE = re.compile(
    r"(?<![\w])(?:world[- ]?wide|anywhere in the world|(?:work(?:ing)?\s+)?from " + _ANYWHERE +
    r"|anywhere on (?:the )?(?:earth|planet)|any country|all countries|"
    r"no location (?:restrictions?|requirements?)|location[- ](?:independent|agnostic)|"
    r"remote[\s:(,/\-]{1,3}" + _ANYWHERE + r"|"
    r"(?:remote|hiring|team)[\s:(,/\-]{1,3}(?:globally|global|international(?:ly)?)|"
    r"(?:globally|global)\s+(?:remote|distributed|team|hiring|talent))(?![\w])",
    re.I,
)
_WW_IN_PAREN = re.compile(r"world[- ]?wide|global|anywhere|international|any country", re.I)
_REMOTE_PAREN = re.compile(r"(?<![\w])remote\b\s*[(\[]([^)\]\n]{1,80})[)\]]", re.I)

# ------------------------------------------------------------------ restrictions to other places
_RESTRICT_PLAIN = [
    re.compile(_REGION + r"[\s-]*only(?![\w])", re.I),
    re.compile(r"(?<![\w])only\s+(?:in\s+|within\s+|from\s+|for\s+|open\s+to\s+)?(?:the\s+)?" + _REGION, re.I),
    re.compile(_REGION + r"\s+(?:citizens?|residents?|nationals?|citizenship|residency|work\s+(?:authori[sz]ation|permit|eligibility))(?![\w])", re.I),
    re.compile(r"(?<![\w])(?:citizens?|residents?|nationals?)\s+of\s+(?:the\s+)?" + _REGION, re.I),
    re.compile(r"(?<![\w])remote\b[\s(,/\-:]{0,4}(?:in\s+|within\s+|from\s+|across\s+|only\s+)?(?:the\s+)?" + _REGION, re.I),
    re.compile(r"(?<![\w])anywhere\s+(?:in|within)\s+(?:the\s+)?" + _REGION, re.I),
]
# These capture the named place so "must reside in Ghana" is not mistaken for a restriction.
_RESTRICT_PLACE = [
    re.compile(
        r"(?<![\w])must\s+(?:currently\s+|permanently\s+|legally\s+|physically\s+)?"
        r"(?:reside|live|be\s+(?:located|based|resident|residing|living))\s+(?:in|within)\s+(?:the\s+)?"
        r"(?P<place>" + _PLACE + r")", re.I),
    re.compile(
        r"(?<![\w])(?:work|employment)\s+(?:authori[sz]ation|permit|eligibility)\s+"
        r"(?:in|for|to\s+work\s+in|within)\s+(?:the\s+)?(?P<place>" + _PLACE + r")", re.I),
    re.compile(
        r"(?<![\w])(?:authori[sz]ed|eligible|legally\s+(?:authori[sz]ed|entitled|permitted)|permitted|entitled)"
        r"\s+to\s+work\s+(?:in|within)\s+(?:the\s+)?(?P<place>" + _PLACE + r")", re.I),
    re.compile(r"(?<![\w])right\s+to\s+work\s+in\s+(?:the\s+)?(?P<place>" + _PLACE + r")", re.I),
]


def _excluded_country_hit(text: str, country: str) -> str | None:
    """A mention of a profile-excluded country that is not itself an exclusion phrase."""
    c = re.escape(country.strip())
    if not c:
        return None
    mention = re.compile(r"(?<![\w])" + c + r"(?![\w])", re.I)
    excl_before = re.compile(
        r"\b(?:not|no|except(?:ing)?|excluding|outside(?:\s+of)?|other\s+than|without)\s+(?:\w+\s+){0,3}$", re.I)
    for m in mention.finditer(text):
        if not excl_before.search(text[max(0, m.start() - 30): m.start()]):
            return window(text, m.start(), m.end(), before=15, after=10)
    return None


def _is_ghana_or_africa(place: str) -> bool:
    p = place.strip().lower()
    return bool(_AFRICA.fullmatch(p)) or p in {"anywhere", "the world", "world"}


def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
    text = opp.description_text or ""

    # 1. Ghana / Africa explicitly excluded.
    m = _EXCLUDED.search(text)
    if m:
        return make_result(NAME, FilterOutcome.FAIL, "The post excludes Ghana/Africa.",
                           [window(text, m.start(), m.end(), before=5, after=10)])

    # 2. A country the profile excludes is named as a location.
    for country in profile.excluded_countries:
        hit = _excluded_country_hit(text, country)
        if hit:
            return make_result(NAME, FilterOutcome.FAIL,
                               f"The post names {country}, which is in the profile's excluded countries.", [hit])

    includes: list[str] = []
    restrictions: list[tuple[int, str]] = []
    include_spans: list[tuple[int, int]] = []

    # 3. Explicit "REMOTE (...)" qualifiers.
    for m in _REMOTE_PAREN.finditer(text):
        content = m.group(1)
        if _AFRICA.search(content) or _WW_IN_PAREN.search(content):
            includes.append(m.group(0))
            include_spans.append(m.span())
        elif _REGION_RE.search(content):
            restrictions.append((m.start(), m.group(0)))

    # 4. Ghana / Africa named as an eligible place.
    for m in _AFRICA.finditer(text):
        if any(a <= m.start() < b for a, b in include_spans):
            continue
        ctx_before = text[max(0, m.start() - 45): m.start()]
        near = text[max(0, m.start() - 25): m.end() + 25]
        if _COMMERCIAL.search(near):
            continue
        if _ELIG_BEFORE.search(ctx_before) or _ELIG_AFTER.search(text[m.end(): m.end() + 20]):
            includes.append(window(text, m.start(), m.end(), before=25))

    # 5. Worldwide / anywhere / global.
    for m in _WORLDWIDE.finditer(text):
        if any(a <= m.start() < b for a, b in include_spans):
            continue
        if _COMMERCIAL.search(text[max(0, m.start() - 25): m.end() + 25]):
            continue
        includes.append(m.group(0))

    # 6. Restrictions to other places.
    for rx in _RESTRICT_PLAIN:
        for m in rx.finditer(text):
            restrictions.append((m.start(), m.group(0)))
    for rx in _RESTRICT_PLACE:
        for m in rx.finditer(text):
            if _is_ghana_or_africa(m.group("place")):
                includes.append(m.group(0))
            else:
                restrictions.append((m.start(), m.group(0)))

    restrictions = [(s, t) for s, t in restrictions if not any(a <= s < b for a, b in include_spans)]
    restriction_text = [t for _, t in sorted(restrictions)]

    if restrictions and includes:
        return make_result(
            NAME, FilterOutcome.UNKNOWN,
            "Conflicting location signals: the post both includes Ghana/Africa/worldwide and restricts to other places.",
            restriction_text + includes,
        )
    if restrictions:
        return make_result(NAME, FilterOutcome.FAIL,
                           "The post limits eligibility to other places, not Ghana.", restriction_text)
    if includes:
        return make_result(NAME, FilterOutcome.PASS,
                           "Ghana/Africa or worldwide is explicitly included.", includes)
    return make_result(NAME, FilterOutcome.UNKNOWN, "The post gives no country or region eligibility information.")
