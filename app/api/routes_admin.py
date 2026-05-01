from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from app.api.deps import require_admin
from app.storage.repository import repo

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/stats")
def stats(_admin=Depends(require_admin)) -> dict[str, int]:
    return repo.stats_overview()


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
