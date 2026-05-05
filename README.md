# DriftCoach2v

Backend foundation for the Drift Coach mobile app.

## Planning status

Roadmap and detailed specs (post-session analyzer, authz, blob manifest, judging rubric alignment with pro **line / angle / style / speed** dimensions, golden validation) live in the **Cursor plan**: *Post-Session Analyzer MVP*.

## Service Flow Diagram

```mermaid
flowchart LR
  mobileClient[MobileClient]
  adminBrowser[AdminBrowser]
  swaggerUi[SwaggerUI]

  subgraph apiLayer [FastAPIApp]
    authApi[AuthAPI]
    ingestApi[IngestAPI]
    reviewApi[ReviewAPI]
    garageApi[GarageAPI]
    opsApi[OpsAPI]
    adminApi[AdminAPI]
    rbacDeps[RBACDependencies]
  end

  subgraph authLayer [AuthServices]
    jwtService[JWTService]
    refreshService[RefreshTokenService]
    actionTokenService[ActionTokenService]
    passwordHashService[PasswordHashService]
  end

  subgraph asyncLayer [AsyncProcessing]
    celeryWorker[CeleryWorker]
    analysisPipeline[AnalysisPipeline]
    qualityService[QualityService]
    eventsService[EventDetectionService]
    featuresService[FeatureExtractionService]
    aiService[AIAnalysisService]
  end

  subgraph dataLayer [PersistenceAndInfra]
    sqlRepo[SQLRepository]
    postgresDb[PostgreSQLTimescaleDB]
    redisBroker[RedisBroker]
    metricsStore[PrometheusMetrics]
  end

  mobileClient --> authApi
  mobileClient --> ingestApi
  mobileClient --> reviewApi
  mobileClient --> garageApi

  adminBrowser --> adminApi
  swaggerUi --> authApi
  swaggerUi --> ingestApi
  swaggerUi --> reviewApi
  swaggerUi --> garageApi
  swaggerUi --> opsApi
  swaggerUi --> adminApi

  authApi --> rbacDeps
  ingestApi --> rbacDeps
  reviewApi --> rbacDeps
  garageApi --> rbacDeps
  opsApi --> rbacDeps
  adminApi --> rbacDeps

  authApi --> jwtService
  authApi --> refreshService
  authApi --> actionTokenService
  authApi --> passwordHashService

  authApi --> sqlRepo
  ingestApi --> sqlRepo
  reviewApi --> sqlRepo
  garageApi --> sqlRepo
  opsApi --> sqlRepo
  adminApi --> sqlRepo
  sqlRepo --> postgresDb

  ingestApi --> redisBroker
  redisBroker --> celeryWorker
  celeryWorker --> analysisPipeline
  analysisPipeline --> qualityService
  analysisPipeline --> eventsService
  analysisPipeline --> featuresService
  analysisPipeline --> aiService
  analysisPipeline --> sqlRepo

  opsApi --> metricsStore
```

## What is implemented

- Canonical telemetry, event, feature, and coaching contracts in `app/models/contracts.py`.
- Session lifecycle and garage domain models in `app/models/domain.py`.
- Idempotent telemetry chunk ingest (`session_id + chunk_id`) with calibration support in `app/api/routes_ingest.py`.
- Deterministic quality scoring, event detection, and feature extraction services in `app/services/`.
- Async-style analysis pipeline (quality -> events -> features -> AI output) in `app/workers/tasks.py`.
- AI output schema validation + retry wrapper in `app/services/ai.py` and `app/services/retry.py`.
- Garage APIs for car profiles, setup presets, maintenance logs, and basic performance insights in `app/api/routes_garage.py`.
- SQLAlchemy persistence layer for sessions, telemetry, events, features, coaching, garage, and dead letters in `app/db/` and `app/storage/repository.py`.
- Celery + Redis async analysis queue in `app/workers/celery_app.py` and `app/workers/tasks.py`.
- Auth system with JWT, account tiers (`freemium`, `paid`, `admin`), and role checks in `app/api/routes_auth.py` + `app/api/deps.py`.
- Refresh token rotation + revocation support.
- Email verification and password reset flows via tokenized endpoints.
- Fine-grained permission matrix (RBAC policy map) enforced per route in `app/api/deps.py`.
- Admin APIs + lightweight web admin panel in `app/api/routes_admin.py`.
- Post-session analysis lifecycle with immutable raw manifests and explicit analysis runs:
  - upload finalization: `/api/v1/ingest/sessions/finalize-upload`
  - queue analysis: `/api/v1/ingest/sessions/finish`
  - list analyses: `/api/v1/review/sessions/{session_id}/analyses`
  - analysis status/result: `/api/v1/review/analysis/{analysis_id}`
- Map lifecycle endpoints (draft/promote/archive/list) in `app/api/routes_admin.py`.
- OpenTelemetry spans in worker pipeline and basic golden fixture test in `tests/`.
- Reliability and observability endpoints in `app/api/routes_ops.py`:
  - health: `/api/v1/ops/health`
  - SLO targets: `/api/v1/ops/slo`
  - Prometheus metrics: `/api/v1/ops/metrics`

## Run locally

1. Install dependencies:
   - `pip install -e .`
2. Set environment variables:
   - Copy `.env.example` and adjust values for your environment.
   - Required baseline:
     - `DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/driftcoach`
     - `REDIS_URL=redis://localhost:6379/0`
     - `JWT_SECRET=<strong-secret>`
3. Run migrations:
   - `python -m alembic upgrade head`
4. Start Celery worker:
   - `celery -A app.workers.celery_app.celery_app worker --loglevel=info`
5. Start API:
   - `uvicorn app.main:app --reload`
6. Open docs:
   - `http://127.0.0.1:8000/docs`
7. Open admin panel:
   - `http://127.0.0.1:8000/api/v1/admin/panel`

## Run with Docker Compose

- Build and start:
  - `docker compose up --build`
- API: `http://127.0.0.1:8000`
- Includes: `api + worker + postgres + redis`
- Migrations run automatically in API container startup command.

## Render deployment

- Render blueprint file: `render.yaml`
- Services included:
  - `driftcoach-api` (web service)
  - `driftcoach-worker` (Celery worker)
  - managed PostgreSQL + Redis
- Health endpoint:
  - `/api/v1/ops/health`
- Pre-deploy migration command:
  - `python -m alembic upgrade head`
- Production safety requirements:
  - `APP_ENV=production`
  - `MOBILE_ALLOW_UNAUTHENTICATED=false`
  - `AUTH_EXPOSE_ACTION_TOKENS=false`
  - Strong `JWT_SECRET`

## Authentication modes

- Dashboard/admin APIs:
  - JWT bearer via `/api/v1/auth/login`
- Mobile endpoints:
  - Bearer JWT or `X-App-Api-Key`
  - Optional unauthenticated development-only mode via `MOBILE_ALLOW_UNAUTHENTICATED=true`
- Hardware ingest endpoints:
  - `X-Device-Api-Key` and configured `HARDWARE_INGEST_USER_ID`

## App parity matrix

- Cloud mobile analysis:
  - `POST /api/v1/mobile/analyze`
  - Stable response keys: `score` + `tips`
  - Deterministic fallback response when AI/provider fails
- Track map sync:
  - `POST /api/v1/maps/upsert`
- Box/device protocol reference (non-cloud):
  - `ws://<box-ip>:8080/telemetry`
  - `ws://<box-ip>:8080/status`
  - `GET /logs/{sessionId}` planned at device layer

## Notes

- Alembic is the schema source-of-truth. Use migrations for schema changes.
- SQLite `create_all` remains enabled only for local convenience.
- Swagger/OpenAPI is enabled at:
  - `/docs` (Swagger UI)
  - `/redoc`
  - `/openapi.json`
- Bootstrap admin can be auto-created when `BOOTSTRAP_ADMIN_ENABLED=true`.
- In production, disable bootstrap admin unless intentionally used for controlled bootstrap.
- In production, verification/reset endpoints do not expose raw action tokens when `AUTH_EXPOSE_ACTION_TOKENS=false`.
- Auth endpoints:
  - `POST /api/v1/auth/register`
  - `POST /api/v1/auth/login` (OAuth2 form fields: `username`, `password`)
  - `POST /api/v1/auth/refresh`
  - `POST /api/v1/auth/revoke`
  - `GET /api/v1/auth/me`
  - `POST /api/v1/auth/upgrade-to-paid`
  - `POST /api/v1/auth/email/verification/request`
  - `POST /api/v1/auth/email/verification/confirm`
  - `POST /api/v1/auth/password-reset/request`
  - `POST /api/v1/auth/password-reset/confirm`
- Post-session workflow:
  - `POST /api/v1/ingest/sessions/start`
  - `POST /api/v1/ingest/telemetry`
  - `POST /api/v1/ingest/sessions/finalize-upload`
  - `POST /api/v1/ingest/sessions/finish` (requires `map_version_id`)
  - `GET /api/v1/review/analysis/{analysis_id}`
- Mobile one-call workflow:
  - `POST /api/v1/mobile/analyze` (Bearer JWT or `X-App-Api-Key`)
  - `POST /api/v1/maps/upsert` (optional map sync from local mobile tracks)
- Mobile contract examples:
  - `docs/mobile-api.md`