from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import require_permission
from app.models.contracts import SessionState, TelemetryChunkIngest
from app.models.domain import CalibrationState, SessionRecord
from app.storage.repository import repo
from app.workers.tasks import run_analysis_pipeline_task

router = APIRouter(prefix="/ingest", tags=["ingest"])


class SessionStartRequest(BaseModel):
    session_id: str
    driver_id: str
    car_id: str | None = None


class CalibrationRequest(BaseModel):
    device_id: str
    mount_orientation: str
    imu_zeroed: bool
    obd2_capabilities: list[str]


class FinishSessionRequest(BaseModel):
    session_id: str
    goal: str | None = None


@router.post("/sessions/start")
def start_session(payload: SessionStartRequest, _user=Depends(require_permission("session:create"))) -> dict[str, str]:
    now = datetime.utcnow()
    repo.upsert_session(
        SessionRecord(
            session_id=payload.session_id,
            driver_id=payload.driver_id,
            car_id=payload.car_id,
            state=SessionState.RECORDING,
            created_at=now,
            updated_at=now,
        )
    )
    return {"status": "ok", "session_id": payload.session_id}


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
    session = repo.get_session(payload.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")

    chunk_key = f"{payload.session_id}:{payload.chunk_id}"
    accepted = repo.save_chunk_if_new(chunk_key=chunk_key, session_id=payload.session_id, points=payload.points)
    repo.set_session_state(session_id=payload.session_id, state=SessionState.SYNCING.value)
    return {"status": "accepted" if accepted else "duplicate"}


@router.post("/sessions/finish")
def finish_session(payload: FinishSessionRequest, _user=Depends(require_permission("session:ingest"))) -> dict[str, str]:
    session = repo.get_session(payload.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    run_analysis_pipeline_task.delay(session_id=payload.session_id, goal=payload.goal)
    return {"status": "analysis_queued", "session_id": payload.session_id}
