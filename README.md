# Flowlet

[![CI/CD Status](https://img.shields.io/github/actions/workflow/status/quantsingularity/Flowlet/cicd.yml?branch=main&label=CI%2FCD&logo=github)](https://github.com/quantsingularity/Flowlet/actions/workflows/cicd.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Node 20+](https://img.shields.io/badge/Node-20%2B-339933?logo=nodedotjs&logoColor=white)

Flowlet is an embedded finance platform: a Flask backend whose `/api/v2` exposes a double-entry ledger, payments with idempotency and a full lifecycle, verified provider webhooks and reconciliation, organizations with roles and scoped API keys, explained fraud decisions, compliance cases, durable workflows, and a developer platform (signed outbound webhooks, OpenAPI, usage). The Flowlet Console, a React operator dashboard, runs on top of it. An `ml_services` package scores payments for fraud alongside a rule engine.

<div align="center">
  <img src="docs/images/homepage.bmp" alt="Flowlet home page" width="100%">
</div>

## Table of Contents

- [Overview](#overview)
- [Project Status](#project-status)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Feature Status](#feature-status)
- [Technology Stack](#technology-stack)
- [Installation and Setup](#installation-and-setup)
- [Running the Stack](#running-the-stack)
- [API Surface](#api-surface)
- [Testing](#testing)
- [CI/CD Pipeline](#cicd-pipeline)
- [Documentation](#documentation)
- [Roadmap](#roadmap)
- [Development Log](#development-log)
- [Contributing](#contributing)
- [License](#license)

## Overview

| Topic        | Summary                                                                                                                                                         |
| :----------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Platform API | `/api/v2`: ledger-first payments, organizations and roles, fraud, compliance, workflows and developer tools. Every request is scoped to an organization.        |
| Console      | React operator console at `/app` with 13 screens, role-aware navigation, search, and a responsive layout for phones, tablets and desktops.                      |
| Money        | Every balance comes from immutable journal postings. Amounts are integer minor units, never floats.                                                             |
| Providers    | Payments run through a labelled sandbox provider by default; a Stripe adapter exists. Sanctions screening is simulated and labelled, and refused in production. |
| Legacy API   | `/api/v1` (users, wallets, cards, KYC, AI endpoints) is kept and marked deprecated in favour of `/api/v2`.                                                      |

## Project Status

Flowlet 2.0 Release 1 is a working platform on sandbox rails, not a licensed production payment system.

- **Works end to end:** sign-in with silent session renewal, organizations with six roles and scoped API keys, payments from request to ledger posting (with duplicate-request protection, review holds, refunds and reversals), signed provider webhooks and reconciliation runs, explained fraud decisions with analyst actions, compliance cases, versioned workflows run by a durable job queue, signed outbound webhooks, and the operator console over all of it.
- **Simulated, and labelled as such:** the payment sandbox provider, sanctions and KYC screening (a fictional watchlist), and the demo workspace. Production refuses to start with simulated screening or demo accounts enabled.
- **Not yet real:** no live Stripe account has been exercised, no KYC or sanctions provider is integrated, no fraud model is trained by default (rules-only until an approved model is activated), and no client SDKs are published.

The [feature maturity matrix](#feature-maturity-matrix) gives the detail and the [roadmap](#roadmap) what comes next.

## Architecture

```mermaid
flowchart TD
    console["web-frontend: Flowlet Console (React, TypeScript)"] -->|"HTTP/JSON, Bearer token, X-Flowlet-Org"| v2
    clients["API clients (API keys)"] --> v2
    providers["Payment providers: sandbox, Stripe"] -->|"signed webhooks"| v2
    v2["/api/v2 blueprint: tenancy, rate limits, idempotency"] --> domain["Domain services: ledger, payments, reconciliation, fraud, compliance, workflows, developers"]
    v1["/api/v1 (legacy, deprecated)"] --> legacy["Users, wallets, cards, KYC, AI routes"]
    domain --> db[("SQLAlchemy and Alembic: SQLite in development, PostgreSQL")]
    domain --> jobs["Job queue: flask worker (leases, retries, dead letters)"]
    domain -->|"fraud scoring"| ml["ml_services: rule engine and model ensemble"]
    jobs -->|"signed outbound webhooks"| endpoints["Customer webhook endpoints"]
```

The ledger is the source of truth: payments, refunds and reversals post balanced journal entries, and balances are projections that `flask ledger verify` can recheck. Every `/api/v2` request resolves an organization and an environment (sandbox or live), and every financial or administrative action writes to an append-only audit log. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md).

## Project Structure

| Path                      | Purpose                                                                                                     |
| :------------------------ | :---------------------------------------------------------------------------------------------------------- |
| `code/backend/src/domain` | Release 1 platform: ledger, payments, providers, reconciliation, tenancy, fraud, compliance, workflows, API |
| `code/backend/src`        | Flask app, configuration, security, and the legacy `/api/v1` routes                                         |
| `code/backend/migrations` | Alembic migrations (`003_platform_v2` adds the Release 1 schema)                                            |
| `code/backend/tests`      | Backend tests; `tests/domain` covers the Release 1 platform                                                 |
| `code/ml_services`        | Fraud detection (rules and model ensemble), risk, transaction intelligence, model registry, and tests       |
| `web-frontend`            | React, TypeScript and Vite: the Flowlet Console (`src/console`) and the public pages                        |
| `infrastructure`          | Docker Compose, Kubernetes manifests, Terraform, Ansible, and monitoring configuration                      |
| `scripts`                 | Setup, start, stop and lint scripts, plus `e2e_smoke.py`                                                    |
| `docs`                    | Project documentation                                                                                       |
| `.github`                 | CI/CD workflow and its documentation                                                                        |

## Feature Status

### Feature maturity matrix

Status: **Working** (does what it says, covered by tests), **Simulated** (works against a labelled sandbox or fictional data), **Partial** (works with gaps), **Legacy** (kept from before Release 1, deprecated).

| Feature                    | Current implementation                                                                                                                                                          | Evidence / source file                                                                             | Status    | Remaining work                                          |
| :------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | :------------------------------------------------------------------------------------------------- | :-------- | :------------------------------------------------------ |
| Ledger                     | Double-entry journal with immutable postings, per-currency balances, and a projection check                                                                                     | `src/domain/ledger/service.py`, `tests/domain/test_ledger.py`                                      | Working   | None for Release 1                                      |
| Payments                   | Lifecycle state machine, journal templates, review holds, refunds and reversals, `Idempotency-Key` replay protection                                                            | `src/domain/payments/`, `src/domain/api/idempotency.py`, `tests/domain/test_payments.py`           | Working   | Settlement scheduling and payouts                       |
| Provider webhooks          | Signed Stripe and sandbox webhooks, deduplication, out-of-order handling                                                                                                        | `src/domain/providers/`, `tests/domain/test_webhooks_reconciliation.py`                            | Partial   | Stripe adapter not yet exercised against a live account |
| Reconciliation             | Runs that compare provider records with the ledger and report each difference                                                                                                   | `src/domain/reconciliation/service.py`, `tests/domain/test_webhooks_reconciliation.py`             | Working   | Scheduled runs per provider                             |
| Organizations and API keys | Organizations, memberships, six roles, scoped and rotatable API keys, append-only audit log, cross-tenant route checks                                                          | `src/domain/tenancy/`, `src/domain/audit.py`, `tests/domain/test_tenancy.py`                       | Working   | OAuth client credentials; Postgres row-level security   |
| Fraud decisions            | Explained decision per payment, device, IP and fan-in signals, case graph, analyst actions with audit, model release approval gate                                              | `src/domain/fraud/`, `tests/domain/test_fraud.py`                                                  | Partial   | No model trained by default: rules-only until approved  |
| Compliance                 | Screening provider interface with a labelled simulated provider, screening records, audited compliance cases; production refuses simulated screening                            | `src/domain/compliance/`, `tests/domain/test_compliance.py`                                        | Simulated | Real KYC and sanctions providers (needs contracts)      |
| Workflows                  | Versioned workflows (draft, then immutable published versions), safe expression language, approvals, payment limits, simulate mode, templates, a durable job queue with retries | `src/domain/workflows/`, `src/domain/jobs.py`, `tests/domain/test_workflows.py`                    | Working   | More node types                                         |
| Developer platform         | Transactional outbox, signed outbound webhooks with retry and replay, event log, daily usage counters, generated OpenAPI, system health and status                              | `src/domain/developers/`, `src/domain/api/system.py`, `tests/domain/test_developers.py`            | Working   | Published Python and TypeScript SDKs                    |
| Operator console           | 13 screens on `/api/v2`, role-aware navigation, search, a lookup-only assistant with sources, light and dark themes, responsive layout                                          | `web-frontend/src/console/`, `web-frontend/src/tests/console/`                                     | Working   | None for Release 1                                      |
| Sessions                   | Short-lived access tokens renewed quietly with a rotating refresh token; on failure, sign-in returns to the same page                                                           | `web-frontend/src/lib/api/session.ts`, `web-frontend/src/tests/console/session.test.ts`            | Working   | None for Release 1                                      |
| Demo workspace             | `flask seed-demo` builds a 90-day demo organization; one-click demo sign-in in development only                                                                                 | `src/domain/demo.py`, `tests/domain/test_demo.py`                                                  | Simulated | None: development only, refused in production           |
| Security hardening         | Per-credential rate limits (stricter on money routes), CORS allowlist in production, PII and secret log masking, production config checks                                       | `tests/domain/test_rate_limits.py`, `tests/test_log_masking.py`, `tests/test_production_config.py` | Working   | None for Release 1                                      |
| Legacy `/api/v1`           | Users, wallets, cards, KYC and AI routes from before Release 1                                                                                                                  | `code/backend/src/routes/`                                                                         | Legacy    | Retire once clients move to `/api/v2`                   |

## Technology Stack

| Area           | Technology                                                                              |
| :------------- | :-------------------------------------------------------------------------------------- |
| Backend API    | Python 3.11+, Flask, Flask-Limiter, Gunicorn                                            |
| Data layer     | SQLAlchemy 2, Alembic, SQLite (development), PostgreSQL, Redis                          |
| Payments       | Sandbox provider, Stripe adapter                                                        |
| Fraud and ML   | Rule engine, scikit-learn, XGBoost, LightGBM, NetworkX (case graph)                     |
| Web frontend   | React 19, TypeScript, Vite, Redux Toolkit, Tailwind CSS v4, Radix UI                    |
| Infrastructure | Docker, Docker Compose, Kubernetes manifests, Terraform, Ansible                        |
| Monitoring     | Prometheus, Grafana, Alertmanager                                                       |
| CI/CD          | GitHub Actions                                                                          |
| Testing        | pytest (backend, ML services), Vitest and Testing Library (web), `scripts/e2e_smoke.py` |

## Installation and Setup

Prerequisites: Python 3.11+ and Node.js 20+. Docker is optional.

```bash
git clone https://github.com/quantsingularity/Flowlet.git
cd Flowlet

# Backend (requirements include the ml_services dependencies)
cd code/backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Web frontend
cd ../../web-frontend
npm install
```

For a scripted setup, `./scripts/setup.sh --env development` installs everything and writes a `dev-start.sh` that `./scripts/start.sh` runs. Full instructions are in [docs/INSTALLATION.md](docs/INSTALLATION.md).

## Running the Stack

```bash
# 1) Backend (from code/backend, venv active)
python run_server.py          # http://localhost:8000
flask worker                  # job queue: workflows, outbound webhooks (separate terminal)

# 2) Demo data (optional, development only)
flask seed-demo               # 90-day demo workspace and demo sign-ins

# 3) Console (from web-frontend)
npm run dev                   # http://localhost:3000, proxies /api to :8000
```

Open `http://localhost:3000`, sign in (or use a demo sign-in button), and the console opens at `/app`. For the full containerized stack with PostgreSQL, Redis and monitoring, run `docker compose up -d` in `infrastructure/docker` after copying `.env.example` to `.env`.

See [docs/USAGE.md](docs/USAGE.md) and [docs/CONFIGURATION.md](docs/CONFIGURATION.md).

## API Surface

Base URL `http://localhost:8000/api/v2`. Requests carry a Bearer token (user session or API key) and an `X-Flowlet-Org` header; writes accept an `Idempotency-Key`. The generated OpenAPI document is at `/api/v2/openapi.json`.

| Group              | Prefix                                                           | Covers                                                         |
| :----------------- | :--------------------------------------------------------------- | :------------------------------------------------------------- |
| Organizations      | `/orgs`, `/api-keys`, `/audit`                                   | Members, roles, API keys, audit log                            |
| Wallets and ledger | `/wallets`, `/ledger`                                            | Accounts, balances, journal entries, verification              |
| Payments           | `/payments`                                                      | Create, trace, approve or block held payments, refund, reverse |
| Reconciliation     | `/reconciliation`, `/webhooks`                                   | Provider webhooks, reconciliation runs and their differences   |
| Fraud              | `/fraud`                                                         | Decisions, cases, analyst actions, statistics                  |
| Compliance         | `/compliance`                                                    | Screening records and compliance cases                         |
| Workflows          | `/workflows`, `/workflow-runs`, `/workflow-templates`            | Drafts, published versions, runs, approvals, templates         |
| Developers         | `/webhook-endpoints`, `/webhook-deliveries`, `/events`, `/usage` | Outbound webhooks, delivery replay, event log, usage           |
| Console            | `/metrics`, `/search`, `/assistant`, `/sandbox`                  | Overview metrics, search, lookup assistant, sandbox tools      |
| System             | `/system`, `/openapi.json`                                       | Health (public), status, API schema                            |

Authentication (register, login, refresh) stays under `/api/v1/auth`. The rest of `/api/v1` is legacy. Full request and response shapes are in [docs/API.md](docs/API.md).

## Testing

| Suite       | Directory          | Run locally                                     |
| :---------- | :----------------- | :---------------------------------------------- |
| Backend     | `code/backend`     | `pytest tests/`                                 |
| ML services | `code/ml_services` | `pytest tests/`                                 |
| Web         | `web-frontend`     | `npm test -- --run`                             |
| Smoke test  | repository root    | `python3 scripts/e2e_smoke.py` (server running) |

The backend and web suites run in CI; see [CI/CD Pipeline](#cicd-pipeline).

### Test baseline

Measured locally on 2026-12-22 (Python 3.12, Node 20+).

| Suite       | Total | Passed | Failed | Notes                                                                                               |
| :---------- | ----: | -----: | -----: | :-------------------------------------------------------------------------------------------------- |
| Backend     |   301 |    301 |      0 | Includes the Release 1 platform suite in `tests/domain`                                             |
| ML services |    75 |     74 |      1 | The latency-budget test depends on machine speed; it fails the same way on `main` on a busy machine |
| Web         |   134 |    134 |      0 |                                                                                                     |

## CI/CD Pipeline

GitHub Actions (`.github/workflows/cicd.yml`) runs on pushes and pull requests to `main` and `develop`, and on manual dispatch. Every job after the first depends on **Code Quality Checks**, so the other five run in parallel once formatting passes.

| #   | Job                       | Depends on          | What it does                                                                                                                                             |
| :-- | :------------------------ | :------------------ | :------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | Code Quality Checks       | None                | `autoflake` and `black --check` on Python, plus a repository-wide Prettier check (JS, TS, JSON, HTML, CSS, Markdown, Solidity, YAML)                     |
| 2   | Backend Test & Build      | Code Quality Checks | Runs pytest with coverage, builds the backend Docker image, checks its contents, and uploads the image                                                   |
| 3   | Web-Frontend Test & Build | Code Quality Checks | `npm ci`, the Vitest suite, the production Vite build, and a bundle upload                                                                               |
| 4   | Docs Validation           | Code Quality Checks | markdownlint, offline link and anchor checks, syntax checks for code samples, docs and scripts consistency checks, and an advisory external link check   |
| 5   | Infrastructure Validation | Code Quality Checks | Terraform, Kubernetes and Ansible validation, plus yamllint, Prometheus and Alertmanager config, Docker Compose and Dockerfile checks, and a secret scan |
| 6   | Scripts Validation        | Code Quality Checks | ShellCheck, syntax, shebang, and executable-bit checks on every shell script, plus a `--help` smoke test for the CLI scripts                             |

Coverage reports are kept for 30 days and build artifacts for 7 days. The step-by-step breakdown of each job is in [.github/readme/README.md](.github/readme/README.md).

## Documentation

| Document                                                       | Contents                              |
| :------------------------------------------------------------- | :------------------------------------ |
| [docs/README.md](docs/README.md)                               | Documentation index                   |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)                   | System architecture                   |
| [docs/API.md](docs/API.md)                                     | REST API reference                    |
| [docs/INSTALLATION.md](docs/INSTALLATION.md)                   | Setup for all components              |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md)                 | Environment variables and config      |
| [docs/USAGE.md](docs/USAGE.md)                                 | Running and using the platform        |
| [docs/CLI.md](docs/CLI.md)                                     | Scripts and command reference         |
| [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) | What is built, simulated, or planned  |
| [docs/TECHNICAL_DECISIONS.md](docs/TECHNICAL_DECISIONS.md)     | Why the main design choices were made |
| [docs/SECURITY_REQUIREMENTS.md](docs/SECURITY_REQUIREMENTS.md) | Security controls                     |
| [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md)         | Release 1 checks                      |
| [docs/ROADMAP_2.0.md](docs/ROADMAP_2.0.md)                     | Releases 2 and 3                      |
| [docs/ML_MODEL_PERFORMANCE.md](docs/ML_MODEL_PERFORMANCE.md)   | Model evaluation methodology          |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)             | Common issues and fixes               |
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md)                   | Contribution guide                    |

## Roadmap

Release 1 was built on the `shassani` branch, one spec at a time; each spec is one commit, tested and pushed before the next. Details are in the [Development Log](#development-log) and the [design spec](docs/superpowers/specs/2026-12-22-flowlet-2.0-design.md).

| Milestone                          | Deliverables                                                                                    | Status |
| :--------------------------------- | :---------------------------------------------------------------------------------------------- | :----- |
| S0: Baseline and honesty           | Audit of `main`, status docs, database untracked, fake data and unbacked claims removed         | Done   |
| S1: Ledger as source of truth      | Double-entry journal, immutable postings, per-currency balances, projection check               | Done   |
| S2: Payments and idempotency       | Lifecycle state machine, journal templates, refunds and reversals, `Idempotency-Key`, `/api/v2` | Done   |
| S3: Webhooks and reconciliation    | Signed provider webhooks, deduplication, reconciliation runs                                    | Done   |
| S4: Organizations, roles, API keys | Organizations, six roles, scoped API keys, append-only audit log                                | Done   |
| S5: Fraud intelligence             | Explained decisions, device and graph signals, analyst actions, model release approval gate     | Done   |
| S6: Durable workflows              | Job queue with retries and dead letters, versioned workflow engine, approvals, templates        | Done   |
| S7: Developer platform             | Outbox, signed outbound webhooks, event log, usage, OpenAPI, system status                      | Done   |
| S8: Compliance honesty             | Labelled simulated screening, production guard, compliance cases                                | Done   |
| S9: Operator console               | Flowlet Console on `/api/v2`; unreachable consumer screens removed                              | Done   |
| S10: Hardening and release         | Rate limits, CORS, log masking, migrations, smoke test, release docs                            | Done   |

### Left for later

Planned in [docs/ROADMAP_2.0.md](docs/ROADMAP_2.0.md):

- **Release 2:** Python and TypeScript SDKs from the OpenAPI document, OAuth 2.0 client credentials, Postgres row-level security, real KYC and sanctions providers, champion and challenger fraud models, cash-flow forecasting, and an AI operations assistant with human approval.
- **Release 3:** settlement scheduling and merchant payouts, card issuing through a real processor, a Helm chart, and backup and disaster-recovery runbooks.
- **Found during Release 1:** the `wallet-service`, `api-gateway` and `ai-fraud-detection` Dockerfiles in `infrastructure/docker` copy source folders that are not in the repository, so those images cannot be built.

## Development Log

Changes made on the `shassani` branch after the S0–S10 specs, newest first.

- **CI alignment:** added the Docs, Infrastructure and Scripts Validation jobs used across the QuantSingularity repositories, and fixed what they found (an invalid Terraform S3 encryption block, `--help` on the CLI scripts, markdown and link errors in the docs).
- **Repository formatting:** formatted the repository with black and Prettier so the Code Quality job passes.
- **Sessions:** expired access tokens renew quietly; when renewal fails, sign-in returns the user to the same page.
- **Responsive UI:** the console works on phones and tablets (drawer, icon rail, bottom bar, card lists, bottom sheets); split-screen sign-up; refreshed public pages.
- **Demo workspace:** `flask seed-demo` builds a 90-day demo organization with one-click demo sign-in (development only), and the logo is consistent on every page.
- **Fixes:** readable daily bar charts at 30 days and more; the reconciliation screen renders nested run summaries.

## Contributing

See [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md).

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.
