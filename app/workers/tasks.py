from app.models.contracts import SessionState
from app.models.postsession import AnalysisStatus
from app.services.analyzer import build_analysis_payload
from app.services.hardware_pipeline import (
    hardware_pipeline_enabled,
    merge_sync_report,
    run_hardware_pipeline_stub,
)
from app.services.postprocess import run_batch_sync
from app.storage.repository import repo
from app.workers.celery_app import celery_app
from opentelemetry import trace

tracer = trace.get_tracer("driftcoach.analysis")


def run_analysis_pipeline(session_id: str, goal: str | None = None) -> None:
    session = repo.get_session(session_id)
    if session is None:
        raise ValueError(f"Unknown session_id: {session_id}")

    repo.set_session_state(session_id=session_id, state=SessionState.ANALYZING.value)
    points = repo.get_points(session_id)

    # Legacy simplified analysis path kept for compatibility.
    if points:
        repo.set_session_state(session_id=session_id, state=SessionState.REVIEW_READY.value)


@celery_app.task(name="analysis.run_session_pipeline")
def run_analysis_pipeline_task(session_id: str, goal: str | None = None) -> None:
    run_analysis_pipeline(session_id=session_id, goal=goal)


@celery_app.task(name="analysis.run_postsession")
def run_postsession_analysis_task(analysis_id: str, session_id: str, map_version_id: str, analyzer_version: str) -> None:
    repo.set_analysis_status(analysis_id=analysis_id, status=AnalysisStatus.RUNNING)
    repo.set_session_state(session_id=session_id, state=SessionState.ANALYZING.value)
    try:
        with tracer.start_as_current_span("analysis.cleanup_sync"):
            raw_points = repo.get_points(session_id)
            synced_points, sync_report = run_batch_sync(raw_points, hz=50)
            manifest = repo.get_raw_session_manifest(session_id)
            if hardware_pipeline_enabled(manifest) and manifest is not None:
                hw_report = run_hardware_pipeline_stub(manifest, raw_points)
                sync_report = merge_sync_report(sync_report, hw_report)
        with tracer.start_as_current_span("analysis.metric_extraction"):
            payload = build_analysis_payload(
                analysis_id=analysis_id,
                session_id=session_id,
                map_version_id=map_version_id,
                analyzer_version=analyzer_version,
                points=synced_points,
                sync_report=sync_report,
            )
        repo.save_analysis_payload(payload)
        repo.set_analysis_status(
            analysis_id=analysis_id,
            status=AnalysisStatus.SUCCEEDED,
            sync_report=sync_report,
        )
        repo.set_session_state(session_id=session_id, state=SessionState.REVIEW_READY.value)
    except Exception as exc:  # noqa: BLE001
        repo.add_dead_letter(session_id=session_id, error=str(exc))
        repo.set_analysis_status(
            analysis_id=analysis_id,
            status=AnalysisStatus.FAILED,
            failure_code="INTERNAL_ERROR",
        )
        repo.set_session_state(session_id=session_id, state=SessionState.SYNCING.value)
