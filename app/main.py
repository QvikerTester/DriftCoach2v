from contextlib import asynccontextmanager
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_admin import router as admin_router
from app.api.routes_auth import router as auth_router
from app.api.routes_garage import router as garage_router
from app.api.routes_ingest import router as ingest_router
from app.api.routes_mobile import maps_router, router as mobile_router
from app.api.routes_ops import analysis_counter, analysis_latency, ingest_counter, router as ops_router
from app.api.routes_review import router as review_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.db.init_db import init_db
from app.services.auth import ensure_bootstrap_admin


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    settings.validate_production()
    init_db()
    if settings.bootstrap_admin_enabled:
        ensure_bootstrap_admin()
    yield


app = FastAPI(
    title=settings.app_name,
    description="Drift Coach backend API with auth, tiers, admin tools, and telemetry analysis.",
    version="0.2.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

if settings.cors_allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_allowed_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    if request.url.path.startswith(f"{settings.api_prefix}/ingest"):
        ingest_counter.inc()
    start = perf_counter()
    response = await call_next(request)
    if request.url.path.endswith("/sessions/finish"):
        analysis_counter.inc()
        analysis_latency.observe(max(0.0, perf_counter() - start))
    return response


app.include_router(ingest_router, prefix=settings.api_prefix)
app.include_router(review_router, prefix=settings.api_prefix)
app.include_router(garage_router, prefix=settings.api_prefix)
app.include_router(ops_router, prefix=settings.api_prefix)
app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(admin_router, prefix=settings.api_prefix)
app.include_router(mobile_router, prefix=settings.api_prefix)
app.include_router(maps_router, prefix=settings.api_prefix)
