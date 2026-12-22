# Flowlet 2.0 Roadmap

## Release 1 (branch `shassani`)

Specs S0–S10 in `docs/superpowers/specs/2026-12-22-flowlet-2.0-design.md`:
ledger as source of truth, payment lifecycle and idempotency, verified
webhooks and reconciliation, organizations/roles/API keys/audit, explained
fraud decisions, compliance honesty, durable workflows, developer platform
(signed webhooks, OpenAPI, sandbox) and the Flowlet Console redesign.

## Release 2 (planned)

- Python and TypeScript SDK packages generated from the OpenAPI document.
- OAuth 2.0 client credentials for server-to-server access.
- Postgres row-level security as a second tenancy layer.
- Real KYC and sanctions provider adapters (needs provider contracts).
- Champion/challenger and shadow evaluation for fraud models; the
  evaluation report template.
- Cash-flow and liquidity forecasting with confidence intervals.
- AI operations assistant: scoped read tools and a human-approval action
  queue.

## Release 3 (planned)

- Settlement scheduling and merchant payouts.
- Card issuing through a real issuer processor.
- Helm chart, backup and restore drills, disaster-recovery runbook.
