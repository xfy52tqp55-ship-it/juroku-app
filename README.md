# Juroku

Backend (FastAPI modular monolith) + frontend (Next.js) for Juroku, with local
Supabase for auth. Single-tenant B2C product built on a reusable core platform.

- **Where things stand & how to run locally:** [docs/STATUS.md](docs/STATUS.md)
- **Architecture / design:** [docs/core-system-lld.html](docs/core-system-lld.html)
- **Testing strategy (UT / SIT / UAT):** [TESTING.md](TESTING.md)

## Quickstart

```bash
docker compose up -d                                               # infra: pg/redis/minio/mailpit
set -a && source supabase/.env.local && set +a && supabase start   # auth
cd backend && set -a && source .env && set +a \
  && uv run alembic upgrade head \
  && uv run uvicorn app.main:app --port 8000 --reload              # API on :8000
cd frontend && npm run dev                                         # UI on :3000
```

Then open http://localhost:3000. See [docs/STATUS.md](docs/STATUS.md) for config,
secrets, auth notes, gotchas, and the roadmap.

## Layout

```
backend/    FastAPI app (app/core, app/modules/{users,files,health}), Alembic, tests
frontend/   Next.js app (App Router) — Supabase auth + calls to /api/v1
supabase/   local Supabase CLI config
docs/       STATUS.md (handoff), the LLD, diagrams
```
