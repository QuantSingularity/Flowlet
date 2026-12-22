# Security Requirements

Status: **Release 1**. Scan results recorded 2026-12-22.

## Requirements

| #     | Requirement                                                                                                                                                                                          | Where enforced                                             |
| ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------- |
| SR-1  | Every v2 request resolves to exactly one organization and environment                                                                                                                                | `domain/tenancy/context.py`                                |
| SR-2  | Every v2 data access goes through `scoped()`; cross-tenant access returns 404                                                                                                                        | services, plus cross-tenant test matrix                    |
| SR-3  | Role-based permissions on every v2 route                                                                                                                                                             | `require(perm)` decorator                                  |
| SR-4  | API keys are stored only as SHA-256 hashes; the secret is shown once; keys are rotatable and revocable                                                                                               | `domain/tenancy`                                           |
| SR-5  | Test keys (`fl_test_`) can't touch live data                                                                                                                                                         | context resolution                                         |
| SR-6  | Money-moving calls are idempotent                                                                                                                                                                    | `Idempotency-Key` middleware                               |
| SR-7  | Posted ledger rows are immutable                                                                                                                                                                     | ORM flush guard                                            |
| SR-8  | Inbound webhooks are signature-verified; outbound webhooks are HMAC-signed                                                                                                                           | `domain/providers`, `domain/developers`                    |
| SR-9  | Workflows can't run code or reach non-allowlisted hosts, and financial steps run with explicit limits                                                                                                | `domain/workflows`                                         |
| SR-10 | Simulated compliance providers are refused in production config                                                                                                                                      | app startup                                                |
| SR-11 | Sensitive actions are written to the audit log (actor, org, action, target, request id)                                                                                                              | `domain/audit.py`                                          |
| SR-12 | Secrets come only from environment variables; none are committed                                                                                                                                     | review, `.gitignore`                                       |
| SR-13 | CORS is restricted to configured origins (production: explicit `https://` only, startup fails otherwise); auth endpoints are rate limited per IP, /api/v2 per credential, money routes more strictly | `app.py`, `domain/api/__init__.py`                         |
| SR-14 | Logs never contain emails, card numbers, IBANs, bearer tokens, API keys or secrets in clear                                                                                                          | `security/log_masking.py`                                  |
| SR-15 | No dynamic code execution on user-supplied expressions                                                                                                                                               | `domain/workflows/expr.py` (also used by legacy `nocode/`) |

## Scan results

### bandit (`bandit -r code/backend/src`)

- New platform code (`src/domain`, log masking): 0 findings. One LOW (silent optional-import fallback) changed to log instead.
- Whole backend before fixes: 36 (4 HIGH, 7 MEDIUM, 25 LOW). Fixed:
  - B324 weak hashes: MD5/SHA1 options removed from the security hash helpers (no callers); gateway cache key marked `usedforsecurity=False`.
  - B307 `eval()` in `nocode/rule_engine.py` and `nocode/workflow_builder.py` (not routed) replaced with the safe evaluator.
  - B608 SQL in `analytics/data_warehouse.py` data-quality checks: identifiers validated against `[A-Za-z_][A-Za-z0-9_]*`, bounds bound as parameters (annotated `nosec`).
  - B311 `random` for account numbers, transaction references and card digits: switched to `secrets`.
- Remaining: 21 LOW in legacy code. B110 try/except/pass (13): best-effort paths, left for legacy cleanup. B105 (8): enum values such as `PASSWORD_CHANGE = "password_change"`, a `"DELETED"` placeholder hash, and the development defaults for `SECRET_KEY`/`JWT_SECRET_KEY`. Production startup rejects both defaults; the `JWT_SECRET_KEY` check was missing and was added in this release (a default JWT key would let anyone forge tokens).

### npm audit (`web-frontend`)

- Before: 72 (9 critical, 22 high, 40 moderate, 1 low); production dependencies 14.
- `npm audit fix` (semver-compatible only): 45 remain, production dependencies **1**.
- Remaining production: `zod` (high) needs the 3→4 major upgrade, which changes schema APIs used by the auth forms — tracked for Release 2.
- Remaining dev-only (vitest/vite 5→7, storybook, jest, vite-plugin-dts majors): build and test tooling, not shipped to browsers. Tracked for a tooling upgrade.

## Known gaps (Release 1)

- No penetration test has been performed.
- No encryption-at-rest configuration beyond what the database provides.
- Postgres row-level security is not enabled (planned, Release 2).
- Rate-limit storage defaults to per-process memory; set `RATELIMIT_STORAGE_URI` to Redis when running more than one process.
- `zod` major upgrade outstanding (see npm audit).
