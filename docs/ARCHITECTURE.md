# Architecture

This describes the code as it is on the `shassani` branch (Flowlet 2.0,
Release 1). Anything not built yet is listed under _Not built_. Grades per
area are in `IMPLEMENTATION_STATUS.md`.

## Shape

```
web-frontend/  React 19 + Vite operator console (/app)  ──┐
                                                          │ /api/v2 (JSON, org-scoped)
code/backend/  Flask 3 app ───────────────────────────────┘
  src/domain/      platform domains (new): tenancy, ledger, payments,
                   providers, fraud, compliance, reconciliation,
                   workflows, jobs, developers, audit, api (/api/v2)
  src/routes/      legacy /api/v1 (auth is still used; the rest is deprecated)
  migrations/      Alembic: 001-002 legacy tables, 003 platform tables
code/ml_services/  fraud model service (ensemble + rules), model registry
scripts/e2e_smoke.py  HTTP smoke test against a running backend
```

One Flask process serves both API versions. A second process,
`flask worker`, runs background jobs. The database is SQLite in
development and is expected to be Postgres in production; the domain code
uses SQLAlchemy 2 and no database-specific features.

## Request path (/api/v2)

1. **Authentication**: a user JWT (`Authorization: Bearer`) or an API key
   (`fl_test_…`/`fl_live_…`, stored as SHA-256 hashes).
2. **Context**: `X-Flowlet-Org` and `X-Flowlet-Environment` resolve to a
   frozen `RequestContext(org_id, environment, actor, role, request_id)`.
   API keys are bound to one org and one environment.
3. **Permission**: `require("payments:create")` checks the role's
   permission set (owner, admin, finance, risk_analyst, developer,
   viewer). Each route's permission is published in the OpenAPI document as
   `x-flowlet-permission`.
4. **Rate limits**: per credential and org (not per IP). There is a
   general v2 bucket, plus a stricter bucket for money-moving routes.
   Storage is in memory by default; set `RATELIMIT_STORAGE_URI=redis://…`
   to share limits across processes.
5. **Idempotency**: every money-moving POST requires `Idempotency-Key`.
   Replaying a key returns the stored response. Reusing a key with a
   different body is refused.
6. **Services**: every query goes through `scoped(query, model, ctx)`, so
   rows belonging to another org or environment are never visible.
   Cross-tenant access returns 404, and a test matrix covers every v2 route.
7. **Audit**: sensitive actions write an append-only `AuditEvent` (actor,
   org, action, target, request id).

Errors use a single envelope:
`{"error": {"code", "message", "details?", "request_id"}}`.

## Money

- **Ledger.** Amounts are integer minor units, never floats. A
  `JournalEntry` has balanced `Posting`s, and posted rows are immutable (an
  ORM flush guard rejects updates and deletes). Corrections are reversal
  entries. Each wallet's balance is a projection of its postings, and
  `flask ledger verify` (also shown in `/system/status`) recomputes them
  and reports any drift.
- **Payments.** A state machine:
  `created → processing → succeeded/failed`, plus `requires_review`,
  `refunded`, `partially_refunded` and `reversed`. Each type (deposit,
  withdrawal, transfer, refund) posts a fixed journal template.
  Withdrawals and transfers that are under review hold their funds in a
  held-funds account until someone approves or blocks them.
- **Providers.** A `PaymentProvider` interface. `sandbox` is deterministic
  and always labelled simulated. The `stripe` adapter exists but has not
  been exercised against live Stripe. Inbound webhooks are
  signature-verified, de-duplicated, and tolerate events arriving out of
  order.
- **Reconciliation.** Each run compares provider records with payments and
  flags mismatches, entries missing on one side, and stale payments.

## Fraud

`DefaultScreener` runs before any money moves.

- **Rules.** Amount z-score against the wallet's history, velocity, new
  device or IP, a device shared between customers, fan-in, and first
  withdrawal. Each hit carries a code, points and a plain-language detail.
- **Model.** Used only when an approved model is active. Amounts are sent
  in major units. A model trained only on synthetic data is capped below
  the block threshold, so on its own it can send a payment to review but
  never block it.
- **Bands.** A score of 75 or more blocks; 40 or more sends to review.
  Every decision is stored with its features, rule hits, model version and
  latency.
- **Analyst actions.** Approve, block, escalate and label are audited.
- **Case graph.** Built with NetworkX from payments, wallets, devices and
  IPs.
- **Model releases.** A release moves from candidate to approved to
  active. It needs a report, and the approver must not be the person who
  trained it.

## Compliance

Sanctions/PEP screening sits behind a `ScreeningProvider` interface. The
only provider that ships is `SimulatedScreeningProvider`, which checks a
fictional watchlist; every result it returns carries `simulated: true`, and
the console shows a SIMULATED banner. Production startup refuses to run
with a simulated provider or with `SANCTIONS_MOCK_MODE` on. Possible
matches open compliance cases, whose status changes are audited.

## Workflows and jobs

- **Jobs.** A database queue (`jobs` table) with lease-based claiming,
  exponential backoff `min(2^n·base, 300)s`, and dead letters after
  `max_attempts`. Run them with `flask worker` (or `--once`).
- **Workflows.** A workflow is a definition with a mutable draft graph;
  publishing it creates an immutable `WorkflowVersion`. Node types are
  trigger, condition, set, delay, approval, http_request, payment, notify
  and end.
- **Expressions.** A safe AST evaluator: no calls apart from `decimal()`,
  no access to private attributes, and no repetition operators.
- **Payment nodes.** These call `PaymentService` with a required per-run
  `max_amount`, so screening, limits, the ledger and idempotency apply
  exactly as they do to API payments.
- **HTTP nodes.** HTTPS only, and the host must be on
  `WORKFLOW_HTTP_ALLOWLIST`.
- **Approvals.** Four-eyes: the person who started a run can't approve it.
- **Simulate mode.** Evaluates every step without moving money or sending
  anything.

## Developer platform

- **Outbound webhooks.** Each domain event is written to an outbox row in
  the same transaction as the change that caused it. A job delivers it,
  signed with `Flowlet-Signature: t=…,v1=HMAC-SHA256`, retrying with
  backoff. Deliveries can be replayed. Private and internal target
  addresses are refused.
- **Event log and usage.** There's an event log and daily usage counters.
- **OpenAPI.** `/api/v2/openapi.json` is generated from the live URL map.
- **Status endpoints.** `/system/health` is public. `/system/status`
  reports jobs, deliveries, ledger health, the fraud model, providers and
  API latency.

## Console (web-frontend)

`/app/*` is lazy-loaded per screen, and every view reads `/api/v2`:

- overview
- payments and payment trace
- accounts
- ledger
- reconciliation
- fraud queue and investigation graph (React Flow)
- compliance
- workflow designer (React Flow) and run traces
- developers (keys, webhooks, deliveries, events, API reference)
- organization (members, audit)
- system

Other features:

- dark and light themes
- a sandbox ribbon in the sandbox environment
- a ⌘K command bar (`/search`)
- a lookup-only assistant (`/assistant/ask`) that answers from records and
  cites its sources; it does not generate text
- navigation that adapts to the user's role

The old consumer screens and the offline demo login have been removed, and
their routes now redirect into the console.

## Operations

| Concern         | Mechanism                                                                                                                                                                                                                                        |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Schema          | Alembic (`flask db upgrade`); production sets `AUTO_CREATE_TABLES = False`                                                                                                                                                                       |
| Seed data       | `flask seed-sandbox --email you@example.test` (through the normal services, sandbox only)                                                                                                                                                        |
| Demo workspace  | `flask seed-demo`: two published logins and ~90 days of fictional sandbox activity, created through the normal services and back-dated (`src/domain/demo.py`). Gated by `DEMO_ACCOUNTS_ENABLED`; production refuses `FLOWLET_DEMO_ACCOUNTS=true` |
| Background work | `flask worker`                                                                                                                                                                                                                                   |
| CORS            | `CORS_ORIGINS` allowlist; production requires explicit `https://` origins                                                                                                                                                                        |
| Logs            | `MaskingFilter` redacts emails, card numbers, IBANs, bearer tokens, API keys and secrets                                                                                                                                                         |
| Smoke test      | `python3 scripts/e2e_smoke.py http://localhost:8000`                                                                                                                                                                                             |

## Not built

- Postgres row-level security (planned for Release 2).
- A real KYC or sanctions provider, and card issuing.
- Live Stripe verification; published SDKs.
- Kubernetes/Helm deployment for the new processes (the existing infra
  folder hasn't been updated).
- Training the ML fraud model on real data.
