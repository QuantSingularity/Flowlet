# Security Requirements

Status: **Draft (Release 1)**. Scan results are added in S10.

## Requirements
| # | Requirement | Where enforced |
|---|---|---|
| SR-1 | Every v2 request resolves to exactly one organization and environment | `platform/tenancy/context.py` |
| SR-2 | Every v2 data access goes through `scoped()`; cross-tenant access returns 404 | services, plus cross-tenant test matrix |
| SR-3 | Role-based permissions on every v2 route | `require(perm)` decorator |
| SR-4 | API keys are stored only as SHA-256 hashes; the secret is shown once; keys are rotatable and revocable | `platform/tenancy` |
| SR-5 | Test keys (`fl_test_`) can't touch live data | context resolution |
| SR-6 | Money-moving calls are idempotent | `Idempotency-Key` middleware |
| SR-7 | Posted ledger rows are immutable | ORM flush guard |
| SR-8 | Inbound webhooks are signature-verified; outbound webhooks are HMAC-signed | `platform/providers`, `platform/developers` |
| SR-9 | Workflows can't run code or reach non-allowlisted hosts, and financial steps run with explicit limits | `platform/workflows` |
| SR-10 | Simulated compliance providers are refused in production config | app startup |
| SR-11 | Sensitive actions are written to the audit log (actor, org, action, target, request id) | `platform/audit.py` |
| SR-12 | Secrets come only from environment variables; none are committed | review, `.gitignore` |
| SR-13 | CORS is restricted to configured origins; auth and money endpoints are rate limited | `app.py` |

## Known gaps (Release 1)
- No penetration test has been performed.
- No encryption-at-rest configuration beyond what the database provides.
- Postgres row-level security is not enabled (planned, Release 2).
