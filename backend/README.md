# Nectar AI (backend, Phase 0)

Private tool that finds paid remote developer gigs on Hacker News.
Phase 0 is the foundation only: shared contracts, SQLite storage, and `GET /api/health`.

## Install (macOS, Python 3.11+)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Run

```bash
uvicorn app.main:app --reload
```

In another terminal:

```bash
curl http://127.0.0.1:8000/api/health
```

Expected: `{"status":"ok","contract_version":1}`

The first start also creates `nectar.db` in `backend/`.

## Test

```bash
python -m pytest -v
```

Expected: all tests pass.
Run from `backend/` with `python -m pytest` so that `app` is importable.
Tests use a temporary database and never touch `nectar.db`.
