# Implementation Status

Grades: **Verified** (implemented and covered by tests) · **Needs work**
(implemented, but with known defects) · **Partial** · **Simulated** (mock
or sandbox only) · **Missing** · **Blocked** (needs an external contract
or credentials).

A grade is earned by code plus tests, never by a file existing. This file
is updated at the end of every spec in the Release 1 plan
(`docs/superpowers/plans/2026-12-22-flowlet-2.0-release-1.md`).

## Baseline (audit of `main` @ 01be770, 2026-12-22)

Test baseline: backend `pytest tests` 210 passed; frontend `vitest run`
130 passed.

| Area                                            | Grade      | Notes                                                                                                          |
| ----------------------------------------------- | ---------- | -------------------------------------------------------------------------------------------------------------- |
| Auth (JWT, register/login, 2FA hooks)           | Needs work | Works. No organizations or roles beyond user/admin                                                             |
| Wallets / accounts (v1)                         | Needs work | Three parallel balance fields; balances changed directly                                                       |
| Payments (v1)                                   | Needs work | No idempotency, no lifecycle states, no ledger postings                                                        |
| Payment webhook                                 | Missing    | Placeholder that logs the payload                                                                              |
| Double-entry ledger                             | Partial    | Table exists; nothing in the payment path writes to it                                                         |
| Reconciliation                                  | Missing    |                                                                                                                |
| Cards                                           | Partial    | Model and service exist; no issuer integration                                                                 |
| Multi-tenancy                                   | Missing    | No organization concept                                                                                        |
| API keys                                        | Partial    | Model exists; not org-scoped, no rotation                                                                      |
| Audit log                                       | Partial    | Security events logged; financial actions not consistently                                                     |
| Fraud ML (ml_services)                          | Partial    | Ensemble and rules wired into v1 payments; no model trained by default (rules-only)                            |
| Fraud decision records / explanations           | Partial    | Alerts stored; per-payment decision record not persisted                                                       |
| Model governance                                | Partial    | Signed, versioned registry; `promote()` has no approval gate                                                   |
| Sanctions screening                             | Simulated  | Mock list, `SANCTIONS_MOCK_MODE` defaults to true, results not labelled                                        |
| KYC                                             | Simulated  | Duplicate `kyc` and `kyc_aml` route sets                                                                       |
| Workflow engine / rule engine                   | Partial    | In-memory only; not exposed by any API route                                                                   |
| Developer platform (outbound webhooks, OpenAPI) | Missing    | `/api/v1/docs` is a static list                                                                                |
| Frontend dashboard                              | Needs work | Consumer-banking layout. Workflows page was fully sample data; hardcoded alert badge; unbacked marketing stats |
| Infrastructure (Docker/K8s/Terraform)           | Partial    | Not changed in Release 1. The referenced Helm chart is absent                                                  |

## Release 1 progress

| Spec                               | Status                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| S0 Baseline and honesty            | Done: DB untracked, fake credentials/stats/badge removed, docs added                                                                                                                                                                                                                                                                                                                                                                                           |
| S1 Ledger                          | Done: journal + immutable postings, per-currency balance, projection verify (11 tests)                                                                                                                                                                                                                                                                                                                                                                         |
| S2 Payments and idempotency        | Done: state machine, journal templates, review holds, refunds/reversals, Idempotency-Key, /api/v2 (21 tests). v1 payment endpoints unchanged and deprecated                                                                                                                                                                                                                                                                                                    |
| S3 Webhooks and reconciliation     | Done: signed Stripe/sandbox webhooks, dedupe, out-of-order handling, reconciliation runs (7 tests). Stripe adapter untested against live Stripe                                                                                                                                                                                                                                                                                                                |
| S4 Tenancy, roles, API keys, audit | Done: orgs, memberships, 6 roles, scoped API keys, append-only audit, cross-tenant route matrix (6 tests)                                                                                                                                                                                                                                                                                                                                                      |
| S5 Fraud decisions                 | Done: per-payment explained decision, device/IP and fan-in signals, NetworkX case graph, analyst actions with audit, stats from real rows, model release approval gate (8 tests). No model trained; rules-only unless an approved model is active                                                                                                                                                                                                              |
| S6 Jobs and workflows              | Done: DB job queue with leases, backoff `min(2^n·base,300)s` and dead letters (`flask worker`); versioned workflows (draft → immutable published versions), safe expression language, nodes trigger/condition/set/delay/approval/http_request/payment/notify/end, event triggers, simulate mode, four-eyes approvals, per-node payment limits through PaymentService, HTTPS host allowlist, 3 templates (8 tests)                                              |
| S7 Developer platform              | Done: transactional outbox, signed outbound webhooks with retry/replay and private-address blocking, event log, daily usage counters, generated `/api/v2/openapi.json`, `/system/health` (public) and `/system/status` (3 tests). No SDKs published                                                                                                                                                                                                            |
| S8 Compliance honesty              | Done: ScreeningProvider interface; only a labelled SimulatedScreeningProvider ships (fictional watchlist, `simulated: true` everywhere); production boot refuses simulated screening and SANCTIONS_MOCK_MODE; screening records and compliance cases with audited workflow (5 tests). v1 `/kyc` and `/kyc-aml` routes don't collide and are left as-is (deprecated); v1 mock results now carry `simulated: true`. No real KYC/sanctions provider is integrated |
| S9 Console redesign                | Done: operator console at `/app` on `/api/v2` (14 screens, dark/light, role-aware nav, ⌘K search, lookup-only assistant with sources), `/metrics/overview`, `/search`, `/assistant/ask`, `flask seed-sandbox`. Offline demo login, fabricated demo data and 49 unreachable consumer files removed; old routes redirect to the console                                                                                                                          |
| S10 Hardening and release          | Done: per-credential rate limits on /api/v2 (stricter on money routes), CORS allowlist enforced in production, PII/secret log masking, Alembic `003_platform_v2` (round-trip tested), `scripts/e2e_smoke.py`, bandit/npm audit findings fixed or recorded, lint clean (flake8 on new code, `npm run lint`)                                                                                                                                                     |

## Fixes found along the way

- Fraud screening sent minor units to the ML model (EUR 2,500.00 scored as 250,000), so a loaded model blocked everything. Amounts now go in major units, and a synthetic-trained model can't block on its own.
- The Alembic environment crashed (`alembic.ini` has no logging sections) and `create_all()` at startup conflicted with migrations.
- Flask-Limiter silently used in-memory storage because the config key was misnamed; the global 1000/hour per-IP default would also have throttled operators behind one office IP.
- Production accepted the development `JWT_SECRET_KEY` default (tokens forgeable); startup now rejects it.
- Account numbers, transaction references and card digits used `random`; now `secrets`.
- `eval()` in the unused no-code rule engine and workflow builder replaced with the safe expression evaluator; SQL identifiers in data-quality checks are validated.

## Test counts (end of Release 1)

Backend `pytest` 296 passed · ML services 75 passed · frontend `vitest` 109 passed (31 tests for deleted, unreachable screens were removed with them) · `scripts/e2e_smoke.py` passed against the dev server.
