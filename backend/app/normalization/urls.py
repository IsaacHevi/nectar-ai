"""URL canonicalization."""
from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_DROP_PARAMS = {"ref", "fbclid", "gclid"}


def _drop(key: str) -> bool:
    k = key.lower()
    return k.startswith("utm_") or k in _DROP_PARAMS


def canonicalize_url(url: str) -> str:
    """Lowercase scheme/host, drop fragment and tracking params, sort params,
    strip trailing slash (a bare host becomes the root path "/").
    The "id" param is kept, so news.ycombinator.com/item?id=N stays distinct."""
    url = (url or "").strip()
    parts = urlsplit(url)

    netloc = parts.netloc
    if parts.hostname:
        host = parts.hostname.lower()
        if ":" in host:  # IPv6 literal
            host = f"[{host}]"
        userinfo = ""
        if "@" in netloc:
            userinfo = netloc.rsplit("@", 1)[0] + "@"
        port = f":{parts.port}" if parts.port else ""
        netloc = f"{userinfo}{host}{port}"

    path = parts.path
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    elif not path and netloc:
        path = "/"

    pairs = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _drop(k)]
    query = urlencode(sorted(pairs))

    return urlunsplit((parts.scheme.lower(), netloc, path, query, ""))
