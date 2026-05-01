from fastapi import APIRouter, Depends
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.responses import Response

from app.api.deps import require_permission
from app.core.config import settings
from app.storage.repository import repo

router = APIRouter(prefix="/ops", tags=["ops"])

ingest_counter = Counter("driftcoach_ingest_requests_total", "Total ingest requests")
analysis_counter = Counter("driftcoach_analysis_jobs_total", "Total analysis jobs")
analysis_latency = Histogram("driftcoach_analysis_duration_seconds", "Duration of analysis tasks")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/hardware-hints")
def hardware_hints() -> dict[str, object]:
    """Non-secret hints for Box loggers (OTA URL presence, storage policy flags)."""
    return {
        "storage_high_endurance": settings.hardware_storage_high_endurance,
        "ota_manifest_configured": bool(settings.hardware_ota_manifest_url),
        "device_ingest_configured": bool(settings.hardware_device_api_keys and settings.hardware_ingest_user_id),
    }


@router.get("/slo")
def slo_targets() -> dict[str, object]:
    return {
        "slo": {
            "ingest_success_rate": ">=99%",
            "analysis_completion_rate": ">=98%",
            "analysis_p95_seconds": "<=120",
        }
    }


@router.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.get("/dead-letters")
def dead_letters(_admin=Depends(require_permission("ops:deadletters"))) -> dict[str, object]:
    items = repo.list_dead_letters()
    return {"count": len(items), "items": items}
