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
