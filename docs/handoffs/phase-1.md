# Phase 1 handoff: Hacker News adapter

## Files
__init__.py
__pycache__
base.py
hackernews.py
test_adapter_hackernews.py

## Public functions
backend/app/adapters/hackernews.py:47:class SourceError(Exception):
backend/app/adapters/hackernews.py:52:class ThreadRef:
backend/app/adapters/hackernews.py:60:def classify_title(title: str) -> str | None:
backend/app/adapters/hackernews.py:72:def search_params(thread_type: str, threads_per_type: int) -> dict[str, Any]:
backend/app/adapters/hackernews.py:81:def _parse_dt(value: Any) -> datetime | None:
backend/app/adapters/hackernews.py:93:def _from_unix(value: Any) -> datetime | None:
backend/app/adapters/hackernews.py:102:def _posted_at(comment: dict[str, Any]) -> datetime | None:
backend/app/adapters/hackernews.py:106:def _plain(text: str) -> str:
backend/app/adapters/hackernews.py:110:def _is_live_comment(comment: dict[str, Any]) -> bool:
backend/app/adapters/hackernews.py:120:def _first_line(text: str) -> str:
backend/app/adapters/hackernews.py:126:def _is_seeking_freelancer(text: str) -> bool:
backend/app/adapters/hackernews.py:130:def _retry_after_seconds(response: httpx.Response) -> float | None:
backend/app/adapters/hackernews.py:148:class HackerNewsAdapter:
backend/app/adapters/hackernews.py:180:    async def session(self) -> AsyncIterator[httpx.AsyncClient]:
backend/app/adapters/hackernews.py:197:    async def get_json(
backend/app/adapters/hackernews.py:242:    async def _discover_algolia(
backend/app/adapters/hackernews.py:262:    async def _discover_firebase(self, client: httpx.AsyncClient, per_type: int) -> list[ThreadRef]:
backend/app/adapters/hackernews.py:279:    async def _find_threads(
backend/app/adapters/hackernews.py:306:    async def _load_thread(
backend/app/adapters/hackernews.py:324:    async def _load_thread_firebase(
backend/app/adapters/hackernews.py:426:    async def fetch_new_items(
backend/app/adapters/hackernews.py:451:    async def health_check(self) -> SourceHealth:
backend/app/adapters/hackernews.py:473:def _latest(refs: list[ThreadRef], limit: int) -> list[ThreadRef]:
backend/app/adapters/base.py:16:class FetchResult(BaseModel):
backend/app/adapters/base.py:24:class SourceHealth(BaseModel):
backend/app/adapters/base.py:31:class SourceAdapter(Protocol):
backend/app/adapters/base.py:36:    async def fetch_new_items(
backend/app/adapters/base.py:40:    async def health_check(self) -> SourceHealth: ...

## Run tests
cd /Users/isaachevi/Desktop/nectar-ai/backend && source .venv/bin/activate && pytest
