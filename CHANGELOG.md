# Changelog

## [Unreleased]

_Nothing is waiting here: the readiness fix and the CI/docs work below shipped as [1.5.1]._

## [1.5.1] - 2026-12-04

The released `v1.5.0` tag (`5ed7eba4e1df`) predates the `/health/ready` fix — that build still answers
200 with `status: "down"` while `infra/k8s/deployment.yaml` uses the path as its `readinessProbe`, and
it reports itself as `1.5.0` exactly like the fixed code does. 1.5.1 exists so the behaviour has a
number of its own: `app/__init__.py::__version__`, `pyproject.toml` and the `qualix` entry of
`uv.lock` move together, `test_version_matches_pyproject` pins the constant against `pyproject.toml`,
and every CI job runs `uv sync --locked`, which refuses a lockfile that drifted from it.

### Fixed

- **health**: `/health/ready` answered HTTP 200 while reporting `status: "down"`. The path is the
  `readinessProbe` in `infra/k8s/deployment.yaml`, and kubelet treats 200-399 as success — so a pod
  whose database refuses connections stayed in the Service endpoint and kept receiving traffic.
  A down dependency now answers 503. Redis alone still degrades to 200: the cache and the rate
  limiter fall back in-process, and removing the pod from rotation is not the response to that.
  The code is declared for the route in the OpenAPI schema, and both READMEs state it.
  4 new tests in `TestReadinessProbeFailureModes`; each was verified red against the old handler —
  deleting the `response.status_code = 503` branch fails 3 of them, deleting
  `responses={503: …}` from the decorator fails the schema test.

### Testing

- **CI перестал засчитывать пропущенный тест как пройденный.** `TestRealKafka` пропускался в каждом
  прогоне с момента написания: у job были сервисы Postgres и Redis, брокера не было, а
  `skipif(not KAFKA_UP)` (TCP-проба `127.0.0.1:9092`) молча соглашался. В прогоне `47387535323` это
  `junit-integration.xml`: `tests=32 skipped=1`, `test_real_kafka_produce_consume`. Теперь
  integration-джоб поднимает `confluentinc/cp-kafka:7.7.0` в KRaft-режиме — тот же образ и роли, что
  в `docker-compose.yml`, только advertised listener на `localhost`, потому что раннер стучится в
  проброшенный порт, — и новым шагом `Fail on silently skipped tests` job падает, если в junit слоя
  есть хоть один `<skipped>` (`scripts/check_no_skips.py`). Гейт проверен на настоящих артефактах:
  красный на junit этого же прогона с его пропуском (exit 1, печатает имя теста и причину), красный на
  чистом `junit-unit.xml` с одним вручную внедрённым `<skipped>`, зелёный на том же
  `junit-unit.xml` как есть (0 пропусков) и красный на отсутствующем файле.
- **Внешний слой получил живой вариант прогона.** `tests/external/` честно назван respx-моками, но
  флаг `--live-api`, который обещают докстринг, цель `make test-external-live` и маркер `live_api` в
  `pyproject.toml`, в CI не запускался никогда: наш клиент никто не проверял на настоящем ответе
  dummyjson.com. Новый джоб `External API Tests (live dummyjson.com)` гоняет
  `pytest tests/external/ --live-api` по расписанию и по `workflow_dispatch` с `run_live_api=true`,
  с тем же гейтом против пропусков. В `needs` у `quality-gate` он не добавлен — по той же причине,
  по какой там нет load-тестов: на PR-прогоне он skipped, а гейт читает skipped как не-success.

### Docs

- Оба README рисовали ребро `Users -.->|Events| Kafka`. Его в коде нет: `app/kafka_client.py` не
  импортируется ни одним модулем приложения (проверено grep'ом по `app/`), и ни один эндпоинт
  события не публикует. Ребро убрано, коробка подписана как брокер интеграционного слоя, а рядом
  появился честный абзац про то, как обстоят дела на самом деле: брокер в compose настоящий, CI
  пишет и читает из него, но `KafkaProducer.start()` при недоступном брокере деградирует в
  внутрипроцессную очередь — и эту ветку специально держат юнит-тесты.
- `docs/index.html`, the GitHub Pages landing, refreshed to CI run `47394335248` — the first `main`
  run after #22: 510 tests (unit 319, integration 32, API 81, contracts 11, external 52, e2e 15 —
  из junit-артефактов этого же прогона) и 98.69 % line+branch coverage (тот же прогон, badge-джоб:
  `Required test coverage of 95% reached. Total coverage: 98.69%`). Строка «интеграция 32
  (1 пропускается») убрана: с #22 в этом слое `tests=32 skipped=0`, и вместо неё сказано, что слой
  крутится на живых Postgres, Redis и Kafka. Длительность в терминале взята из `junit-unit.xml`
  этого прогона (`time="63.457"` → `319 passed in 63.46s`), id прогона в подписях — тот же.
- Оба README утверждали «Coverage enforcement: `fail_under=80`». Это не тот номер, который проверяет
  CI: `pyproject.toml` действительно содержит `fail_under = 80`, и `make test-unit` передаёт
  `--cov-fail-under=80`, но в `.github/workflows/ci.yml` стоят `--cov-fail-under=60` (джобы unit и API,
  оба входят в `quality-gate.needs`) и `--cov-fail-under=95` (сводный `coverage-badge`, у которого
  `if: needs.quality-gate.result == 'success' && github.ref == 'refs/heads/main'` — на PR он не
  запускается вовсе). Строка переписана так, как считает гейт; ветвление подтверждено логом прогона
  `47398196093` — «Required test coverage of 60% reached. Total coverage: 78.73%» в шаге unit и
  «Required test coverage of 95% reached. Total coverage: 98.69%» в шаге badge.

## [1.5.0] - 2026-12-04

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
- **docker**: no service listens on `0.0.0.0` any more — `app`, `allure`, `prometheus` and `grafana`
  publish on `127.0.0.1` only. The three dashboards moved behind a `monitoring` Compose profile, so a
  plain `docker compose up` starts the app and its dependencies instead of a Grafana with the default
  password. The obsolete `version: "3.9"` key is gone (Compose v2 prints
  «the attribute `version` is obsolete»). `.env.example` no longer ships `changeme` as the example
  password. `make up` / `make down` pass `--profile monitoring`, and README (en/ru) documents the
  profile and the loopback binding.
- **ci**: the `Lint · Types · SAST` job now runs `pre-commit validate-config` and
  `pre-commit run --all-files` (pre-commit pinned to 4.6.2). Nothing in CI ever parsed
  `.pre-commit-config.yaml`, which is exactly why the invalid YAML above stayed invisible: the hooks
  were duplicated by hand-written ruff/mypy/bandit steps, so the config could rot without a single
  red check.
- **nightly**: the Locust step lost `continue-on-error`. A run with failing requests produced a
  report and a green job — the case the step exists to catch. The failure now reaches
  «Notify on failure». The `Live API tests` step keeps its `continue-on-error`: it hits the real
  dummyjson.com, and the reason is stated in the workflow.
- **tests**: `tests/unit/test_models.py` used a real personal address as fixture data; it is
  `qa_user@example.com` now. `SECURITY.md` and `pyproject.toml` keep the maintainer contact on
  purpose — that one is a published contact, not test data.

### Fixed

- **version**: `1.0.0` was written in four places (`app/main.py`, `app/api/health.py`,
  `infra/k8s/deployment.yaml`, `pyproject.toml`) with no gate keeping them together. The value now
  lives in `app/__init__.py::__version__`; the OpenAPI metadata and `/health/ready` read it, the k8s
  `version` label is dropped (image tag is `:latest`, nothing selects on it), and
  `test_version_matches_pyproject` fails if `pyproject.toml` drifts from the constant.
  The number itself is now declared per release rather than per file: 1.5.0 sets
  `app/__init__.py::__version__` and `pyproject.toml` together, and the drift test is what keeps them
  together afterwards. The older `[1.1.0] - 2026-09-29` and `[1.0.0] - 2026-05-29` sections stay as
  history; the repository had no tags and no releases before this version was cut.

### Docs

- README (en/ru) and SECURITY.md claimed a `Safety` dependency scan; CI runs `pip-audit` since the
  `safety check ... || true` step was replaced. Claims corrected, and the new `ALLOW_TEST_USERS`
  behaviour documented.
- `docs/index.html`, the GitHub Pages landing, carried the counters of an older run. Refreshed to
  CI run `47370971082` — the first run after the version-drift test landed: 506 tests (unit 319,
  integration 32 with one skip, API 77, contracts 11, external 52, e2e 15, all from that run's junit
  artifacts) and 98.68 % line+branch coverage, the value the run itself prints
  (`Required test coverage of 95% reached. Total coverage: 98.68%`). The provenance id in the copy and
  the unit-layer terminal point at the same run, and the terminal's per-file percentages are the
  cumulative counts of that run's junit order.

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
