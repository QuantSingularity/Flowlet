# CI/CD Pipeline

Flowlet uses a single GitHub Actions workflow, [`cicd.yml`](../workflows/cicd.yml), to validate every change. It contains six jobs: one formatting gate followed by five jobs that run in parallel and cover the backend, web app, documentation, infrastructure, and shell scripts. See the [root README](../../README.md) for the project overview.

## Triggers

| Trigger             | Scope                          | Purpose                                         |
| :------------------ | :----------------------------- | :---------------------------------------------- |
| `push`              | `main` and `develop`           | Validate every commit that lands on a main line |
| `pull_request`      | Targeting `main` and `develop` | Block merges that fail any check                |
| `workflow_dispatch` | Any branch, run manually       | On-demand execution                             |

## Pipeline Overview

```mermaid
flowchart LR
    cq["1. Code Quality Checks"] --> be["2. Backend Test & Build"]
    cq --> web["3. Web-Frontend Test & Build"]
    cq --> docs["4. Docs Validation"]
    cq --> infra["5. Infrastructure Validation"]
    cq --> scripts["6. Scripts Validation"]
```

| #   | Job ID                        | Display name              | Depends on     | Timeout    | Runtime                                 |
| :-- | :---------------------------- | :------------------------ | :------------- | :--------- | :-------------------------------------- |
| 1   | `code_quality`                | Code Quality Checks       | None           | Default    | Python 3.11, Node 20                    |
| 2   | `backend_test_build`          | Backend Test & Build      | `code_quality` | Default    | Python 3.11, Docker                     |
| 3   | `web-frontend_test_and_build` | Web-Frontend Test & Build | `code_quality` | Default    | Node 20                                 |
| 4   | `docs_validation`             | Docs Validation           | `code_quality` | 10 minutes | Node 20, Python 3.11                    |
| 5   | `infrastructure_validation`   | Infrastructure Validation | `code_quality` | 30 minutes | Python 3.11, Terraform, Ansible, Docker |
| 6   | `scripts_validation`          | Scripts Validation        | `code_quality` | 10 minutes | Python 3.11                             |

If Code Quality Checks fails, none of the other five jobs start, so formatting problems fail the run before any heavy dependencies are installed.

## Job 1: Code Quality Checks

| Stage                 | Control area          | Detail                                                                                               |
| :-------------------- | :-------------------- | :--------------------------------------------------------------------------------------------------- |
| Source integrity      | Checkout              | Full repository checkout with complete Git history (`fetch-depth: 0`)                                |
| Python runtime        | Standardization       | Python 3.11 with `autoflake` and `black==25.11.0` (pinned so a new release cannot change formatting) |
| Python hygiene        | Unused code           | `autoflake --remove-all-unused-imports --remove-unused-variables --recursive --check .`              |
| Python style          | Formatting            | `black . --check` across the whole repository                                                        |
| Node runtime          | Standardization       | Node.js 20 with `prettier` and `prettier-plugin-solidity` installed globally                         |
| Repository formatting | Prettier              | Checks `js`, `jsx`, `ts`, `tsx`, `json`, `html`, `css`, `md`, `sol`, `yml`, and `yaml` files         |
| Compliance gate       | Fail on any deviation | Both checks are non-mutating, so a formatting difference fails the job instead of rewriting code     |

## Job 2: Backend Test & Build

| Stage             | Control area   | Detail                                                                                                                                              |
| :---------------- | :------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------- |
| Environment       | Dependencies   | Python 3.11 with pip caching keyed on `code/backend/requirements.txt`; installs `pytest`, `pytest-cov`, and `pytest-asyncio`                        |
| Tests             | Backend suite  | `pytest tests/ --tb=short --strict-markers -v --cov=. --cov-report=xml:coverage.xml` from `code/backend`                                            |
| Reporting         | Coverage       | Uploads `backend-coverage-report` (`coverage.xml`) on every run, even when tests fail, kept for 30 days                                             |
| Image build       | Backend image  | Builds `code/backend/Dockerfile` with `code` as the context, tagged `flowlet-backend:ci-<sha>`                                                      |
| Build performance | Layer cache    | Docker Buildx with the GitHub Actions layer cache                                                                                                   |
| Image check       | Contents       | Imports Flask, Gunicorn and the ML libraries inside the image, and checks `run_server.py`, the `ml_services` package and a writable model directory |
| Reporting         | Image artifact | Exports the image with `docker save`, compresses it to `backend-image.tar.gz`, and uploads it, kept for 7 days                                      |

## Job 3: Web-Frontend Test & Build

| Stage        | Control area   | Detail                                                                                                              |
| :----------- | :------------- | :------------------------------------------------------------------------------------------------------------------ |
| Environment  | Node runtime   | Node.js 20 with npm caching keyed on `web-frontend/package-lock.json`, running in the `web-frontend` directory      |
| Dependencies | Locked install | `npm ci --legacy-peer-deps`, which installs exactly what the lock file pins and tolerates peer dependency conflicts |
| Tests        | Vitest         | `CI=true npm test`, which makes Vitest run once instead of watching                                                 |
| Build        | Production     | `CI=false npm run build` (TypeScript project build, then Vite)                                                      |
| Reporting    | Artifact       | Uploads `frontend-dist` (`web-frontend/dist/`) on success, kept for 7 days                                          |

## Job 4: Docs Validation

| Stage             | Control area             | Detail                                                                                                                                                                                             |
| :---------------- | :----------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Markdown linting  | markdownlint-cli2 0.24.0 | Lints `docs/**/*.md` and the root `README.md`. Line length (MD013) is left to Prettier and a short list of inline HTML elements is allowed for badges and images. Every other default rule applies |
| Link integrity    | lychee 0.24.2 (offline)  | Checks internal links and heading anchors in `docs/**/*.md`, `README.md`, `infrastructure/**/README.md`, and `.github/readme/README.md`                                                            |
| Code samples      | Syntax validation        | Parses fenced `python` blocks with `ast`, checks `bash`, `sh`, and `shell` blocks with `bash -n`, and parses `json` blocks in `docs/` and the root `README.md`                                     |
| Script docs       | Consistency              | Every `scripts/*.sh` must appear in `docs/CLI.md`, and every script documented there must exist                                                                                                    |
| Docs index        | Consistency              | Every page in `docs/` and `docs/examples/` must be linked from `docs/README.md`                                                                                                                    |
| Repository weight | Size warning             | Warns (does not fail) about files in `docs/` larger than 5 MB, which currently includes the BMP hero image                                                                                         |
| External links    | Advisory                 | Checks external links with 2 retries and a 20 second timeout, accepting `2xx` and `429`; marked `continue-on-error`, so it never fails the job                                                     |

## Job 5: Infrastructure Validation

Tool versions are pinned in the job: Kubernetes schemas 1.28.0, kubeconform 0.8.0, hadolint 2.15.1, Terraform 1.9.8, and TFLint v0.65.0. Python tooling comes from `infrastructure/requirements-ci.txt`, and `ANSIBLE_CONFIG` points at `infrastructure/ansible/ansible.cfg`.

| Stage      | Control area        | Detail                                                                                                                                                                                                                                                                          |
| :--------- | :------------------ | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Terraform  | Formatting          | `terraform fmt -check -recursive -diff` in `infrastructure/terraform`                                                                                                                                                                                                           |
| Terraform  | Validation          | `terraform init -backend=false -input=false`, then `terraform validate`                                                                                                                                                                                                         |
| Terraform  | Toggle wiring       | Every `enable_*` variable declared in `variables.tf` must be used by a root module file, otherwise the job fails                                                                                                                                                                |
| Terraform  | Linting             | `tflint --recursive --minimum-failure-severity=error` fails on errors and prints warnings                                                                                                                                                                                       |
| Kubernetes | Manifests           | `kubeconform -strict` on every manifest under `infrastructure/kubernetes` against the 1.28.0 schemas plus the CRDs catalog; fails if any resource is skipped for lack of a schema. The API-server audit policy is excluded, because it is a config file, not a cluster resource |
| Kubernetes | Pod Security labels | Every Namespace defined in more than one file must carry the same `pod-security.kubernetes.io/*` labels                                                                                                                                                                         |
| Ansible    | Syntax              | Installs collections from `requirements.yml`, then `ansible-playbook --syntax-check` on `site.yml` and every playbook in `playbooks/`, with the example inventory                                                                                                               |
| Ansible    | Linting             | `ansible-lint --offline --profile min`, which requires content to load but does not enforce full style rules                                                                                                                                                                    |
| YAML       | yamllint            | Lints `kubernetes`, `ansible`, `docker`, and the backend and web Compose files with the `relaxed` ruleset, line length and truthy checks disabled                                                                                                                               |
| Monitoring | Prometheus config   | `promtool check config` and `amtool check-config` using the same images (`prom/prometheus:v2.47.0`, `prom/alertmanager:v0.27.0`) and mounts as `docker-compose.yml`                                                                                                             |
| Docker     | Compose validation  | `docker compose config --quiet` for the infrastructure stack (with and without the override file, using `.env.example`), the backend and the web Compose files, plus a check that no two services publish the same host port                                                    |
| Docker     | Dockerfile linting  | `hadolint --failure-threshold error` on every tracked Dockerfile                                                                                                                                                                                                                |
| Docker     | COPY sources        | Every `COPY` and `ADD` source in `Dockerfile.backend` and `Dockerfile.frontend` must exist in the build context (the repository root)                                                                                                                                           |
| Secrets    | Hard-coded secrets  | Scans `terraform`, `kubernetes`, `ansible`, and `docker` for password, secret, API key, and private key patterns, ignoring `.example` files, placeholders, and comment lines                                                                                                    |

The example Ansible inventory has no hosts, so the host-matching check used by repositories with a real inventory does not apply here.

## Job 6: Scripts Validation

| Stage        | Control area      | Detail                                                                                                                                            |
| :----------- | :---------------- | :------------------------------------------------------------------------------------------------------------------------------------------------ |
| Static check | ShellCheck        | `shellcheck --severity=warning` on every tracked `*.sh` file; warnings and errors fail the job (`shellcheck-py==0.11.0.1`)                        |
| Static check | Stricter findings | Advisory: `shellcheck --severity=info`, marked `continue-on-error`                                                                                |
| Syntax       | `bash -n`         | Parses every tracked shell script and requires a `bash` or `sh` shebang on the first line                                                         |
| Repository   | Executable bit    | Every tracked `*.sh` file must be mode `100755` in Git; the error message shows the `git update-index --chmod=+x` fix                             |
| Runtime      | `--help` smoke    | Runs `--help` with a 30 second timeout on `scripts/lint.sh`, `setup.sh`, `start.sh`, and `stop.sh`, and requires exit code 0 with a usage message |
| Safety       | Clean tree        | Fails if any `--help` run modifies the working tree                                                                                               |

## Artifacts

| Artifact                  | Produced by               | Contents                    | Retention |
| :------------------------ | :------------------------ | :-------------------------- | :-------- |
| `backend-coverage-report` | Backend Test & Build      | `code/backend/coverage.xml` | 30 days   |
| `backend-image`           | Backend Test & Build      | `backend-image.tar.gz`      | 7 days    |
| `frontend-dist`           | Web-Frontend Test & Build | `web-frontend/dist/`        | 7 days    |

## Advisory Steps

These steps report problems without failing the pipeline (`continue-on-error: true`):

| Job                | Step                               |
| :----------------- | :--------------------------------- |
| Docs Validation    | External link check                |
| Scripts Validation | ShellCheck stricter style findings |

## Reproducing the Checks Locally

```bash
# Job 1: formatting (from the repository root)
pip install autoflake black==25.11.0
autoflake --remove-all-unused-imports --remove-unused-variables --recursive --check .
black . --check
npm install -g prettier prettier-plugin-solidity
prettier --plugin="$(npm root -g)/prettier-plugin-solidity/dist/index.js" \
  --check "**/*.{js,jsx,ts,tsx,json,html,css,md,sol,yml,yaml}"

# Job 2: backend tests (from code/backend)
pytest tests/ --tb=short --strict-markers --cov=.

# Job 3: web frontend (from web-frontend)
npm ci --legacy-peer-deps && CI=true npm test && npm run build

# Job 5: Terraform and Compose checks (from infrastructure)
(cd terraform && terraform fmt -check -recursive && terraform init -backend=false && terraform validate)
(cd docker && docker compose --env-file .env.example config --quiet)

# Job 6: shell scripts (from the repository root)
git ls-files -z '*.sh' | xargs -0 shellcheck --severity=warning
```
