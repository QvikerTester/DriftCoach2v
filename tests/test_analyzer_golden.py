import json
from pathlib import Path

from app.models.contracts import TelemetryPoint
from app.services.analyzer import build_analysis_payload
from app.services.postprocess import run_batch_sync


def test_golden_normal_drive_generates_payload():
    fixture = Path("tests/fixtures/golden_session_normal_drive.json")
    data = json.loads(fixture.read_text(encoding="utf-8"))
    points = [TelemetryPoint(**p) for p in data["points"]]
    synced, sync_report = run_batch_sync(points, hz=20)
    payload = build_analysis_payload(
        analysis_id="analysis-golden-001",
        session_id=data["session_id"],
        map_version_id="map-v1",
        analyzer_version="drift_analyzer_0.3.1",
        points=synced,
        sync_report=sync_report,
    )
    assert payload.analysis_id == "analysis-golden-001"
    assert payload.session_id == data["session_id"]
    assert payload.status.value == "succeeded"
