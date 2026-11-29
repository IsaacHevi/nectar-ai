# Nectar AI frontend (Phase 6a)

Next.js (App Router) + TypeScript + Tailwind. Runs on mock data by default.

## Install and run (macOS)

Requires Node 18.17 or newer. Check with `node -v`. If missing: `brew install node`.

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000.

## Production build check

```bash
npm run build
```

## Switching to the real backend

Edit `.env.local`, set `NEXT_PUBLIC_USE_MOCK=false`, make sure the backend is
running at `NEXT_PUBLIC_API_URL`, then restart `npm run dev` (env changes need a restart).

## Notes

- `src/lib/api.ts` is the only file that fetches data.
- Mock edits live in memory and reset when you reload the page.
- `/opportunities/{id}` and `/profile` arrive in Phase 6b, so those links 404 for now.
