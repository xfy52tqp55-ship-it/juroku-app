# Testing strategy

Three tiers, each a distinct gate. Nothing advances a build step until its tier
gates pass.

| Tier | What it proves | Deps | Where it runs | How |
|------|----------------|------|---------------|-----|
| **UT** — Unit | One service function's logic in isolation | External deps (DB, email, storage, Stripe) replaced by in-memory **fakes** | Every save / every PR (fast, no Docker) | `pytest -m unit` → `tests/unit/` |
| **SIT** — System Integration | Modules wired to **real** infrastructure: router → service → Postgres → Redis; Stripe webhooks replayed twice; files against MinIO/R2 | Real Postgres + Redis via **testcontainers**; auth via a **faked JWT signer + test JWKS** (no live Supabase) | Every PR in CI (runner's Docker daemon) | `pytest -m integration` → `tests/integration/` |
| **UAT** — User Acceptance | Real user flows meet acceptance criteria | Real **staging** environment | Per build step, before moving on | Manual on staging (optionally scripted browser E2E later) |

## Tiering mechanics

- Tests are auto-tagged by directory in `tests/conftest.py`
  (`pytest_collection_modifyitems`): anything under `tests/unit/` gets the
  `unit` marker, `tests/integration/` gets `integration`. No per-test
  boilerplate.
- Run everything: `uv run pytest`. Run one tier: `uv run pytest -m unit` /
  `uv run pytest -m integration`.
- **UT stays Docker-free** so it runs on every save in well under a second.
- **SIT** starts a throwaway Postgres + Redis per test session via
  testcontainers; each test gets a fresh schema (currently
  `Base.metadata.create_all`; switches to `alembic upgrade head` once
  migrations exist, so SIT exercises the real migration chain — LLD §13).

## What lives where

```
backend/tests/
  conftest.py          # container fixtures, dependency overrides, auto-tagging
  unit/                # UT — fakes only, no infra
  integration/         # SIT — testcontainers Postgres + Redis, faked JWT
```

## Auth in tests

Supabase owns signup/login/OAuth — the backend only **verifies JWTs**. So:

- **SIT** never calls Supabase. A local test signer mints JWTs and serves a
  matching test JWKS, so the verification + JIT-provisioning path is exercised
  hermetically. (Lands with Step 2.)
- **UAT** is the only place a *real* Supabase login happens — a human signs up
  in a browser on staging and confirms the flow end to end.

## The bar (per LLD §13)

- Every service function has a **unit** test.
- Every endpoint has at least a happy-path and an auth-failure **integration**
  test.
- Webhook handlers are replayed **twice** to prove idempotency.
