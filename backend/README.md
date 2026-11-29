# Nectar AI

A private, local-first tool that hunts for **paid, remote developer gigs** on Hacker News, filters out the ones you can't take, and ranks the rest so you only read what's worth your time.

Built for a developer based in Ghana, where "remote" often secretly means "US only". Nectar checks eligibility, payment, and fit before anything reaches you, and shows its evidence.

> **Status:** MVP. One source (Hacker News), runs locally, single user.
> **Nectar never applies for you.** It finds, filters, explains, and ranks. You decide and apply yourself.

## What it does

1. **Fetches** the latest Hacker News "Ask HN: Who is hiring?" and "Freelancer? Seeking freelancer?" threads (top-level posts only; "seeking work" posts are ignored).
2. **Cleans and de-duplicates** posts: HTML to plain text, canonical URLs, content hashing, reposts across months collapse into one.
3. **Applies hard filters** with plain code, no AI: paid, remote, Ghana eligibility, relevance to your skills, pay-to-apply red flags, still-open, freshness. Every result carries a reason and the text snippet that triggered it. Unknown stays unknown, never guessed.
4. **Evaluates with Gemini** (optional): structured extraction and a fit assessment. Every evidence quote is checked against the original post, and "eligible" claims without supporting text are downgraded to unknown.
5. **Ranks** on a transparent 100-point score and sorts into **Strong / Possible / Low / Excluded**. A hard-filter failure can never outrank a viable post.
6. **Shows everything** in a local dashboard with scores, filter reasons, evidence, and a link to the original post.

If Gemini is unavailable (no key, quota used up), scans still work and results are ranked without AI.

## Score (100 points)

| Component | Max |
|---|---|
| Skill match | 30 |
| Work type | 15 |
| Eligibility clarity | 15 |
| Payment clarity | 15 |
| Freshness | 10 |
| Seniority fit | 10 |
| Application route | 5 |

Strong needs a passing hard-filter result and a score at or above your strong threshold (default 80). Both thresholds are editable in the dashboard's Profile page.

## Principles

- **Human in the loop.** No auto-applying, no auto-messaging.
- **Public data only.** Hacker News is read through its public API. See `docs/SOURCES.md`.
- **Never guess.** Missing facts are shown as "Unknown".
- **Listings are untrusted.** Post text is treated as data, never as instructions. It is rendered as plain text only, never as HTML.
- **No secrets in the repo.** API keys live in `.env`, which is git-ignored.

## Tech stack

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy, SQLite, Pydantic, httpx, pytest
- **AI:** Google Gemini via the `google-genai` SDK
- **Frontend:** Next.js (App Router), TypeScript, Tailwind CSS

## How it is organised

The project is built as independent modules that only share one contract file (`backend/app/contracts.py`), so each can be built and tested on its own.

```
backend/
  app/
    contracts.py       shared data models (the single source of truth)
    adapters/          Hacker News source adapter
    normalization/     HTML cleaning, URL canonicalisation, hashing, dedupe
    filtering/         deterministic hard filters
    evaluation/        Gemini evaluator, quota, cache, prompt-injection defences
    ranking/           scoring and buckets
    pipeline/          the scan: fetch, normalise, filter, evaluate, rank, save
    api/               FastAPI routes
    db/                SQLAlchemy models and session
  scripts/             command-line scan runner and helpers
  tests/               offline tests (no network, no API key needed)
frontend/              Next.js dashboard
docs/                  SOURCES.md and per-phase handoff notes
```

## Setup

Requires **Python 3.11+**, **Node 18+**, and **Git**. Commands below are for macOS/Linux.

```bash
git clone https://github.com/YOUR_USERNAME/nectar-ai.git
cd nectar-ai

# Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then edit .env, see Configuration

# Frontend (in a second Terminal window)
cd frontend
npm install
cp .env.example .env.local  # set NEXT_PUBLIC_USE_MOCK=false to use real data
```

## Configuration

`backend/.env` (never commit this file):

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Your Google AI Studio key. Optional: without it, scans run without AI. |
| `GEMINI_MODEL` | A Gemini model your key can use. Not hard-coded; list yours from the API or AI Studio. |
| `GEMINI_RPM`, `GEMINI_RPD` | Optional requests-per-minute and per-day limits (conservative defaults). |
| `MAX_GEMINI_EVALUATIONS_PER_SCAN` | Optional cap on AI calls per scan. |

`frontend/.env.local`:

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_USE_MOCK` | `true` for built-in demo data, `false` for the real backend |
| `NEXT_PUBLIC_API_URL` | Backend address, default `http://localhost:8000` |

## Run

Terminal 1, backend (bound to localhost only):

```bash
cd backend && source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2, dashboard:

```bash
cd frontend
npm run dev
```

Open <http://localhost:3000> and click **Scan now**.

Or run a single scan from the command line and print the top results:

```bash
cd backend && source .venv/bin/activate
python scripts/run_scan.py
```

## Test

All backend tests run offline, with mocked network and a mock Gemini provider:

```bash
cd backend && source .venv/bin/activate
pytest
```

```bash
cd frontend && npm run build
```

## Known limits

- Hacker News only. Many posts are full-time or US-only, so expect heavy filtering.
- Hacker News hiring threads are monthly, so freshness is advisory rather than a hard filter.
- Free Gemini quotas are small and change; a large first scan may only evaluate part of the backlog, and the next scan continues.
- Local, single-user, no authentication. Do not expose the API beyond localhost.

## Roadmap

- Scheduled daily scans
- More sources, added only where access is clearly allowed (for example Freelancer.com), plus a paste-in importer for sites that block automation
- Drafting application emails and bids for posts you select, always reviewed and sent by you
