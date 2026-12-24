# QUALIX

QA-платформа для мониторинга деградации API и UI.

[English](README.md) | [Русский](README.ru.md)

**Сайт:** https://ssrjkk.github.io/qualix/

## Скриншоты

Сняты с опубликованного сайта в настоящем браузере (Chrome, 1440×900 и 390×844).

| Главная | Разделы |
| --- | --- |
| <img src="docs/screenshots/home.jpg" width="420" alt="Qualix — главная страница"> | <img src="docs/screenshots/content.jpg" width="420" alt="Qualix — разделы сайта"> |

<p align="center"><img src="docs/screenshots/mobile.jpg" width="320" alt="Qualix — мобильная версия"></p>

## Обзор

Qualix — FastAPI-приложение с полной тест-пирамидой: от unit-тестов до нагрузочного тестирования. Построен как эталонная реализация современных QA-практик.

**Стек:** Python 3.12, FastAPI, SQLAlchemy, pytest, Playwright, Locust, Docker, Kubernetes

**Проверки:**
- Unit, integration, API, contract, E2E и security-проверки
- Пороги покрытия контролируются в CI
- Lint, типы, SAST, Docker и staging smoke-тесты
- Security hardening описан в SECURITY.md

## Быстрый старт

```bash
# Клонировать и настроить
git clone git@github.com:ssrjkk/qualix.git
cd qualix
make setup

# Запустить тесты
make test

# Поднять инфраструктуру (опционально)
make up
```

`make setup` устанавливает зависимости, pre-commit хуки и браузеры Playwright. Docker не требуется для unit/integration/API тестов — SQLite и fakeredis обеспечивают локальную изоляцию.

## Варианты использования

### Для QA Engineers

**Изучение современного тестирования:**
- Полная тест-пирамида: unit → integration → API → contract → E2E → load
- Property-based тестирование с Hypothesis (500+ кейсов на валидатор)
- Playwright Page Object Model с AI-powered assertions
- Обнаружение performance регрессий с pytest-benchmark

**Переиспользование паттернов:**
- factory_boy для генерации тестовых данных
- time-machine для детерминированных time-dependent тестов
- fakeredis для тестирования Redis без Docker
- Flaky test tracker плагин (автоматически создаёт GitHub Issues)

### Для DevOps Engineers

**Паттерны деплоя:**
- Kubernetes манифесты с HPA, rolling updates, health probes
- Prometheus метрики + Grafana дашборды (предрасконфигурированные)
- Docker multi-stage build с Trivy security scanning
- Zero-downtime деплой (maxUnavailable=0)

**Инфраструктура:**
- `infra/k8s/` — deployment, service, HPA, secrets
- `infra/prometheus.yml` — scrape конфиги
- `infra/grafana/` — dashboard provisioning

### Для разработчиков

**Архитектура FastAPI:**
- Repository pattern с dependency injection
- Middleware стек: RequestID, logging, rate limiting, security headers
- HMAC-SHA256 аутентификация с constant-time verification
- bcrypt хеширование паролей (rounds=12, OWASP compliant)

**Качество кода:**
- mypy strict mode
- Pydantic валидация для всех моделей
- Decimal для денежных значений (без проблем с float precision)
- structlog для структурированного JSON логирования

### Для Security Researchers

**Defense in depth:**
- Custom HMAC-SHA256 токены с защитой от timing attacks
- Rate limiting: sliding window, 100 req/min per IP
- Security headers на каждом response (X-Frame-Options, CSP, etc.)
- CORS по окружениям (production: no origins allowed)

**Аудит:**
- Нет секретов в коде (только environment variables)
- Тестовые логины выключены по умолчанию: включать через `ALLOW_TEST_USERS=1` и пароли из env; при `ENVIRONMENT=production` приложение с включённым флагом не стартует
- Bandit SAST (app + scripts) + pip-audit dependency scanning в CI
- pre-commit хуки для обнаружения private keys
- См. [SECURITY.md](SECURITY.md) для полной политики

## Архитектура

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
        Kafka[Kafka<br/>брокер для интеграционного слоя]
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

**Брокер сообщений:** контейнер Kafka в `docker-compose.yml` — настоящий брокер, и в CI интеграционный слой пишет и читает из него. Ни один эндпоинт события не публикует: `app/kafka_client.py` не подключён к пути запроса, а `KafkaProducer.start()` при недоступном брокере деградирует в очередь внутри процесса — ветку юнит-тесты держат специально.

**Порядок выполнения middleware:**
1. RequestIDMiddleware — генерирует X-Request-ID для tracing
2. LoggingMiddleware — structlog JSON логирование с request контекстом
3. RateLimitMiddleware — sliding window, 100 req/min per IP
4. SecurityHeadersMiddleware — X-Frame-Options, X-Content-Type-Options, etc.
5. CORSMiddleware — origins по окружениям

**API endpoints:**
- `POST /api/v1/auth/login` — HMAC-SHA256 токен
- `GET/POST/PUT/DELETE /api/v1/users` — CRUD операции
- `GET /health` — liveness probe
- `GET /health/ready` — readiness probe (503, пока обязательная зависимость лежит)
- `GET /metrics` — Prometheus метрики

## Слои тестирования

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

| Слой | Инструменты | Что проверяется |
|------|-------------|-----------------|
| Unit | pytest, Hypothesis, time-machine, benchmark | Валидаторы, модели, auth |
| Integration | testcontainers, fakeredis, SQLite | Repository pattern, DB ops |
| API | httpx, factory_boy, schemathesis | CRUD, auth flows, OpenAPI fuzzing |
| Contract | JSON Schema | API контракты, security constraints |
| E2E | Playwright POM, AI assertions | Login flow, UI interactions |
| Load | Locust, Prometheus | Производительность, латентность |
| **Total** | **Все слои запускаются в CI** | **Покрытие измеряется в каждом прогоне** |

**Инструменты тестирования:**
- **factory_boy** — генерация тестовых данных с traits
- **Hypothesis** — property-based тестирование (500+ кейсов)
- **time-machine** — детерминированные time-dependent тесты
- **fakeredis** — тестирование Redis без Docker
- **pytest-benchmark** — обнаружение performance регрессий
- **Flaky tracker** — custom плагин для создания GitHub Issues

## Безопасность

**Аутентификация:**
- HMAC-SHA256 токены с constant-time verification
- bcrypt хеширование паролей (rounds=12)
- Строгая политика паролей: uppercase + lowercase + digit + special character
- Отклонение пустых токенов

**Сеть:**
- Security headers: X-Frame-Options, X-Content-Type-Options, Referrer-Policy, Permissions-Policy
- CORS по окружениям (production: no origins, dev: localhost only)
- Rate limiting: 100 req/min per IP, sliding window, bounded memory
- Rate limit headers на всех responses (X-RateLimit-Limit, X-RateLimit-Remaining, X-RateLimit-Reset)

**Инфраструктура:**
- Bandit SAST + pip-audit dependency scanning
- Trivy container scanning
- Dependabot weekly updates
- pre-commit хуки (bandit, detect-private-key)

Полная информация: [SECURITY.md](SECURITY.md)

## Мониторинг

Дашборды подняты только под профилем Compose и слушают исключительно `127.0.0.1`:

```bash
GRAFANA_ADMIN_PASSWORD=<свой-пароль> docker compose --profile monitoring up -d
```

```bash
# Prometheus метрики
curl http://localhost:8080/metrics

# Grafana дашборд (логин: admin + тот GRAFANA_ADMIN_PASSWORD, что экспортировали)
open http://localhost:3000

# Allure отчёты
open http://localhost:4040
```

**Grafana дашборды:**
- HTTP request rate по статусам
- Percentiles латентности (p50, p95, p99)
- Error rate (5xx)
- Версия приложения и окружение

## Документация

| Ресурс | Описание |
|--------|----------|
| [CONTRIBUTING.md](CONTRIBUTING.md) | Guidelines для контрибьюторов |
| [SECURITY.md](SECURITY.md) | Политика безопасности |
| [CHANGELOG.md](CHANGELOG.md) | История версий |
| [docs/adr/](docs/adr/) | Architecture Decision Records |

**ADR:**
- [Custom tokens vs JWT](docs/adr/001-custom-token-vs-jwt.md)
- [SQLite fallback для тестов](docs/adr/002-sqlite-fallback-for-tests.md)
- [bcrypt vs SHA-256](docs/adr/003-bcrypt-for-passwords.md)
- [fakeredis vs mocks](docs/adr/004-fakeredis-in-tests.md)
- [JSON Schema vs Pact](docs/adr/005-json-schema-contracts-vs-pact.md)
- [ADR](docs/adr/README.md)

## Команды

```bash
# Тесты
make test              # полный suite
make test-unit         # unit + coverage
make test-integration  # integration (fakeredis + SQLite)
make test-api          # API + schemathesis
make test-contract     # JSON Schema contracts
make test-e2e          # Playwright (требует make up)
make test-load         # Locust 30s smoke

# Coverage
make cov               # term + html + xml
make cov-open          # открыть html в браузере

# Качество
make lint              # ruff + mypy
make fmt               # авто-форматирование
make security-scan     # SAST + dependency scan

# CI
make ci                # lint + unit + integration + api + contract

# Окружение
make setup             # полная настройка (deps + pre-commit)
make install           # только зависимости
make pre-commit        # проверить все файлы

# Утилиты
make changelog         # обновить CHANGELOG из git-cliff
make schema            # регенерировать openapi.json
make clean             # удалить артефакты
```

## CI/CD

17-job GitHub Actions pipeline:

```
lint → unit (+codecov) → integration → api → contract → e2e → allure →
coverage-badge → docker → staging → load → release
```

- Контроль покрытия: branch coverage включён; в CI джобы unit и API падают ниже `--cov-fail-under=60` (оба входят в quality gate), а сводный badge-прогон — он запускается на `main` после гейта — ниже `95`. Локально `pyproject.toml` и `make test-unit` используют `fail_under=80`
- Бенчмарки: ошибки самих pytest-бенчмарков блокируют CI; превышение порога времени 150% отображается в сводке задачи (это не блокирующий гейт). История хранится в обновляемом кеше Actions, записываемом только на `main`; PR сравнивают результаты, но не обновляют историю. При отсутствии кеша сравнения нет; исходный результат сохраняется как артефакт на 90 дней.
- Zero-downtime deploy: k8s RollingUpdate, maxUnavailable=0
- HPA: автомасштабирование по CPU/memory (min=2, max=10)
- Dependabot: weekly updates для pip, Docker, GitHub Actions

## Структура проекта

```
qualix/
├── app/                          # FastAPI приложение
│   ├── api/                      # Routes: auth, users, health, metrics
│   ├── models/                   # SQLAlchemy ORM + Pydantic schemas
│   ├── repositories/             # Data access layer
│   ├── services/                 # Business logic validators
│   ├── middleware.py             # RequestID, Logging, RateLimit, Security
│   ├── security.py               # bcrypt password hashing
│   ├── logging_config.py         # structlog конфигурация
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

## Контрибьюция

1. Форкните репозиторий
2. Создайте feature branch (`git checkout -b feature/amazing`)
3. Запустите тесты (`make ci`)
4. Закоммитьте изменения (`git commit -m 'feat: add amazing feature'`)
5. Запушьте (`git push origin feature/amazing`)
6. Откройте Pull Request

См. [CONTRIBUTING.md](CONTRIBUTING.md) для деталей.

## Лицензия

MIT © [ssrjkk](https://github.com/ssrjkk)

---

**Автор:** Сергей Ситников · QA Automation Engineer · [Telegram](https://t.me/ssrjkk)

## Установка

```bash
git clone https://github.com/ssrjkk/qualix.git
cd qualix
pip install -r requirements.txt
```

## Использование

```bash
python main.py
```
