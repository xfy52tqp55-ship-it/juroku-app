# Core System — Low-Level Design (LLD)

**Scope:** Single-tenant B2C fullstack app. Python backend, managed auth, Postgres-first.
**Companion diagrams:** `architecture.mermaid`, `database-erd.mermaid`, `auth-flow.mermaid`

---

## 1. Locked decisions

| Concern | Choice | Rationale |
|---|---|---|
| Backend | FastAPI (Python 3.12+) | Async, Pydantic-native, OpenAPI for free |
| Database | PostgreSQL 16 | Relational + JSONB + FTS; one DB covers all MVP needs |
| ORM / migrations | SQLAlchemy 2.0 + Alembic | Mature; separate Pydantic schemas (no SQLModel) |
| Auth | Supabase Auth (managed) | Backend only verifies JWTs; zero auth code to maintain. Swappable for Clerk |
| Cache / rate limit / jobs broker | Redis 7 | One instance, three uses |
| Background jobs | Celery worker + Redis broker | Mature scheduling (beat); swap to Taskiq if fully async later |
| File storage | S3-compatible (Cloudflare R2) | Pre-signed URLs; never proxy bytes through API |
| Payments | Stripe (webhook-driven) | Local `subscriptions` table synced from webhooks |
| Email | Resend behind `send_email()` interface | One-file provider swap |
| Frontend | Next.js (App Router) | Talks to API via `/api/v1`; Supabase JS client handles auth session |
| Errors/observability | Sentry + structlog (JSON logs) | Backend and frontend both report to Sentry |
| Tooling | uv, Ruff, mypy, pytest + httpx + testcontainers | Fast, current defaults |
| Deploy | Docker → Railway (API + worker), Vercel (frontend), Neon/Railway Postgres, Upstash Redis | Cheapest ops burden for one developer |

Architecture style: **modular monolith** — one deployable API, strict module boundaries, plus one worker process sharing the codebase.

## 2. System architecture

See `architecture.mermaid`. Request path summary:

- Browser → Next.js (SSR/static) → calls API with `Authorization: Bearer <supabase JWT>`.
- API verifies JWT signature locally against Supabase JWKS (cached) — no network call per request.
- API reads/writes Postgres; caches hot reads in Redis; enqueues slow work to Celery via Redis.
- Worker consumes jobs: emails, Stripe reconciliation, file post-processing, cleanup crons (Celery beat).
- Uploads: API issues pre-signed PUT URL → browser uploads directly to R2 → API records metadata.
- Stripe → webhook endpoint → verify signature → upsert local subscription state → enqueue side effects.

## 3. Repository layout (monorepo)

```
repo/
  backend/
    app/
      core/            # settings (pydantic-settings), db session, security deps, logging
      modules/
        users/         # router.py, service.py, models.py, schemas.py
        files/
        billing/
        notifications/
      workers/         # celery_app.py, tasks/ (email.py, billing.py, cleanup.py)
      main.py          # app factory, mounts /api/v1 routers, middleware
    alembic/
    tests/             # unit (services) + api (httpx) + testcontainers Postgres
    pyproject.toml     # uv-managed
    Dockerfile
  frontend/            # Next.js app
  docker-compose.yml   # local: postgres, redis, minio, mailpit
  .github/workflows/ci.yml
```

**Module rules:** routers do HTTP only; services hold business logic and are framework-agnostic; models are SQLAlchemy tables; schemas are Pydantic request/response DTOs. Modules may import `core`, never each other's internals — cross-module calls go through the other module's `service`.

## 4. Database design

See `database-erd.mermaid`. Conventions: UUID v7 PKs, `created_at`/`updated_at` (server default `now()`, trigger-updated) on every table, `deleted_at` soft delete where noted, all timestamps `timestamptz`.

### users
Mirror of the Supabase auth user — app-owned profile data. Row created lazily on first authenticated request (JIT provisioning).

| column | type | notes |
|---|---|---|
| id | uuid PK | equals Supabase `auth.uid` (sub claim) |
| email | citext unique not null | synced from JWT |
| display_name | text | |
| avatar_file_id | uuid FK → files | nullable |
| status | text check in ('active','banned') | default 'active' |
| deleted_at | timestamptz | soft delete |

### files
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| owner_id | uuid FK → users, index | |
| bucket, key | text | key = `uploads/{owner_id}/{uuid}` |
| mime_type, size_bytes | text, bigint | validated server-side after upload |
| status | text check in ('pending','ready','failed') | 'pending' until client confirms |

### subscriptions
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users, unique | one active sub per user |
| stripe_customer_id | text unique | |
| stripe_subscription_id | text unique | |
| plan | text | e.g. 'free','pro' |
| status | text | mirrors Stripe status verbatim |
| current_period_end | timestamptz | |

### notifications
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK, index (user_id, read_at) | |
| type | text | machine key, e.g. 'billing.payment_failed' |
| payload | jsonb | render data |
| read_at | timestamptz | null = unread |

### audit_log (append-only)
| column | type | notes |
|---|---|---|
| id | bigint identity PK | |
| actor_id | uuid nullable | null = system |
| action | text | 'user.banned', 'subscription.canceled' |
| target_type, target_id | text, uuid | |
| meta | jsonb | |

### webhook_events (idempotency)
| column | type | notes |
|---|---|---|
| id | text PK | provider event id (e.g. Stripe `evt_…`) |
| provider | text | |
| processed_at | timestamptz | insert-or-skip guarantees exactly-once processing |

Indexing rule: every FK gets an index; add composite indexes only from observed query plans.

## 5. API design

Base path `/api/v1`. JSON only.

**Conventions**
- Resource routes: `GET/POST /things`, `GET/PATCH/DELETE /things/{id}`. `PATCH` partial updates only.
- Every request body/response validated by Pydantic schemas; DB models never serialized directly.
- Cursor pagination: `?limit=20&cursor=<opaque>` → `{ "items": [...], "next_cursor": "..." }`.
- Error envelope (all non-2xx):
  ```json
  { "error": { "code": "resource_not_found", "message": "…", "details": {} } }
  ```
  Codes are stable machine strings; HTTP status matches (400/401/403/404/409/422/429/500).
- Rate limiting: Redis fixed-window per user (per IP when anonymous), e.g. 100 req/min; `429` + `Retry-After`.
- Idempotency: mutating endpoints that clients may retry accept `Idempotency-Key` header (Redis, 24h TTL).

**MVP endpoint surface**

```
GET    /health                      # liveness: DB + Redis ping
GET    /me                          # profile (JIT-creates users row)
PATCH  /me
DELETE /me                          # soft delete + enqueue cleanup job
POST   /files/presign               # -> {upload_url, file_id}
POST   /files/{id}/confirm          # client done uploading -> validate, status=ready
GET    /notifications?unread=true
POST   /notifications/{id}/read
POST   /billing/checkout            # -> Stripe Checkout session URL
POST   /billing/portal              # -> Stripe customer portal URL
GET    /billing/subscription
POST   /webhooks/stripe             # signature-verified, no auth header
```

## 6. Auth (see `auth-flow.mermaid`)

- Frontend uses Supabase JS: signup/login/OAuth/magic-link/reset all handled by Supabase. Session auto-refreshes; access token ~1h.
- Backend dependency `get_current_user`:
  1. Extract Bearer token → verify signature/exp/aud against cached Supabase JWKS (re-fetch on unknown `kid`).
  2. Look up `users` row by `sub`; JIT-create if missing; reject if `banned` or soft-deleted.
  3. Return typed `CurrentUser` to the route.
- Authorization is ownership-based for B2C: services assert `resource.owner_id == current_user.id` (404, not 403, to avoid existence leaks). Add an `is_admin` boolean claim later if an admin panel appears — no RBAC tables needed yet.
- Webhook endpoints bypass JWT auth and use provider signature verification instead.

## 7. Background jobs

- Celery app in `workers/celery_app.py`; tasks colocated per domain in `workers/tasks/`.
- Queues: `default` and `low` (bulk/cleanup). One worker process for MVP.
- Every task idempotent; retries with exponential backoff (max 5); dead-letter via Celery's failure handler → Sentry.
- Celery beat crons: purge soft-deleted users after 30 days, expire stale `pending` files, reconcile subscriptions against Stripe nightly.
- Rule: any request-path work >200ms that isn't the response itself gets enqueued.

## 8. File upload flow

1. `POST /files/presign` with `{filename, mime_type, size_bytes}` → server validates type/size caps, creates `files` row (`pending`), returns pre-signed PUT URL (15 min TTL).
2. Browser PUTs directly to R2.
3. `POST /files/{id}/confirm` → server HEADs the object, verifies size/type, sets `ready`.
4. Downloads via short-lived pre-signed GET URLs; never public buckets.

## 9. Payments

- `POST /billing/checkout` creates/reuses Stripe customer, returns Checkout Session URL. No card data ever touches the API.
- Webhook handler: verify signature → insert event id into `webhook_events` (skip if exists) → upsert `subscriptions` → enqueue side effects (email, notification).
- App code reads entitlements only from the local `subscriptions` table; Stripe is the upstream source synced via webhooks + nightly reconcile.

## 10. Redis usage map

| Use | Pattern | TTL |
|---|---|---|
| Cache | `cache:{module}:{key}` read-through | 60s–1h |
| Rate limit | `rl:{user_id}:{window}` INCR | window |
| Idempotency | `idem:{key}` SETNX | 24h |
| Celery broker/results | Celery-managed | — |

Cache invalidation: delete-on-write in the owning service only. If invalidation gets hairy, shorten TTLs rather than adding pub/sub.

## 11. Observability

- structlog JSON logs with `request_id` (middleware-generated, returned as `X-Request-ID`), `user_id`, `path`, `duration_ms`.
- Sentry on API, worker, and frontend; release tagged from git SHA.
- `/health` for orchestrator checks. Metrics beyond Sentry deferred until there's traffic worth graphing.

## 12. Environments & infra

| Env | Frontend | API + worker | Postgres | Redis |
|---|---|---|---|---|
| local | next dev | uvicorn --reload + celery | docker-compose | docker-compose (+ MinIO, Mailpit) |
| staging | Vercel preview | Railway service ×2 | Railway/Neon | Upstash |
| prod | Vercel | Railway ×2 | Neon (backups on) | Upstash |

- One Dockerfile for API and worker (different command). Config via env vars only (pydantic-settings); secrets in Railway/Vercel secret stores, never in git.
- Migrations run as a release step (`alembic upgrade head`) before new code serves traffic; migrations must be backward-compatible one version (expand → migrate → contract).
- Feature flags: simple `feature_flags` table + cached lookup — add when first needed, not before.

**CI (GitHub Actions), every PR:** Ruff → mypy → pytest (unit + API tests against testcontainers Postgres + Redis) → Docker build. Merge to `main` → deploy staging; tag → prod.

## 13. Testing strategy

- **Unit:** services with in-memory fakes for email/storage/Stripe interfaces (this is why external deps live behind interfaces).
- **API:** httpx `AsyncClient` against the real app + testcontainers Postgres; auth faked via a test JWT signer with a test JWKS.
- **Webhooks:** replay recorded Stripe fixtures through the real handler; assert idempotency by replaying twice.
- Target: every service function unit-tested; every endpoint has at least a happy-path + auth-failure API test.

## 14. Build order

1. Skeleton: repo, Docker Compose, CI, `core/` (settings, db, logging), `/health`.
2. Auth + users module (`/me` JIT flow) — proves the whole vertical.
3. Files module (presign → confirm).
4. Celery worker + email interface (welcome email as first job).
5. Billing (Checkout + webhooks + reconcile).
6. Notifications, audit log, rate limiting, idempotency keys.
7. Hardening: Sentry, soft-delete crons, load-test the hot paths.

Each step ships deployed to staging before the next begins.
