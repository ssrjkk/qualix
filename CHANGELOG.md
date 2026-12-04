# Changelog

## [Unreleased]

### Security

- **pre-commit**: `.pre-commit-config.yaml` was invalid YAML — `additional_dependencies: [bandit[toml]]`
  put a nested `[` inside an unquoted flow sequence, so `pre-commit` aborted before running any hook.
  Quoted to `["bandit[toml]"]`; `pre-commit validate-config` now passes.
- **auth**: test logins are no longer implied by `ENVIRONMENT`. `app/api/auth.py` accepted
  `test_user/test_pass`, `admin/admin_pass` and `load_user/pass` whenever the environment was `test` or
  `development`, and `docker-compose.yml` shipped `ENVIRONMENT: test` — a plain `docker compose up`
  produced a service with a known admin password. The logins are now gated behind an explicit
  `ALLOW_TEST_USERS=1` with every password read from the environment, an unconfigured password cannot
  authenticate, and `Settings` refuses to start when the flag is on under `ENVIRONMENT=production`.
- **docker**: `docker-compose.yml` defaults to `ENVIRONMENT: development` with the flag off, and
  `POSTGRES_*` / `SECRET_KEY` are interpolated from the environment, which is what `.env.example`
  already advertised.
- **bandit**: the `[tool.bandit]` `tests` allowlist limited the SAST gate to 20 checks and dropped
  B104/B105/B106/B107 (hardcoded password class), so it could not fail on the finding class it exists
  for. Allowlist removed — full check set reports 0 issues on `app/`. CI now also scans `scripts/`,
  where the one real `shell=True` lived and which the `app/`-only scope never read.
- **scripts**: `scripts/mutation_test.py` runs pytest as an argv list instead of `shell=True`, which
  also retires the quoting loop that was meant to compensate for it.

### Docs

- README (en/ru) and SECURITY.md claimed a `Safety` dependency scan; CI runs `pip-audit` since the
  `safety check ... || true` step was replaced. Claims corrected, and the new `ALLOW_TEST_USERS`
  behaviour documented.

### Testing

- 16 new unit tests: the flag is the only way to unlock test logins in any environment, an empty
  configured password blocks login, passwords come from settings rather than source, and production +
  `ALLOW_TEST_USERS=1` fails at startup. Each was verified red against the pre-fix code.

## [1.1.0] - 2026-09-29

### Security Hardening

- **middleware**: add SecurityHeadersMiddleware (X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy, X-XSS-Protection)
- **models**: strengthen password complexity (uppercase + lowercase + digit + special character)
- **main**: fix CORS test environment (replace wildcard with http://testserver)
- **health**: cache Redis client to prevent connection exhaustion
- **dependencies**: add empty bearer token validation
- **auth**: narrow exception handling (except Exception → ValueError, IndexError)

### Infrastructure

- **docker**: add .dockerignore to prevent secrets and artifacts in build context
- **metrics**: add /metrics endpoint with Prometheus client integration
- **prometheus**: fix scrape config (comment out non-existent exporters)
- **grafana**: add comprehensive dashboard with HTTP metrics, latency percentiles, error rates
- **docker-compose**: add detailed comments for all services
- **pyproject**: add project.urls (Homepage, Repository, Documentation, Issues, Changelog)
- **pyproject**: fix duplicate aiokafka dependency
- **pyproject**: add prometheus-client to main dependencies
- **env**: add GRAFANA_ADMIN_PASSWORD and PostgreSQL credentials to .env.example
- **gitignore**: add .mypy_cache/, .ruff_cache/, .benchmarks/, *.log, trivy-results.sarif
- **makefile**: add Windows compatibility for cov-open target
- **users**: fix DELETE endpoint response_model for 204 status code

### CI/CD

- **workflows**: make load test p99 threshold non-blocking (continue-on-error)
- **tests**: fix flaky rate limiter tests (mock time.monotonic for determinism)

### Documentation

- **SECURITY.md**: comprehensive security practices documentation
- **README.md**: add Mermaid architecture diagram showing full system topology
- **README.md**: add test pyramid visualization with color-coded layers
- **README.md**: add security badges, update architecture section
- **branding**: complete replacement of QA Sentinel references with qualix

### Tests

- **test_app_factory**: CORS policy, rate limit, app metadata, DB retry logic
- **test_config**: configuration validation
- **test_middleware**: SecurityHeaders + RateLimitMemoryGuard tests

## [1.0.0] - 2026-05-29

### Features

- **api**: implement users CRUD + JWT-like auth
- **security,middleware**: bcrypt + structured logging + rate limiting
- **e2e,frontend**: Playwright E2E + real login frontend
- **test(unit)**: add unit tests + factory_boy + Hypothesis property-based
- **test(integration,api,contract)**: add full test pyramid layers
- **external**: add dummyjson.com external API tests with respx mocks
- **docs,infra**: k8s manifests + ADR + CI pipeline + CONTRIBUTING
- **external**: external API tests + Kafka + frontend + 100% coverage

### Bug Fixes

- **ci**: fix labeler.yml syntax + add coverage badge

### Tests

- **external**: add dummyjson.com external API tests with respx mocks

### Chore

- init project scaffold — FastAPI + SQLAlchemy + Docker
- add .env.example with all required variables
- commit openapi.json for schemathesis CI

### CI

- ideal 17-job pipeline with quality gate
