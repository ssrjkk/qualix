# QUALIX







QA automation platform for API and UI monitoring.

[English](README.md) | [Русский](README.ru.md)

**Site:** https://ssrjkk.github.io/qualix/

## Screenshots

Captured from the published site in a real browser (Chrome, 1440×900 and 390×844).

| Home | Sections |
| --- | --- |
| <img src="docs/screenshots/home.jpg" width="420" alt="Qualix — landing page"> | <img src="docs/screenshots/content.jpg" width="420" alt="Qualix — site sections"> |

<p align="center"><img src="docs/screenshots/mobile.jpg" width="320" alt="Qualix — mobile view"></p>

## Overview

Qualix is a FastAPI application with a complete test pyramid — from unit tests to load testing. Built as a reference implementation for modern QA practices.

**Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest, Playwright, Locust, Docker, Kubernetes

**Checks:**
- Unit, integration, API, contract, E2E and security checks
- Coverage thresholds enforced in CI
- Lint, type checks, SAST, Docker and staging smoke tests
- Security hardening documented in SECURITY.md

## Quick Start

```bash
# Clone and setup
git clone git@github.com:ssrjkk/qualix.git
cd qualix
make setup

# Run tests
make test

# Start infrastructure (optional)
make up
```

`make setup` installs dependencies, pre-commit hooks, and Playwright browsers. No Docker required for unit/integration/API tests — SQLite and fakeredis provide local isolation.

## Use Cases

### QA Engineers

**Learn modern testing:**
- Full test pyramid: unit → integration → API → contract → E2E → load
- Property-based testing with Hypothesis (500+ cases per validator)
- Playwright Page Object Model with AI-powered assertions
- Performance regression detection with pytest-benchmark

**Reuse patterns:**
- factory_boy for test data generation
- time-machine for deterministic time-dependent tests
- fakeredis for Redis testing without Docker
- Flaky test tracker plugin (auto-creates GitHub Issues)

### DevOps Engineers

**Deployment patterns:**
- Kubernetes manifests with HPA, rolling updates, health probes
- Prometheus metrics + Grafana dashboards (pre-configured)
- Docker multi-stage build with Trivy security scanning
- Zero-downtime deployments (maxUnavailable=0)

**Infrastructure:**
- `infra/k8s/` — deployment, service, HPA, secrets
- `infra/prometheus.yml` — scrape configs
- `infra/grafana/` — dashboard provisioning

### Developers

**FastAPI architecture:**
- Repository pattern with dependency injection
- Middleware stack: RequestID, logging, rate limiting, security headers
- HMAC-SHA256 authentication with constant-time verification
- bcrypt password hashing (rounds=12, OWASP compliant)

**Code quality:**
- mypy strict mode
- Pydantic validation for all models
- Decimal for monetary values (no float precision issues)
- structlog for structured JSON logging

### Security Researchers

**Defense in depth:**
- Custom HMAC-SHA256 tokens with timing attack protection
- Rate limiting: sliding window, 100 req/min per IP
- Security headers on every response (X-Frame-Options, CSP, etc.)
- CORS per environment (production: no origins allowed)

**Audit:**
- No secrets in code (environment variables only)
- Test-only logins are off by default: enable with `ALLOW_TEST_USERS=1` and passwords from env; the app refuses to start with them enabled under `ENVIRONMENT=production`
- Bandit SAST (app + scripts) + pip-audit dependency scanning in CI
- pre-commit hooks for private key detection
- See [SECURITY.md](SECURITY.md) for full policy

## Architecture

```mermaid
graph TB
    subgraph "Client Layer"
        Browser[Browser / Playwright]
        Locust[Locust Load Generator]
    end

    subgraph "FastAPI Application"
        subgraph "Middleware Stack"
            ReqID[RequestID]
            Log[Logging]
            Rate[Rate Limit]
            Sec[Security Headers]
            CORS[CORS]
        end

        subgraph "API Layer"
            Auth[Auth<br/>HMAC-SHA256]
            Users[Users<br/>CRUD]
            Health[Health<br/>Liveness + Readiness]
            Metrics[Metrics<br/>Prometheus]
        end

        subgraph "Business Logic"
            Validators[Validators]
            Security[Security<br/>bcrypt]
        end

        subgraph "Data Layer"
            Repo[User Repository]
            Models[Pydantic Schemas]
            ORM[SQLAlchemy ORM]
        end
    end

    subgraph "Infrastructure"
        PG[(PostgreSQL 16)]
        Redis[(Redis 7)]
        Kafka[Kafka<br/>broker for the integration layer]
    end

    subgraph "Monitoring"
        Prometheus[Prometheus]
        Grafana[Grafana]
        Allure[Allure Reports]
    end

    Browser -->|HTTP| ReqID
    Locust -->|Load| ReqID
    ReqID --> Log --> Rate --> Sec --> CORS
    CORS --> Auth & Users & Health & Metrics
    Auth --> Security --> Repo
    Users --> Validators --> Repo
    Repo --> ORM
    ORM --> PG
    Auth -.->|Cache| Redis
    Metrics -->|/metrics| Prometheus
    Prometheus --> Grafana
    Browser -.->|E2E| Allure
```

**Message broker:** the Kafka container in `docker-compose.yml` is a real broker, and CI's
integration layer produces and consumes against it. No endpoint publishes events:
`app/kafka_client.py` is not wired into the request path, and `KafkaProducer.start()` degrades to an
in-process queue when the broker is unreachable — a branch the unit tests pin on purpose.

**Middleware execution order:**
1. RequestIDMiddleware — generates X-Request-ID for tracing
2. LoggingMiddleware — structlog JSON logging with request context
3. RateLimitMiddleware — sliding window, 100 req/min per IP
4. SecurityHeadersMiddleware — X-Frame-Options, X-Content-Type-Options, etc.
5. CORSMiddleware — per-environment origins

**API endpoints:**
- `POST /api/v1/auth/login` — HMAC-SHA256 token
- `GET/POST/PUT/DELETE /api/v1/users` — CRUD operations
- `GET /health` — liveness probe
- `GET /health/ready` — readiness probe (503 while a required dependency is down)
- `GET /metrics` — Prometheus metrics

## Test Layers

```mermaid
graph TB
    subgraph "Test Pyramid"
        Load[Load<br/>Locust]
        E2E[E2E<br/>Playwright]
        API[API<br/>httpx · schemathesis]
        Contract[Contract<br/>JSON Schema]
        Integration[Integration<br/>testcontainers]
        Unit[Unit<br/>Hypothesis]
    end

    Load --> E2E --> API --> Contract --> Integration --> Unit

    style Unit fill:#4CAF50,color:#fff
    style Integration fill:#8BC34A,color:#fff
    style Contract fill:#CDDC39,color:#000
    style API fill:#FFC107,color:#000
    style E2E fill:#FF9800,color:#fff
    style Load fill:#F44336,color:#fff
```

| Layer | Tools | What it checks |
|-------|-------|----------------|
| Unit | pytest, Hypothesis, time-machine, benchmark | Validators, models, auth |
| Integration | testcontainers, fakeredis, SQLite | Repository pattern, DB ops |
| API | httpx, factory_boy, schemathesis | CRUD, auth flows, OpenAPI fuzzing |
| Contract | JSON Schema | API contracts, security constraints |
| E2E | Playwright POM, AI assertions | Login flow, UI interactions |
| Load | Locust, Prometheus | Performance, latency, throughput |
| **Total** | **All layers run in CI** | **Coverage is measured per run** |

**Testing tools:**
- **factory_boy** — test data generation with traits
- **Hypothesis** — property-based testing (500+ cases)
- **time-machine** — deterministic time-dependent tests
- **fakeredis** — Redis testing without Docker
- **pytest-benchmark** — performance regression detection
- **Flaky tracker** — custom plugin for GitHub Issue creation

## Security

**Authentication:**
- HMAC-SHA256 tokens with constant-time verification
- bcrypt password hashing (rounds=12)
- Strict password policy: uppercase + lowercase + digit + special character
- Empty token rejection

**Network:**
- Security headers: X-Frame-Options, X-Content-Type-Options, Referrer-Policy, Permissions-Policy
- CORS per environment (production: no origins, dev: localhost only)
- Rate limiting: 100 req/min per IP, sliding window, bounded memory
- Rate limit headers on all responses (X-RateLimit-Limit, X-RateLimit-Remaining, X-RateLimit-Reset)

**Infrastructure:**
- Bandit SAST + pip-audit dependency scanning
- Trivy container scanning
- Dependabot weekly updates
- pre-commit hooks (bandit, detect-private-key)

Full details: [SECURITY.md](SECURITY.md)

## Monitoring

Dashboards live behind a Compose profile and bind to `127.0.0.1` only:

```bash
GRAFANA_ADMIN_PASSWORD=<your-password> docker compose --profile monitoring up -d
```

```bash
# Prometheus metrics
curl http://localhost:8080/metrics

# Grafana dashboard (login: admin + the GRAFANA_ADMIN_PASSWORD you exported)
open http://localhost:3000

# Allure reports
open http://localhost:4040
```

**Grafana dashboards:**
- HTTP request rate by status
- Latency percentiles (p50, p95, p99)
- Error rate (5xx)
- Application version and environment

## Documentation

| Resource | Description |
|----------|-------------|
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution guidelines |
| [SECURITY.md](SECURITY.md) | Security policy |
| [CHANGELOG.md](CHANGELOG.md) | Version history |
| [docs/adr/](docs/adr/) | Architecture Decision Records |

**ADR highlights:**
- [Custom tokens vs JWT](docs/adr/001-custom-token-vs-jwt.md)
- [SQLite fallback for tests](docs/adr/002-sqlite-fallback-for-tests.md)
- [bcrypt vs SHA-256](docs/adr/003-bcrypt-for-passwords.md)
- [fakeredis vs mocks](docs/adr/004-fakeredis-in-tests.md)
- [JSON Schema vs Pact](docs/adr/005-json-schema-contracts-vs-pact.md)
- [ADR](docs/adr/README.md)

## Commands

```bash
# Tests
make test              # full suite
make test-unit         # unit + coverage
make test-integration  # integration (fakeredis + SQLite)
make test-api          # API + schemathesis
make test-contract     # JSON Schema contracts
make test-e2e          # Playwright (requires make up)
make test-load         # Locust 30s smoke

# Coverage
make cov               # term + html + xml
make cov-open          # open html in browser

# Quality
make lint              # ruff + mypy
make fmt               # auto-formatting
make security-scan     # SAST + dependency scan

# CI
make ci                # lint + unit + integration + api + contract

# Dev environment
make setup             # full setup (deps + pre-commit)
make install           # dependencies only
make pre-commit        # check all files

# Utilities
make changelog         # update CHANGELOG from git-cliff
make schema            # regenerate openapi.json
make clean             # remove artifacts
```

## CI/CD

17-job GitHub Actions pipeline:

```
lint → unit (+codecov) → integration → api → contract → e2e → allure →
coverage-badge → docker → staging → load → release
```

- Coverage enforcement: branch coverage on; CI fails the unit and API jobs below `--cov-fail-under=60` (both feed the quality gate), and the combined badge run — which executes on `main` after the gate — below `95`. Locally `pyproject.toml` and `make test-unit` use `fail_under=80`
- Benchmarks: actual pytest benchmark failures block CI; timing regressions beyond the 150% threshold are reported in the job summary (not a hard gate). History lives in a rolling Actions cache written only on `main`; PRs may compare but do not update it. Cache misses have no comparison; each raw result is retained as an artifact for 90 days.
- Zero-downtime deploy: k8s RollingUpdate, maxUnavailable=0
- HPA: autoscaling by CPU/memory (min=2, max=10)
- Dependabot: weekly updates for pip, Docker, GitHub Actions

## Project Structure

```
qualix/
├── app/                          # FastAPI application
│   ├── api/                      # Routes: auth, users, health, metrics
│   ├── models/                   # SQLAlchemy ORM + Pydantic schemas
│   ├── repositories/             # Data access layer
│   ├── services/                 # Business logic validators
│   ├── middleware.py             # RequestID, Logging, RateLimit, Security
│   ├── security.py               # bcrypt password hashing
│   ├── logging_config.py         # structlog configuration
│   ├── dependencies.py           # FastAPI dependency injection
│   └── config.py                 # pydantic-settings
│
├── tests/
│   ├── unit/                     # Hypothesis, time-machine
│   ├── integration/              # testcontainers, fakeredis
│   ├── api/                      # httpx, schemathesis
│   ├── contract/                 # JSON Schema
│   ├── e2e/                      # Playwright POM
│   ├── load/                     # Locust + Prometheus
│   └── plugins/                  # Flaky tracker
│
├── infra/
│   ├── k8s/                      # Kubernetes manifests
│   ├── prometheus.yml            # Scrape configs
│   └── grafana/                  # Dashboard provisioning
│
├── docs/adr/                     # Architecture Decision Records
├── .github/workflows/ci.yml      # 17-job pipeline
├── docker-compose.yml            # 7 services
├── Makefile                      # 20+ commands
└── pyproject.toml                # Dependencies + tool configs
```

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing`)
3. Run tests (`make ci`)
4. Commit changes (`git commit -m 'feat: add amazing feature'`)
5. Push (`git push origin feature/amazing`)
6. Open a Pull Request

See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

## License

MIT © [ssrjkk](https://github.com/ssrjkk)

---

**Author:** Sergey Sitnikov · Full-stack Engineer · [Telegram](https://t.me/ssrjkk)


## Installation

```bash
git clone https://github.com/ssrjkk/qualix.git
cd qualix
pip install -r requirements.txt
```

## Usage

```bash
python main.py
```

---

**SSRJKK** — [GitHub](https://github.com/ssrjkk) · [Telegram](https://t.me/ssrjkk) · [Projects hub](https://ssrjkk.github.io/) · [Bot catalogue](https://t.me/ssrjkk_bot)
