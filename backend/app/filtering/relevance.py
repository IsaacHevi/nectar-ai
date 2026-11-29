"""Filter 4: does the post look like software work that matches the profile?"""
from __future__ import annotations

import re
from datetime import datetime

from app.contracts import FilterOutcome, FilterResult, Opportunity, UserProfile

from ._common import make_result

NAME = "relevance"

# normalised skill name (lowercase, letters/digits only) -> extra spellings
_ALIASES: dict[str, list[str]] = {
    "javascript": ["js"],
    "react": ["reactjs"],
    "nextjs": ["next.js", "next js"],
    "nodejs": ["node", "node.js"],
    "fastapi": ["fast api"],
    "postgresql": ["postgres", "psql"],
    "mongodb": ["mongo"],
    "restapis": ["rest api", "restful"],
    "llmintegrations": ["llm", "llms", "large language model", "large language models"],
    "aiagents": ["ai agent", "agentic"],
    "workflowautomation": ["automation"],
}

_SEP = r"[\s.\-_/]*"

# Software keywords from the spec. "AI" is case-sensitive so it does not match the word "ai" in prose.
_KEYWORDS: list[tuple[str, re.Pattern[str]]] = [
    ("full-stack", re.compile(r"(?<![\w])full[\s-]?stack(?![\w])", re.I)),
    ("backend", re.compile(r"(?<![\w])back[\s-]?end(?![\w])", re.I)),
    ("frontend", re.compile(r"(?<![\w])front[\s-]?end(?![\w])", re.I)),
    ("web developer", re.compile(r"(?<![\w])web\s+(?:developer|development)s?(?![\w])", re.I)),
    ("software engineer", re.compile(r"(?<![\w])software\s+(?:engineer|developer|development)\w*(?![\w])", re.I)),
    ("LLM", re.compile(r"(?<![\w])LLMs?(?![\w])", re.I)),
    ("AI", re.compile(r"(?<![\w])AI(?![\w])")),
    ("automation", re.compile(r"(?<![\w])automation(?![\w])", re.I)),
]


def _term_regex(term: str) -> re.Pattern[str]:
    tokens = [t for t in re.split(r"[\s.\-_/]+", term.strip()) if t]
    body = _SEP.join(re.escape(t) for t in tokens)
    return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", re.I)


def _skill_terms(skill: str) -> list[str]:
    key = re.sub(r"[^a-z0-9]", "", skill.lower())
    return [skill, *_ALIASES.get(key, [])]


def check(opp: Opportunity, profile: UserProfile, now: datetime) -> FilterResult:
    text = opp.description_text or ""
    found: list[str] = []
    snippets: list[str] = []

    for skill in profile.skills:
        for term in _skill_terms(skill):
            m = _term_regex(term).search(text)
            if m:
                found.append(skill)
                snippets.append(m.group(0))
                break

    for label, rx in _KEYWORDS:
        m = rx.search(text)
        if m:
            found.append(label)
            snippets.append(m.group(0))

    if found:
        uniq = list(dict.fromkeys(found))
        return make_result(NAME, FilterOutcome.PASS,
                           "Matches profile skills or software keywords: " + ", ".join(uniq) + ".", snippets)
    return make_result(NAME, FilterOutcome.FAIL, "No profile skills or software keywords found in the post.")
