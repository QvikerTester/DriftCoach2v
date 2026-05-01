from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import require_permission
from app.models.contracts import SessionQuality
from app.services.quality import score_session_quality
from app.storage.repository import repo

router = APIRouter(prefix="/review", tags=["review"])


@router.get("/sessions/{session_id}/quality", response_model=SessionQuality)
def get_quality(session_id: str, _user=Depends(require_permission("review:basic"))) -> SessionQuality:
    points = repo.get_points(session_id)
    return score_session_quality(session_id=session_id, points=points)


@router.get("/sessions/{session_id}/events")
def get_events(session_id: str, _user=Depends(require_permission("review:basic"))) -> dict[str, object]:
    return {"session_id": session_id, "events": [e.model_dump() for e in repo.get_events(session_id)]}


@router.get("/sessions/{session_id}/features")
def get_features(session_id: str, _user=Depends(require_permission("review:basic"))) -> dict[str, object]:
    return {"session_id": session_id, "features": [f.model_dump() for f in repo.get_features(session_id)]}


@router.get("/sessions/{session_id}/coaching")
def get_coaching(session_id: str, _user=Depends(require_permission("review:coaching", paid_required=True))) -> dict[str, object]:
    coaching = repo.get_coaching(session_id)
    if coaching is None:
        raise HTTPException(status_code=404, detail="Coaching not ready.")
    return coaching.model_dump()


@router.get("/sessions/{session_id}/analyses")
def list_analyses(session_id: str, _user=Depends(require_permission("analysis:read"))) -> dict[str, object]:
    data = repo.list_analyses_for_session(session_id=session_id, owner_user_id=_user.user_id)
    return {"session_id": session_id, "analyses": data}


@router.get("/analysis/{analysis_id}")
def get_analysis(analysis_id: str, _user=Depends(require_permission("analysis:read"))) -> dict[str, object]:
    run = repo.get_analysis_run(analysis_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    if _user.role != "admin" and run["owner_user_id"] != _user.user_id:
        raise HTTPException(status_code=403, detail="Analysis access denied.")
    payload = repo.get_analysis_payload(analysis_id)
    return {"run": run, "payload": payload.model_dump() if payload else None}


@router.get("/sessions/{session_id}/raw-manifest")
def get_raw_manifest(session_id: str, _user=Depends(require_permission("session:raw_read"))) -> dict[str, object]:
    session = repo.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if _user.role != "admin" and session.owner_user_id != _user.user_id:
        raise HTTPException(status_code=403, detail="Session access denied.")
    manifest = repo.get_raw_session_manifest(session_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="Raw manifest not found.")
    return manifest.model_dump()
