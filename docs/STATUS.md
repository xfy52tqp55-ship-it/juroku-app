# Juroku — Project Status & Handoff

Living source of truth for where the build stands and how to run it. Update this
as features land. Design reference: [core-system-lld.html](core-system-lld.html).

_Last updated: 2026-07-17_

---

## 1. Snapshot

Modular-monolith backend (FastAPI) + Next.js frontend + local Supabase for auth.
Following the LLD build order (§14), plus a frontend/auth track added on top.

| Area | Status |
|---|---|
| **Step 1 — Skeleton** (core, `/health`, CI, Docker, tiered tests) | ✅ done |
| **Step 2 — Auth + users** (`/me` JIT flow, JWT verify, soft delete) | ✅ done |
| **Step 3 — Files** (presign → upload → confirm, MinIO/R2, uuid7) | ✅ done |
| **Frontend auth UI** (register/login, confirm-pw, username) | ✅ done |
| **Google OAuth** ("Continue with Google") | 🟡 wired; awaiting end-to-end confirm in a real browser |
| **Step 4 — Worker + email** (Celery, welcome email) | ⬜ next |
| Step 5 — Billing · Step 6 — Platform polish · Step 7 — Hardening | ⬜ later |

**Immediate open item:** confirm Google sign-in completes in the browser (needs a
Google account added as a Test user in the Cloud project). Everything up to
Google's consent screen is verified.

---

## 2. Run it locally

**Prereqs:** Docker Desktop running, `uv`, Node, `supabase` CLI (all installed).

Ports: frontend **3000** · backend **8000** · Supabase API **54321** (Studio 54323,
mail 54324, db 54322) · app Postgres **5432** · Redis **6379** · MinIO **9000/9001**.

```bash
cd ~/juroku-app

# 1. App infra (Postgres, Redis, MinIO, Mailpit)
docker compose up -d

# 2. Supabase (auth). Sourcing .env.local supplies the Google OAuth secrets.
set -a && source supabase/.env.local && set +a && supabase start

# 3. Backend (apply migrations first if schema changed)
cd backend && set -a && source .env && set +a
uv run alembic upgrade head
uv run uvicorn app.main:app --port 8000 --reload

# 4. Frontend (new terminal)
cd ~/juroku-app/frontend && npm run dev
```

Open **http://localhost:3000**. Health check: `curl localhost:8000/health`.

**Shutdown:** see the command block in [§6 gotchas]. Short version:
`supabase stop && docker compose down` (+ kill uvicorn/next on 8000/3000).

---

## 3. Config & secrets

All secret files are **gitignored**; templates are committed.

| File | Committed? | Holds | Get values from |
|---|---|---|---|
| `backend/.env` | no (`.env.example` is) | DB/Redis URLs, `SUPABASE_JWKS_URL`, `SUPABASE_AUDIENCE` | `supabase status` |
| `frontend/.env.local` | no (`.env.example` is) | `NEXT_PUBLIC_SUPABASE_URL/ANON_KEY/API_URL` | `supabase status` → ANON_KEY |
| `supabase/.env.local` | no (gitignored) | Google OAuth client id + secret | Google Cloud console |

`supabase status` prints the local `ANON_KEY`, `JWT_SECRET`, and URLs. The JWKS
endpoint the backend verifies against is
`http://127.0.0.1:54321/auth/v1/.well-known/jwks.json`.

---

## 4. Auth architecture (important)

- **Supabase owns** signup/login/OAuth/sessions. The **backend only verifies the
  JWT** and JIT-creates a local `users` row keyed on the token `sub`.
- **Token signing:** local Supabase (v2.192) signs with **ES256 (asymmetric, via
  JWKS)** — *not* the HS256 shared secret its older docs imply. Backend verifies
  via `SUPABASE_JWKS_URL`. An HS256-secret mode also exists in `core/security.py`
  for legacy setups but is unused locally.
- **Methods live:** email+password (with confirm-password + a unique `username`),
  and Google OAuth. Username is claimed via `PATCH /me` after signup (409 if taken).
- **Google OAuth:** enabled in `supabase/config.toml` `[auth.external.google]`
  with `skip_nonce_check = true` (required locally). Redirect URI registered in
  Google **must** be `http://127.0.0.1:54321/auth/v1/callback`. In Testing mode
  only Google accounts added as **Test users** can sign in.
- **Redirect allow-list:** `site_url` + `additional_redirect_urls` in config.toml
  include `http://localhost:3000` (the app origin) — required or OAuth return fails.

---

## 5. Roadmap / backlog

**Next (Step 4):** Celery worker + Redis broker; welcome email as first job; wire
the deferred `DELETE /me` cleanup enqueue; beat crons (purge soft-deleted users,
expire pending files, nightly Stripe reconcile). Mailpit is already in compose.

**Auth follow-ons:** Apple (needs Apple Developer Program, $99/yr) · phone SMS OTP
(needs paid SMS provider for prod) · passwordless email (magic link / OTP).

**Frontend:** profile editing (username/display_name), protected routes/dashboard,
a design system (Tailwind) when we do the full frontend phase.

**Ops:** frontend Dockerfile + test-build in CI; optional full local
containerization; deploy (Railway backend/worker, Vercel frontend, Neon Postgres,
Upstash Redis, Cloudflare R2). Prod needs: cloud Supabase, a **separate** prod
Google OAuth client + consent-screen verification, Resend for email.

---

## 6. Known gotchas

- **ES256 not HS256** — see §4. Cost us a debugging cycle.
- **JIT deadlock (fixed)** — concurrent `GET`+`PATCH /me` both JIT-inserting a new
  user deadlocked Postgres. Fixed by serializing `/me` calls in the frontend and
  making `get_or_create` SELECT-first. Don't reintroduce concurrent `/me`.
- **localhost vs 127.0.0.1** — app runs on `localhost:3000`, Supabase on
  `127.0.0.1:54321`. Keep both in the redirect allow-list.
- **Supabase secrets at start** — `env()` in config.toml reads the shell env, so
  `source supabase/.env.local` before `supabase start` (or Google won't enable).
- **Machine is RAM-constrained (8 GB)** — the full Supabase stack (~7 containers) +
  app compose is heavy; Docker Desktop has dropped out under load. Consider trimming
  unused Supabase services (analytics/vector/realtime) if it gets bad.

---

## 7. Docs to keep updated

- **This file** — the running status; update per feature.
- `README.md` — quickstart pointer.
- `TESTING.md` — test tiers (UT/SIT/UAT); still accurate.
- `core-system-lld.html` — original design; note the frontend + multi-method auth
  extend beyond its backend-only build order.
- `backend/.env.example` / `frontend/.env.example` — keep in sync with real config.
