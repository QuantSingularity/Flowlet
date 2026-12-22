# Technical Decisions

Each record states the decision, the alternatives and why. The newest is at
the bottom.

## TD-001 Modular monolith, not microservices (2026-12-22)

Flowlet is one Flask process with domain packages. New Release 1 code lives
in `code/backend/src/domain/<domain>/`, each package with its own models,
service and errors. A domain is extracted into a service only when scaling,
isolation or availability needs it.

## TD-002 The journal is the source of truth (2026-12-22)

`journal_entries` and `postings` are authoritative. `wallets.balance_minor`
is a cached projection, updated in the same DB transaction under a row lock.
`flask ledger verify` proves projection = Σ postings.
_Rejected:_ writing journals alongside the old balance columns (two truths
that drift); deriving balances on every read (slow, awkward for limits).

## TD-003 Integer minor units (2026-12-22)

Amounts are `BIGINT` minor units with ISO-4217 exponents. The API emits
decimal strings. Floats are never used for money.

## TD-004 `/api/v2` for the platform API (2026-12-22)

The new org-scoped, idempotent, string-money API lives under `/api/v2`.
`/api/v1` stays for compatibility and is not extended.
_Why:_ changing the money type and tenancy semantics of v1 in place would
break existing clients silently.

## TD-005 Tenancy by `organization_id` and `environment` columns (2026-12-22)

Isolation is enforced in the service layer through `scoped()` and covered
by a cross-tenant test matrix. Postgres row-level security is a planned
second layer (it doesn't run on the SQLite dev DB).

## TD-006 DB-backed job queue and transactional outbox (2026-12-22)

Workflows, webhook delivery and reconciliation run from a `jobs` table with
leases, drained by `flask worker`. Outbox rows are written in the same
transaction as the state change they announce. Celery could replace the
runner later behind `enqueue()` / `run_once()`.
_Rejected for now:_ Celery + Redis (two extra moving parts for local dev,
and none of today's load needs it).

## TD-007 Keep the frontend stack, replace the design (2026-12-22)

React 19, Vite, Tailwind v4, Radix and Redux stay. Design tokens, shell and
screens are replaced. `@xyflow/react` is added for the workflow designer
and entity graphs.
