# Release Checklist — Release 1

Each line gets evidence (a command and its result) before the release
branch is merged.

- [ ] Backend test suite green — evidence:
- [ ] ML services test suite green — evidence:
- [ ] Frontend test suite green, type-check and lint clean — evidence:
- [ ] End-to-end smoke script passes — evidence:
- [ ] `flask ledger verify` reports no drift on the seeded sandbox — evidence:
- [ ] Cross-tenant test matrix passes — evidence:
- [ ] `bandit` and `npm audit` reviewed, findings recorded in SECURITY_REQUIREMENTS.md — evidence:
- [ ] Alembic migration upgrade on a fresh DB — evidence:
- [ ] Console checked manually in the browser (every screen loads real data or an honest empty state) — evidence:
- [ ] IMPLEMENTATION_STATUS.md updated — evidence:
- [ ] No secrets or databases committed (`git ls-files | grep -E '\.db$|\.env$'` is empty) — evidence:
