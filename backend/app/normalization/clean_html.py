"""Convert Hacker News comment HTML into plain text."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

_SPACES = re.compile(r"[ \t\f\v]+")
_BLANK_RUNS = re.compile(r"\n{3,}")


def clean_html(html: str) -> str:
    if not html:
        return ""

    soup = BeautifulSoup(html, "html.parser")  # decodes entities, incl. in attributes

    # HN truncates visible link text with "...", so always use the href.
    for a in soup.find_all("a"):
        href = (a.get("href") or "").strip()
        a.replace_with(f" {href} " if href else a.get_text())

    for br in soup.find_all("br"):
        br.replace_with("\n")

    # HN writes <p> as a paragraph separator (often never closed).
    for p in soup.find_all("p"):
        p.insert_before("\n\n")
        p.insert_after("\n\n")

    text = soup.get_text()
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _BLANK_RUNS.sub("\n\n", text)
    return text.strip()
