from app.models.contracts import SessionState
from app.services.ai import analyze_session_with_schema
from app.services.events import detect_events
from app.services.features import extract_features
from app.services.quality import score_session_quality
from app.storage.repository import repo
from app.workers.celery_app import celery_app


def run_analysis_pipeline(session_id: str, goal: str | None = None) -> None:
    session = repo.get_session(session_id)
    if session is None:
        raise ValueError(f"Unknown session_id: {session_id}")

    repo.set_session_state(session_id=session_id, state=SessionState.ANALYZING.value)
    points = repo.get_points(session_id)

    try:
        _quality = score_session_quality(session_id=session_id, points=points)
        events = detect_events(session_id=session_id, points=points)
        repo.save_events(session_id=session_id, events=events)
        features = extract_features(session_id=session_id, points=points, events=events)
        repo.save_features(session_id=session_id, features=features)
        output = analyze_session_with_schema(session_id=session_id, features=features, goal=goal)
        repo.save_coaching(output=output)
        repo.set_session_state(session_id=session_id, state=SessionState.REVIEW_READY.value)
    except Exception as exc:  # noqa: BLE001
        repo.add_dead_letter(session_id=session_id, error=str(exc))
        repo.set_session_state(session_id=session_id, state=SessionState.SYNCING.value)


@celery_app.task(name="analysis.run_session_pipeline")
def run_analysis_pipeline_task(session_id: str, goal: str | None = None) -> None:
    run_analysis_pipeline(session_id=session_id, goal=goal)
