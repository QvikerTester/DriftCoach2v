from statistics import fmean

from app.models.contracts import TelemetryPoint
from app.models.postsession import AnalysisResultPayload, AnalysisStatus, MetricConfidence, RunSummary


def detect_runs(points: list[TelemetryPoint]) -> list[tuple[int, int]]:
    if len(points) < 8:
        if points:
            return [(points[0].ts_ms, points[-1].ts_ms)]
        return []
    runs: list[tuple[int, int]] = []
    run_start = points[0].ts_ms
    active = False
    for idx in range(1, len(points)):
        prev = points[idx - 1]
        cur = points[idx]
        entry_trigger = abs(cur.yaw_rate_dps) > 35 or abs(cur.lateral_g) > 0.45
        exit_trigger = abs(cur.yaw_rate_dps) < 12 and abs(cur.lateral_g) < 0.2
        if entry_trigger and not active:
            run_start = prev.ts_ms
            active = True
        if active and exit_trigger and cur.ts_ms - run_start > 2000:
            runs.append((run_start, cur.ts_ms))
            active = False
    if active:
        runs.append((run_start, points[-1].ts_ms))
    return runs


def _slice(points: list[TelemetryPoint], start_ms: int, end_ms: int) -> list[TelemetryPoint]:
    return [p for p in points if start_ms <= p.ts_ms <= end_ms]


def _metric_conf(name: str, value, confidence: str, reason: str | None = None) -> MetricConfidence:
    return MetricConfidence(name=name, value=value, confidence=confidence, reason_code=reason)


def _run_summary(run_id: str, run_points: list[TelemetryPoint], start_ms: int, end_ms: int) -> RunSummary:
    entry_speed = run_points[0].speed_kmh if run_points else 0.0
    min_speed = min((p.speed_kmh for p in run_points), default=0.0)
    exit_speed = run_points[-1].speed_kmh if run_points else 0.0
    speed_loss = max(0.0, entry_speed - exit_speed)
    avg_yaw = fmean(abs(p.yaw_rate_dps) for p in run_points) if run_points else 0.0
    line_consistency = max(0.0, 100.0 - fmean(abs(p.lateral_g) for p in run_points) * 10) if run_points else 0.0
    angle_est = fmean(abs(p.yaw_rate_dps) for p in run_points) / 4 if run_points else 0.0

    confidence = "good"
    flags: list[str] = []
    if len(run_points) < 10:
        confidence = "low"
        flags.append("insufficient_samples")
    if max((abs(p.lateral_g) for p in run_points), default=0.0) < 0.25:
        flags.append("straightened")
    return RunSummary(
        run_id=run_id,
        start_ts_ms=start_ms,
        end_ts_ms=end_ms,
        confidence=confidence,
        deduction_flags=flags,
        metrics=[
            _metric_conf("entry_speed_kmh", round(entry_speed, 2), "good"),
            _metric_conf("min_speed_kmh", round(min_speed, 2), "good"),
            _metric_conf("speed_loss_kmh", round(speed_loss, 2), "good"),
            _metric_conf("yaw_smoothness", round(max(0.0, 100 - avg_yaw), 2), "medium"),
            _metric_conf("line_consistency", round(line_consistency, 2), "medium"),
            _metric_conf("estimated_slip_angle_deg", round(angle_est, 2), "medium", "experimental"),
        ],
    )


def select_best_run_id(runs: list[RunSummary]) -> str | None:
    if not runs:
        return None
    def key(run: RunSummary):
        vals = {m.name: m.value for m in run.metrics}
        speed_loss = float(vals.get("speed_loss_kmh", 9999.0))
        exit_speed = float(vals.get("entry_speed_kmh", 0.0)) - speed_loss
        min_speed = float(vals.get("min_speed_kmh", 0.0))
        return (speed_loss, -exit_speed, -min_speed)
    best = sorted(runs, key=key)[0]
    return best.run_id


def build_analysis_payload(
    analysis_id: str,
    session_id: str,
    map_version_id: str,
    analyzer_version: str,
    points: list[TelemetryPoint],
    sync_report: dict,
) -> AnalysisResultPayload:
    intervals = detect_runs(points)
    runs: list[RunSummary] = []
    for idx, (start, end) in enumerate(intervals, start=1):
        segment = _slice(points, start, end)
        runs.append(_run_summary(run_id=f"run_{idx}", run_points=segment, start_ms=start, end_ms=end))

    best_run_id = select_best_run_id(runs)
    line_score = round(fmean(float(m.value) for run in runs for m in run.metrics if m.name == "line_consistency"), 2) if runs else None
    angle_score = round(fmean(float(m.value) for run in runs for m in run.metrics if m.name == "estimated_slip_angle_deg"), 2) if runs else None
    style_score = round(fmean(float(m.value) for run in runs for m in run.metrics if m.name == "yaw_smoothness"), 2) if runs else None
    speed_score = round(fmean(float(m.value) for run in runs for m in run.metrics if m.name == "entry_speed_kmh"), 2) if runs else None

    gating_reasons: list[str] = []
    if angle_score is not None and angle_score < 8:
        gating_reasons.append("low_angle_signal_confidence")

    return AnalysisResultPayload(
        analysis_id=analysis_id,
        session_id=session_id,
        map_version_id=map_version_id,
        analyzer_version=analyzer_version,
        status=AnalysisStatus.SUCCEEDED,
        sync_report=sync_report,
        session_confidence="good" if len(points) > 50 else "medium",
        segment_confidence=[{"run_id": r.run_id, "confidence": r.confidence} for r in runs],
        metric_confidence=[
            {"name": "line_score", "confidence": "medium"},
            {"name": "angle_score", "confidence": "medium"},
            {"name": "style_score", "confidence": "medium"},
            {"name": "speed_score", "confidence": "good"},
        ],
        runs=runs,
        best_run_id=best_run_id,
        best_run_policy_id="best_run_policy_v1",
        gating_reasons=gating_reasons,
        line_score=line_score,
        angle_score=angle_score,
        style_score=style_score,
        speed_score=speed_score,
    )
