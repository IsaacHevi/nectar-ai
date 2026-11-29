# Sources

## Hacker News (`hackernews`)

Adapter: `backend/app/adapters/hackernews.py`

### What we read

The account `whoishiring` posts monthly "Ask HN" threads. Nectar AI reads two types:

| Thread type | Title pattern | Kept |
|---|---|---|
| hiring | `Ask HN: Who is hiring? (Month YYYY)` | every top-level comment |
| freelancer | `Ask HN: Freelancer? Seeking freelancer? (Month YYYY)` | top-level comments whose first line starts with `SEEKING FREELANCER` |

`Ask HN: Who wants to be hired? (Month YYYY)` is ignored: those are people seeking work, not demand.
Deleted, dead and empty comments are skipped. Replies to comments are never read.

### API URLs

Primary (Algolia HN Search API):

- Find threads: `GET https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&query=<who is hiring | seeking freelancer>&hitsPerPage=<n>`
- Whole thread in one request: `GET https://hn.algolia.com/api/v1/items/{id}` (returns the full comment tree; the adapter uses only `children`, the direct replies)

Fallback only (official Hacker News Firebase API), used when Algolia still fails after retries:

- `GET https://hacker-news.firebaseio.com/v0/user/whoishiring.json` (thread discovery via `submitted`)
- `GET https://hacker-news.firebaseio.com/v0/item/{id}.json` (thread, then one request per top-level comment in `kids`)

The Firebase path is slow (one request per comment), so it reads at most 800 top-level comments per thread, pauses briefly between requests, and stops early after 3 consecutive failures.

### Field names used (Algolia comment)

`id`, `author`, `text` (raw HTML), `created_at_i` (unix seconds, preferred), `created_at` (ISO, fallback), `children`.
Thread title comes from the `title` field of `/items/{id}`.
Firebase equivalents: `id`, `by`, `text`, `time`, `kids`, `deleted`, `dead`.

### Why this access is allowed

- Both endpoints are public, documented APIs that need no account, key or login. The adapter does not scrape HTML pages, log in or bypass anything.
- Use is personal and private (a single-user tool). Post text stays the property of its authors; Nectar AI links back to each original post (`https://news.ycombinator.com/item?id=<id>`) and does not republish the content.
- Keep a descriptive `User-Agent` (`NectarAI/0.1 (personal job tool)`) so the operators can identify the traffic.

### Rate-limit behaviour

- Algolia HN API: the published docs state a limit per IP address (as I recall it, 10,000 requests per hour). **Re-check the number on https://hn.algolia.com/api before relying on it.** One scan costs about 2 searches + `2 x threads_per_type` thread fetches (6 requests by default), far below any such limit.
- Firebase API: the public API README says there is currently no rate limit. **Re-check on https://github.com/HackerNews/API.** The fallback still paces itself.
- Observed behaviour: none yet. No 429 has been seen. Record any here after the first real runs.
- Adapter behaviour: sequential requests only; 20 s timeout; up to 3 retries with exponential backoff (about 1 s, 2 s, 4 s, plus up to 1 s jitter) on HTTP 429, HTTP 5xx and network errors; `Retry-After` is honoured (capped at 60 s); other 4xx errors are not retried. Failures become strings in `FetchResult.errors`; a scan never raises.

### Verified

| What | Status | Date |
|---|---|---|
| Algolia `search_by_date` with `tags=story,author_whoishiring` returns `objectID`, `created_at`, `title` | Verified by `curl` on the developer's machine | 2026-11-29 |
| Algolia `/items/{id}` returns `title` and a nested `children` tree with `author`, `created_at`, `created_at_i`, `id`, `text`, `parent_id`, `story_id` | Verified by `curl` on the developer's machine | 2026-11-29 |
| Freelancer threads appear in `search_by_date` results | **Not seen** in the 10 most recent `whoishiring` stories on 2026-11-29 (Jul to Nov 2026 showed only "Who is hiring?" and "Who wants to be hired?"). Run `scripts/save_fixtures.py` to confirm what the targeted query returns. | 2026-11-29 |
| Firebase endpoints and field names | Written from the public API documentation; not yet run against the live API | not yet |
| Rate-limit statements above | From the public docs as remembered; not yet re-read | not yet |

Update this table after running `scripts/save_fixtures.py` and the live test.
