# Flowlet Documentation

Flowlet is a comprehensive, cloud-agnostic embedded finance platform that enables businesses to seamlessly integrate financial services into their core products. Built on a robust microservices architecture, Flowlet offers digital wallets, payment processing, card issuance, KYC/AML compliance, and ledger management.

## Quick Start

Get started with Flowlet in three simple steps:

1. **Clone and Setup**: `git clone https://github.com/quantsingularity/Flowlet && cd Flowlet && make setup`
2. **Configure Environment**: Copy `backend/.env.example` to `backend/.env` and update with your credentials
3. **Run with Docker**: `make docker-dev` to start the development environment

## 📚 Table of Contents

| Document                                                                    | Description                                                                                  |
| --------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| [Installation Guide](INSTALLATION.md)                                       | Complete installation instructions for different platforms and environments                  |
| [Usage Guide](USAGE.md)                                                     | Common usage patterns, CLI commands, and library integration                                 |
| [API Reference](API.md)                                                     | Comprehensive REST API documentation with endpoints and examples                             |
| [CLI Reference](CLI.md)                                                     | Command-line interface documentation with all available commands                             |
| [Configuration Guide](CONFIGURATION.md)                                     | Environment variables, config files, and feature flags                                       |
| [Feature Matrix](FEATURE_MATRIX.md)                                         | Complete list of features, modules, and capabilities                                         |
| [ML Model Performance](ML_MODEL_PERFORMANCE.md)                             | AUC-ROC, precision/recall, confusion matrices, walk-forward validation and fairness analysis |
| [Architecture Overview](ARCHITECTURE.md)                                    | System design, components, and infrastructure patterns                                       |
| [Examples](examples/)                                                       | Working code examples demonstrating key features                                             |
| [Contributing Guide](CONTRIBUTING.md)                                       | How to contribute, code style, and development workflow                                      |
| [Troubleshooting](TROUBLESHOOTING.md)                                       | Common issues, solutions, and debugging tips                                                 |
| [Implementation Status](IMPLEMENTATION_STATUS.md)                           | What is built, simulated, or planned                                                         |
| [Technical Decisions](TECHNICAL_DECISIONS.md)                               | Why the main design choices were made                                                        |
| [Security Requirements](SECURITY_REQUIREMENTS.md)                           | Security controls the platform must meet                                                     |
| [Release Checklist](RELEASE_CHECKLIST.md)                                   | Checks to complete before a release                                                          |
| [Flowlet 2.0 Roadmap](ROADMAP_2.0.md)                                       | What comes after Release 1                                                                   |
| [Example: Basic Wallet Operations](examples/basic-wallet-operations.md)     | Create a user account and a wallet, then use it                                              |
| [Example: Payment Processing Flow](examples/payment-processing-flow.md)     | A peer-to-peer payment between two users                                                     |
| [Example: KYC Verification Workflow](examples/kyc-verification-workflow.md) | Verifying a user's identity                                                                  |

## Core Features

- **💰 Digital Wallet Management**: Multi-currency wallets with real-time balance tracking
- **💳 Payment Processing**: Support for Stripe, ACH, bank transfers, and card payments
- **💳 Card Issuance**: Virtual and physical card creation with advanced controls
- **⚖️ KYC/AML Compliance**: Identity verification, sanctions screening, and regulatory reporting
- **📊 Ledger & Accounting**: Double-entry bookkeeping with comprehensive audit trails
- **🧠 AI-Powered Features**: Fraud detection, risk assessment, and transaction intelligence
- **🔒 Bank-Grade Security**: End-to-end encryption, tokenization, and PCI-DSS compliance
- **🌐 Developer Portal**: Comprehensive API gateway with rate limiting and authentication

## Technology Stack

- **Backend**: Python 3.11+, Flask, SQLAlchemy, PostgreSQL/SQLite
- **Frontend**: React 18+, TypeScript, Redux Toolkit, Vite
- **Infrastructure**: Docker, Kubernetes, Terraform, Ansible
- **AI/ML**: OpenAI GPT, scikit-learn, custom fraud detection models
- **Integrations**: Stripe, Plaid, Twilio

## License

Flowlet is released under the MIT License. See [LICENSE](../LICENSE) for details.
