from app.models.contracts import CoachingCard, CoachingOutput, FeatureVector
from app.services.retry import with_retries


def _fake_ai_analysis(session_id: str, features: list[FeatureVector], goal: str | None) -> CoachingOutput:
    if not features:
        return CoachingOutput(
            session_id=session_id,
            model_version="coach-v1",
            cards=[
                CoachingCard(
                    title="Not enough data",
                    message="Record a longer session with stable OBD2 and IMU.",
                    severity="high",
                    start_ts_ms=0,
                    end_ts_ms=0,
                )
            ],
            next_goal=goal or "Collect clean baseline data",
        )

    weak = min(features, key=lambda f: f.stability_score)
    strong = max(features, key=lambda f: f.stability_score)
    return CoachingOutput(
        session_id=session_id,
        model_version="coach-v1",
        cards=[
            CoachingCard(
                title="Most unstable sector",
                message=f"{weak.sector_id}: reduce abrupt throttle changes near transition.",
                severity="medium",
                start_ts_ms=0,
                end_ts_ms=0,
            ),
            CoachingCard(
                title="Best sector",
                message=f"{strong.sector_id}: keep your entry rhythm and yaw consistency.",
                severity="low",
                start_ts_ms=0,
                end_ts_ms=0,
            ),
        ],
        next_goal=goal or "Improve transition smoothness in weakest sector",
    )


def analyze_session_with_schema(session_id: str, features: list[FeatureVector], goal: str | None) -> CoachingOutput:
    def _call() -> CoachingOutput:
        output = _fake_ai_analysis(session_id=session_id, features=features, goal=goal)
        return CoachingOutput.model_validate(output.model_dump())

    return with_retries(_call, attempts=3, backoff_seconds=0.25)
