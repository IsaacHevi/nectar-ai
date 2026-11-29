"""Hacker News source adapter (Phase 1).

Finds the monthly "whoishiring" threads and returns their TOP-LEVEL comments
as RawItem objects, untouched. It does not clean, filter (beyond the rules
below) or score anything.

Primary access:  Algolia HN API  (one request per thread: /items/{id})
Fallback only:   Firebase HN API (one request per comment; slow, so it is
                 used only when Algolia fails after retries)

Design notes
- Requests are strictly sequential. Never concurrent.
- Retries (default 3) with exponential backoff + jitter on 429, 5xx and
  network errors; Retry-After is honoured (capped).
- Nothing here raises out of fetch_new_items / health_check. Problems become
  readable strings in FetchResult.errors.
"""
from __future__ import annotations

import asyncio
import html
import random
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, AsyncIterator, Awaitable, Callable

import httpx

from app.adapters.base import FetchResult, SourceHealth
from app.contracts import RawItem, utcnow

ALGOLIA_BASE = "https://hn.algolia.com/api/v1"
FIREBASE_BASE = "https://hacker-news.firebaseio.com/v0"
HN_ITEM_URL = "https://news.ycombinator.com/item?id={id}"
USER_AGENT = "NectarAI/0.1 (personal job tool)"

# Thread types we collect. "Who wants to be hired?" is deliberately absent:
# those are people seeking work, not demand.
THREAD_TYPES: tuple[str, ...] = ("hiring", "freelancer")
_LABELS = {"hiring": "Who is hiring?", "freelancer": "Freelancer? Seeking freelancer?"}
_QUERIES = {"hiring": "who is hiring", "freelancer": "seeking freelancer"}


class SourceError(Exception):
    """A request or response problem that the adapter turns into an error string."""


@dataclass(frozen=True)
class ThreadRef:
    id: str
    title: str
    type: str  # "hiring" | "freelancer"
    created_at: datetime | None = None


# ---------------------------------------------------------------- pure helpers
def classify_title(title: str) -> str | None:
    """Return "hiring", "freelancer", "wanted" (to be ignored) or None."""
    t = (title or "").lower()
    if "who wants to be hired" in t:
        return "wanted"
    if "who is hiring" in t:
        return "hiring"
    if re.search(r"freelancer\?\s*seeking freelancer", t):
        return "freelancer"
    return None


def search_params(thread_type: str, threads_per_type: int) -> dict[str, Any]:
    """Algolia query for one thread type. Shared with scripts/save_fixtures.py."""
    return {
        "tags": "story,author_whoishiring",
        "query": _QUERIES[thread_type],
        "hitsPerPage": min(100, max(20, threads_per_type * 6)),
    }


def _parse_dt(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _from_unix(value: Any) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _posted_at(comment: dict[str, Any]) -> datetime | None:
    return _from_unix(comment.get("created_at_i")) or _parse_dt(comment.get("created_at"))


def _plain(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]*>", "", text)).strip()


def _is_live_comment(comment: dict[str, Any]) -> bool:
    """False for deleted, dead or empty-text comments."""
    if comment.get("deleted") or comment.get("dead"):
        return False
    if comment.get("type") not in (None, "comment"):
        return False
    text = comment.get("text")
    return isinstance(text, str) and bool(_plain(text))


def _first_line(text: str) -> str:
    text = re.sub(r"^\s*(?:<\s*(?:p|br)\b[^>]*>\s*)+", "", text, flags=re.I)
    head = re.split(r"<\s*(?:p|br)\b[^>]*>|\r?\n", text, maxsplit=1, flags=re.I)[0]
    return _plain(head)


def _is_seeking_freelancer(text: str) -> bool:
    return _first_line(text).casefold().startswith("seeking freelancer")


def _retry_after_seconds(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - utcnow()).total_seconds())


# ---------------------------------------------------------------- the adapter
class HackerNewsAdapter:
    source_id = "hackernews"

    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        *,
        timeout: float = 20.0,
        user_agent: str = USER_AGENT,
        max_retries: int = 3,
        backoff_base: float = 1.0,
        max_retry_after: float = 60.0,
        sleep: Callable[[float], Awaitable[None]] | None = None,
        max_firebase_comments: int = 800,
        firebase_delay: float = 0.05,
        algolia_base: str = ALGOLIA_BASE,
        firebase_base: str = FIREBASE_BASE,
    ) -> None:
        self._client = client
        self._timeout = timeout
        self._user_agent = user_agent
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self._max_retry_after = max_retry_after
        self._sleep = sleep or asyncio.sleep
        self._max_firebase_comments = max_firebase_comments
        self._firebase_delay = firebase_delay
        self._algolia = algolia_base.rstrip("/")
        self._firebase = firebase_base.rstrip("/")

    # ------------------------------------------------------------ http layer
    @asynccontextmanager
    async def session(self) -> AsyncIterator[httpx.AsyncClient]:
        """Yield the injected client, or a short-lived one we own and close."""
        if self._client is not None:
            yield self._client
            return
        async with httpx.AsyncClient(
            timeout=self._timeout,
            headers={"User-Agent": self._user_agent},
            follow_redirects=True,
        ) as client:
            yield client

    def _delay(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(retry_after, self._max_retry_after)
        return self._backoff_base * (2**attempt) + random.uniform(0, self._backoff_base)

    async def get_json(
        self,
        client: httpx.AsyncClient,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        retries: int | None = None,
    ) -> Any:
        """GET and decode JSON. Retries 429 / 5xx / network errors. Raises SourceError."""
        max_retries = self._max_retries if retries is None else retries
        attempt = 0
        while True:
            reason: str
            retry_after: float | None = None
            try:
                response = await client.get(
                    url,
                    params=params,
                    headers={"User-Agent": self._user_agent, "Accept": "application/json"},
                    timeout=self._timeout,
                )
            except httpx.TransportError as exc:  # timeouts, connection errors
                detail = str(exc)
                reason = f"network error ({type(exc).__name__}{': ' + detail if detail else ''})"
            except httpx.HTTPError as exc:
                raise SourceError(f"request failed for {url}: {type(exc).__name__} {exc}") from exc
            else:
                code = response.status_code
                if code == 429 or code >= 500:
                    reason = f"HTTP {code}"
                    retry_after = _retry_after_seconds(response)
                elif code >= 400:
                    raise SourceError(f"HTTP {code} from {url}")
                else:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise SourceError(f"invalid JSON from {url}") from exc

            if attempt >= max_retries:
                raise SourceError(f"{reason} from {url} after {attempt + 1} attempt(s)")
            await self._sleep(self._delay(attempt, retry_after))
            attempt += 1

    # ------------------------------------------------------------ discovery
    async def _discover_algolia(
        self, client: httpx.AsyncClient, thread_type: str, limit: int
    ) -> list[ThreadRef]:
        data = await self.get_json(
            client, f"{self._algolia}/search_by_date", params=search_params(thread_type, limit)
        )
        hits = data.get("hits") if isinstance(data, dict) else None
        if not isinstance(hits, list):
            raise SourceError("unexpected Algolia search response (no 'hits' list)")
        refs: list[ThreadRef] = []
        for hit in hits:
            if not isinstance(hit, dict):
                continue
            title = hit.get("title") or ""
            thread_id = hit.get("objectID")
            if thread_id is None or classify_title(title) != thread_type:
                continue
            refs.append(ThreadRef(str(thread_id), title, thread_type, _parse_dt(hit.get("created_at"))))
        return _latest(refs, limit)

    async def _discover_firebase(self, client: httpx.AsyncClient, per_type: int) -> list[ThreadRef]:
        user = await self.get_json(client, f"{self._firebase}/user/whoishiring.json")
        submitted = user.get("submitted") if isinstance(user, dict) else None
        if not isinstance(submitted, list):
            raise SourceError("unexpected Firebase user response (no 'submitted' list)")
        refs: list[ThreadRef] = []
        for item_id in submitted[: per_type * 4 + 8]:  # newest first; bounded scan
            item = await self.get_json(client, f"{self._firebase}/item/{item_id}.json")
            await self._sleep(self._firebase_delay)
            if not isinstance(item, dict):
                continue
            title = item.get("title") or ""
            thread_type = classify_title(title)
            if thread_type in THREAD_TYPES:
                refs.append(ThreadRef(str(item_id), title, thread_type, _from_unix(item.get("time"))))
        return refs

    async def _find_threads(
        self, client: httpx.AsyncClient, per_type: int, errors: list[str]
    ) -> list[ThreadRef]:
        refs: list[ThreadRef] = []
        firebase_refs: list[ThreadRef] | None = None
        firebase_error: str | None = None
        for thread_type in THREAD_TYPES:
            label = _LABELS[thread_type]
            try:
                found = await self._discover_algolia(client, thread_type, per_type)
            except SourceError as exc:
                errors.append(f"Algolia thread search for '{label}' failed ({exc}); trying Firebase fallback.")
                if firebase_refs is None and firebase_error is None:
                    try:
                        firebase_refs = await self._discover_firebase(client, per_type)
                    except SourceError as fb_exc:
                        firebase_error = f"Firebase fallback thread discovery failed ({fb_exc})."
                if firebase_refs is None:
                    errors.append(f"{firebase_error} '{label}' skipped.")
                    continue
                found = _latest([r for r in firebase_refs if r.type == thread_type], per_type)
            if not found:
                errors.append(f"No '{label}' thread found.")
            refs.extend(found)
        return refs

    # ------------------------------------------------------------ thread loading
    async def _load_thread(
        self,
        client: httpx.AsyncClient,
        ref: ThreadRef,
        known: set[str],
        errors: list[str],
    ) -> tuple[str, list[Any]]:
        """Return (thread title, top-level comment dicts). Raises SourceError."""
        try:
            data = await self.get_json(client, f"{self._algolia}/items/{ref.id}")
            children = data.get("children") if isinstance(data, dict) else None
            if not isinstance(children, list):
                raise SourceError("unexpected Algolia thread response (no 'children' list)")
            return (data.get("title") or ref.title), children
        except SourceError as exc:
            errors.append(f"Algolia fetch of thread {ref.id} failed ({exc}); trying Firebase fallback.")
        return await self._load_thread_firebase(client, ref, known, errors)

    async def _load_thread_firebase(
        self,
        client: httpx.AsyncClient,
        ref: ThreadRef,
        known: set[str],
        errors: list[str],
    ) -> tuple[str, list[Any]]:
        story = await self.get_json(client, f"{self._firebase}/item/{ref.id}.json")
        if not isinstance(story, dict):
            raise SourceError(f"Firebase has no item {ref.id}")
        kids = story.get("kids") or []
        if len(kids) > self._max_firebase_comments:
            errors.append(
                f"Thread {ref.id}: Firebase fallback reads only the first "
                f"{self._max_firebase_comments} of {len(kids)} top-level comments."
            )
            kids = kids[: self._max_firebase_comments]

        comments: list[dict[str, Any]] = []
        failures = 0
        consecutive = 0
        for kid in kids:
            if str(kid) in known:  # would be dropped anyway; save the request
                continue
            try:
                item = await self.get_json(client, f"{self._firebase}/item/{kid}.json")
            except SourceError:
                failures += 1
                consecutive += 1
                if consecutive >= 3:
                    errors.append(f"Thread {ref.id}: Firebase failed 3 times in a row; stopping early.")
                    break
                continue
            consecutive = 0
            await self._sleep(self._firebase_delay)
            if not isinstance(item, dict):
                continue
            comments.append(
                {
                    "id": item.get("id", kid),
                    "author": item.get("by"),
                    "text": item.get("text"),
                    "created_at_i": item.get("time"),
                    "type": item.get("type"),
                    "deleted": item.get("deleted"),
                    "dead": item.get("dead"),
                }
            )
        if failures:
            errors.append(f"Thread {ref.id}: {failures} comment(s) could not be fetched from Firebase.")
        if failures and not comments:
            raise SourceError(f"Firebase fallback fetched no comments for thread {ref.id}")
        return (story.get("title") or ref.title), comments

    # ------------------------------------------------------------ item building
    def _build_items(
        self,
        ref: ThreadRef,
        title: str,
        comments: list[Any],
        known: set[str],
        seen: set[str],
        errors: list[str],
    ) -> list[RawItem]:
        items: list[RawItem] = []
        malformed = 0
        first_problem = ""
        for comment in comments:
            try:
                if not isinstance(comment, dict) or comment.get("id") is None:
                    raise ValueError("comment without an id")
                comment_id = str(comment["id"])
                if not _is_live_comment(comment):
                    continue
                if comment_id in known or comment_id in seen:
                    continue
                text = comment["text"]
                if ref.type == "freelancer" and not _is_seeking_freelancer(text):
                    continue
                items.append(
                    RawItem(
                        source_id=self.source_id,
                        source_item_id=comment_id,
                        source_url=HN_ITEM_URL.format(id=comment_id),
                        thread=title,
                        author=comment.get("author") or None,
                        text=text,
                        posted_at=_posted_at(comment),
                        extra={"thread_id": ref.id, "thread_type": ref.type},
                    )
                )
                seen.add(comment_id)
            except Exception as exc:  # one bad comment must not sink the thread
                malformed += 1
                first_problem = first_problem or f"{type(exc).__name__}: {exc}"
        if malformed:
            errors.append(
                f"Thread {ref.id}: skipped {malformed} malformed comment(s) (first: {first_problem})."
            )
        return items

    # ------------------------------------------------------------ public API
    async def fetch_new_items(
        self, known_ids: set[str] | None = None, threads_per_type: int = 2
    ) -> FetchResult:
        items: list[RawItem] = []
        errors: list[str] = []
        checked: list[str] = []
        if threads_per_type < 1:
            return FetchResult(items=[], errors=["threads_per_type must be at least 1"], threads_checked=[])
        known = {str(i) for i in known_ids} if known_ids else set()
        seen: set[str] = set()
        try:
            async with self.session() as client:
                refs = await self._find_threads(client, threads_per_type, errors)
                for ref in refs:
                    try:
                        title, comments = await self._load_thread(client, ref, known, errors)
                    except SourceError as exc:
                        errors.append(f"Could not fetch thread {ref.id} ('{ref.title}'): {exc}")
                        continue
                    checked.append(f"{title} (id {ref.id})")
                    items.extend(self._build_items(ref, title, comments, known, seen, errors))
        except Exception as exc:  # last resort: keep whatever we collected
            errors.append(f"Unexpected error: {type(exc).__name__}: {exc}")
        return FetchResult(items=items, errors=errors, threads_checked=checked)

    async def health_check(self) -> SourceHealth:
        try:
            async with self.session() as client:
                data = await self.get_json(
                    client,
                    f"{self._algolia}/search_by_date",
                    params={"tags": "story,author_whoishiring", "hitsPerPage": 1},
                    retries=0,
                )
            if isinstance(data, dict) and isinstance(data.get("hits"), list):
                return SourceHealth(ok=True, message="Algolia HN API reachable", checked_at=utcnow())
            return SourceHealth(
                ok=False,
                message="Algolia HN API answered with an unexpected response shape",
                checked_at=utcnow(),
            )
        except Exception as exc:
            return SourceHealth(
                ok=False, message=f"Algolia HN API check failed: {exc}", checked_at=utcnow()
            )


def _latest(refs: list[ThreadRef], limit: int) -> list[ThreadRef]:
    """Newest first, de-duplicated by id, at most `limit`."""
    floor = datetime.min.replace(tzinfo=timezone.utc)
    unique = {r.id: r for r in refs}.values()
    return sorted(unique, key=lambda r: r.created_at or floor, reverse=True)[:limit]
