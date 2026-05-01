from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.api.deps import require_permission
from app.core.config import settings
from app.models.contracts import SessionState, TelemetryChunkIngest
from app.models.domain import CalibrationState, SessionRecord
from app.models.postsession import RawChunkManifest, RawSessionManifest
from app.storage.repository import repo
from app.workers.tasks import run_postsession_analysis_task

router = APIRouter(prefix="/ingest", tags=["ingest"])


class SessionStartRequest(BaseModel):
    session_id: str
    driver_id: str | None = None
    car_id: str | None = None
    device_id: str = "unknown-device"
    calibration_snapshot: dict = {}
    context_metadata: dict = {}
    hardware_sku: str | None = None
    vehicle_profile_id: str | None = None
    decoder_version: str | None = None


class CalibrationRequest(BaseModel):
    device_id: str
    mount_orientation: str
    imu_zeroed: bool
    obd2_capabilities: list[str]


class FinishSessionRequest(BaseModel):
    session_id: str
    goal: str | None = None
    map_version_id: str
    force_reanalyze: bool = False


class FinalizeUploadRequest(BaseModel):
    session_id: str
    chunks: list[RawChunkManifest] = []


@router.post("/sessions/start")
def start_session(payload: SessionStartRequest, _user=Depends(require_permission("session:create"))) -> dict[str, str]:
    now = datetime.utcnow()
    repo.upsert_session(
        SessionRecord(
            session_id=payload.session_id,
            driver_id=payload.driver_id or _user.user_id,
            owner_user_id=_user.user_id,
            car_id=payload.car_id,
            state=SessionState.RECORDING,
            created_at=now,
            updated_at=now,
        )
    )
    repo.upsert_raw_session_manifest(
        RawSessionManifest(
            session_id=payload.session_id,
            owner_user_id=_user.user_id,
            device_id=payload.device_id,
            calibration_snapshot=payload.calibration_snapshot,
            context_metadata=payload.context_metadata,
            chunks=[],
            upload_completed_at=None,
            hardware_sku=payload.hardware_sku,
            vehicle_profile_id=payload.vehicle_profile_id,
            decoder_version=payload.decoder_version,
        )
    )
    return {"status": "ok", "session_id": payload.session_id}


@router.post("/device/sessions/start")
def device_start_session(
    payload: SessionStartRequest,
    x_device_api_key: str | None = Header(None, alias="X-Device-Api-Key"),
) -> dict[str, str]:
    """Start a session using a static device API key (Box logger). Requires env configuration."""
    if not settings.hardware_device_api_keys:
        raise HTTPException(status_code=503, detail="Hardware device ingest is not configured.")
    if not settings.hardware_device_key_valid(x_device_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing device API key.")
    owner = settings.hardware_ingest_user_id
    if not owner:
        raise HTTPException(status_code=503, detail="HARDWARE_INGEST_USER_ID is not set.")
    now = datetime.utcnow()
    repo.upsert_session(
        SessionRecord(
            session_id=payload.session_id,
            driver_id=payload.driver_id or owner,
            owner_user_id=owner,
            car_id=payload.car_id,
            state=SessionState.RECORDING,
            created_at=now,
            updated_at=now,
        )
    )
    repo.upsert_raw_session_manifest(
        RawSessionManifest(
            session_id=payload.session_id,
            owner_user_id=owner,
            device_id=payload.device_id,
            calibration_snapshot=payload.calibration_snapshot,
            context_metadata=payload.context_metadata,
            chunks=[],
            upload_completed_at=None,
            hardware_sku=payload.hardware_sku,
            vehicle_profile_id=payload.vehicle_profile_id,
            decoder_version=payload.decoder_version,
        )
    )
    return {"status": "ok", "session_id": payload.session_id, "owner_user_id": owner}


@router.post("/calibration")
def save_calibration(payload: CalibrationRequest, _user=Depends(require_permission("session:ingest"))) -> dict[str, str]:
    repo.save_calibration(
        CalibrationState(
            device_id=payload.device_id,
            mount_orientation=payload.mount_orientation,
            imu_zeroed=payload.imu_zeroed,
            obd2_capabilities=payload.obd2_capabilities,
            updated_at=datetime.utcnow(),
        )
    )
    return {"status": "saved", "device_id": payload.device_id}


@router.post("/telemetry")
def ingest_chunk(payload: TelemetryChunkIngest, _user=Depends(require_permission("session:ingest"))) -> dict[str, str]:
    session = repo.get_session_owned_by(payload.session_id, _user.user_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")

    chunk_key = f"{payload.session_id}:{payload.chunk_id}"
    accepted = repo.save_chunk_if_new(chunk_key=chunk_key, session_id=payload.session_id, points=payload.points)
    repo.set_session_state(session_id=payload.session_id, state=SessionState.SYNCING.value)
    return {"status": "accepted" if accepted else "duplicate"}


@router.post("/sessions/finalize-upload")
def finalize_upload(payload: FinalizeUploadRequest, _user=Depends(require_permission("session:ingest"))) -> dict[str, str]:
    session = repo.get_session_owned_by(payload.session_id, _user.user_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    manifest = repo.get_raw_session_manifest(payload.session_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="Raw session manifest missing.")
    manifest = manifest.model_copy(update={"chunks": payload.chunks, "upload_completed_at": datetime.utcnow()})
    repo.upsert_raw_session_manifest(manifest)
    repo.replace_raw_chunks(payload.session_id, payload.chunks)
    return {"status": "upload_finalized", "session_id": payload.session_id}


@router.post("/sessions/finish")
def finish_session(payload: FinishSessionRequest, _user=Depends(require_permission("session:ingest"))) -> dict[str, str]:
    session = repo.get_session_owned_by(payload.session_id, _user.user_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    track_map = repo.get_track_map(payload.map_version_id)
    if track_map is None:
        raise HTTPException(status_code=404, detail="Map version not found.")
    if _user.role != "admin" and track_map.owner_user_id != _user.user_id:
        raise HTTPException(status_code=403, detail="Map access denied.")
    analysis_id = str(uuid4())
    repo.create_analysis_run(
        analysis_id=analysis_id,
        session_id=payload.session_id,
        owner_user_id=_user.user_id,
        map_version_id=payload.map_version_id,
        analyzer_version="drift_analyzer_0.3.1",
    )
    task = run_postsession_analysis_task.delay(
        analysis_id=analysis_id,
        session_id=payload.session_id,
        map_version_id=payload.map_version_id,
        analyzer_version="drift_analyzer_0.3.1",
    )
    repo.set_analysis_job(analysis_id=analysis_id, job_id=task.id)
    return {"status": "analysis_queued", "session_id": payload.session_id, "analysis_id": analysis_id}
