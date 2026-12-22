# Release Checklist — Release 1

Each line gets evidence (a command and its result) before the release
branch is merged. Evidence recorded 2026-12-22 on branch `shassani`.

- [x] Backend test suite green — `cd code/backend && .venv/bin/python -m pytest -q` → 296 passed
- [x] ML services test suite green — `cd code/ml_services && pytest -q -o addopts=""` → 75 passed
- [x] Frontend test suite green, type-check and lint clean — `npx tsc --noEmit` clean; `npm run lint` clean (0 warnings); `vitest run` → 109 passed; `npm run build` OK
- [x] End-to-end smoke script passes — `python3 scripts/e2e_smoke.py` → "smoke test passed" (idempotent replay, transfer + ledger trace, refund, cross-tenant 404, ledger clean, OpenAPI 65 paths)
- [x] `flask ledger verify` reports no drift on the seeded sandbox — "ledger verify: 0 issue(s) across 6 organization(s)"
- [x] Cross-tenant test matrix passes — `tests/domain/test_tenancy.py` (all /api/v2 rules × methods)
- [x] `bandit` and `npm audit` reviewed, findings recorded in SECURITY_REQUIREMENTS.md
- [x] Alembic migration upgrade on a fresh DB — `tests/test_migrations.py` (upgrade to head, columns match models, downgrade to 002, upgrade again)
- [x] Console checked manually in the browser — overview, payments, trace, fraud investigation, workflows, designer + simulate, compliance, system loaded seeded sandbox data
- [x] IMPLEMENTATION_STATUS.md updated
- [x] No secrets or databases committed — `git ls-files | grep -E '\.db$|\.env$'` is empty
- [x] Demo logins cannot reach production — `ProductionConfig.DEMO_ACCOUNTS_ENABLED = False` and `validate_config` rejects `FLOWLET_DEMO_ACCOUNTS=true` (`tests/domain/test_demo.py`)
