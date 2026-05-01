from statistics import fmean

from app.models.contracts import TelemetryPoint


def reject_gps_outliers(points: list[TelemetryPoint]) -> list[TelemetryPoint]:
    if len(points) < 3:
        return points
    cleaned: list[TelemetryPoint] = [points[0]]
    for idx in range(1, len(points) - 1):
        prev = cleaned[-1]
        curr = points[idx]
        nxt = points[idx + 1]
        jump = abs(curr.lat - prev.lat) + abs(curr.lng - prev.lng)
        continuity = abs(nxt.lat - curr.lat) + abs(nxt.lng - curr.lng)
        if jump > 0.01 and continuity > 0.01:
            continue
        cleaned.append(curr)
    cleaned.append(points[-1])
    return cleaned


def estimate_obd_lag_ms(points: list[TelemetryPoint]) -> int:
    if len(points) < 20:
        return 0
    # Simple heuristic placeholder: when OBD speed trails GPS-like speed changes.
    diffs = []
    for idx in range(1, len(points)):
        gps_delta = points[idx].speed_kmh - points[idx - 1].speed_kmh
        obd_delta = 0.0
        if points[idx].rpm is not None and points[idx - 1].rpm is not None:
            obd_delta = (points[idx].rpm - points[idx - 1].rpm) / 100.0
        diffs.append(gps_delta - obd_delta)
    mean_delta = fmean(diffs) if diffs else 0.0
    if mean_delta > 0.5:
        return 220
    if mean_delta > 0.2:
        return 120
    return 0


def apply_obd_shift(points: list[TelemetryPoint], lag_ms: int) -> list[TelemetryPoint]:
    if lag_ms == 0:
        return points
    shifted: list[TelemetryPoint] = []
    for p in points:
        shifted.append(p.model_copy(update={"ts_ms": max(0, p.ts_ms - lag_ms)}))
    shifted.sort(key=lambda x: (x.ts_ms, x.sequence_id))
    return shifted


def resample_timeline(points: list[TelemetryPoint], hz: int = 50) -> list[TelemetryPoint]:
    if not points:
        return points
    step_ms = int(1000 / hz)
    bucketed: list[TelemetryPoint] = []
    current = points[0].ts_ms
    end = points[-1].ts_ms
    idx = 0
    seq = 0
    while current <= end and idx < len(points):
        while idx + 1 < len(points) and points[idx + 1].ts_ms <= current:
            idx += 1
        p = points[idx]
        bucketed.append(
            p.model_copy(
                update={
                    "sequence_id": seq,
                    "ts_ms": current,
                }
            )
        )
        seq += 1
        current += step_ms
    return bucketed


def run_batch_sync(points: list[TelemetryPoint], hz: int = 50) -> tuple[list[TelemetryPoint], dict]:
    cleaned = reject_gps_outliers(points)
    lag_ms = estimate_obd_lag_ms(cleaned)
    shifted = apply_obd_shift(cleaned, lag_ms=lag_ms)
    resampled = resample_timeline(shifted, hz=hz)
    return resampled, {
        "gps_points_in": len(points),
        "gps_points_clean": len(cleaned),
        "obd_lag_ms": lag_ms,
        "resample_hz": hz,
        "points_out": len(resampled),
    }
