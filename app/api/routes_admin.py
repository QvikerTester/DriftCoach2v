from datetime import datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.api.deps import require_admin, require_permission
from app.storage.repository import repo

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/stats")
def stats(_admin=Depends(require_admin)) -> dict[str, int]:
    return repo.stats_overview()


class MapCreateRequest(BaseModel):
    map_version_id: str
    track_id: str
    lifecycle: str = "draft"
    geometry_ref: str
    quality_summary: dict = {}
    parent_version_id: str | None = None


@router.post("/maps")
def create_map(payload: MapCreateRequest, _admin=Depends(require_permission("map:manage"))) -> dict[str, str]:
    repo.upsert_track_map(
        map_version_id=payload.map_version_id,
        owner_user_id=_admin.user_id,
        track_id=payload.track_id,
        lifecycle=payload.lifecycle,
        geometry_ref=payload.geometry_ref,
        quality_summary=payload.quality_summary,
        parent_version_id=payload.parent_version_id,
    )
    return {"status": "created", "map_version_id": payload.map_version_id}


@router.post("/maps/{map_version_id}/promote")
def promote_map(map_version_id: str, _admin=Depends(require_permission("map:promote"))) -> dict[str, str]:
    ok = repo.promote_track_map(owner_user_id=_admin.user_id, map_version_id=map_version_id)
    if not ok:
        return {"status": "not_found_or_forbidden", "map_version_id": map_version_id}
    return {"status": "promoted", "map_version_id": map_version_id}


@router.post("/maps/{map_version_id}/archive")
def archive_map(map_version_id: str, _admin=Depends(require_permission("map:promote"))) -> dict[str, str]:
    ok = repo.set_track_map_lifecycle(
        owner_user_id=_admin.user_id,
        map_version_id=map_version_id,
        lifecycle="archived",
    )
    if not ok:
        return {"status": "not_found_or_forbidden", "map_version_id": map_version_id}
    return {"status": "archived", "map_version_id": map_version_id}


@router.get("/maps")
def list_maps(_admin=Depends(require_permission("map:manage"))) -> dict[str, object]:
    return {"maps": repo.list_track_maps_for_user(owner_user_id=_admin.user_id)}


@router.get("/sessions/{session_id}/raw-export")
def signed_raw_export(session_id: str, _admin=Depends(require_admin)) -> dict[str, object]:
    manifest = repo.get_raw_session_manifest(session_id)
    if manifest is None:
        return {"status": "not_found", "session_id": session_id}
    exp = datetime.utcnow() + timedelta(minutes=15)
    token = sha256(f"{session_id}:{exp.isoformat()}:{uuid4()}".encode("utf-8")).hexdigest()
    return {
        "session_id": session_id,
        "signed_export_token": token,
        "expires_at": exp.isoformat(),
        "manifest": manifest.model_dump(),
    }


@router.get("/panel", response_class=HTMLResponse)
def panel() -> str:
    return """
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>Drift Coach Admin Panel</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 2rem; background: #0f172a; color: #e2e8f0; }
    .card { background: #1e293b; padding: 1rem; border-radius: 8px; margin-bottom: 1rem; }
    input, button { padding: 0.6rem; border-radius: 6px; border: 1px solid #334155; background: #0b1220; color: #e2e8f0; }
    button { cursor: pointer; }
    code { color: #7dd3fc; }
  </style>
</head>
<body>
  <h1>Drift Coach Admin Panel</h1>
  <p>Use an admin bearer token (get it from <code>/docs</code> via <code>/api/v1/auth/login</code>).</p>
  <div class="card">
    <label>Bearer Token:</label><br />
    <input id="token" style="width: 80%;" placeholder="paste access token" />
    <button onclick="loadStats()">Load Stats</button>
  </div>
  <div class="card">
    <h3>Platform Stats</h3>
    <pre id="stats">No data yet.</pre>
  </div>
  <script>
    async function loadStats() {
      const token = document.getElementById('token').value.trim();
      const res = await fetch('/api/v1/admin/stats', {
        headers: { 'Authorization': 'Bearer ' + token }
      });
      const text = await res.text();
      document.getElementById('stats').textContent = text;
    }
  </script>
</body>
</html>
"""
