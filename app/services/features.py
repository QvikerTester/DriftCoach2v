from statistics import fmean

from app.models.contracts import DriftEvent, FeatureVector, TelemetryPoint


def extract_features(session_id: str, points: list[TelemetryPoint], events: list[DriftEvent]) -> list[FeatureVector]:
    if not points:
        return []

    sector_size = max(20, len(points) // 4)
    vectors: list[FeatureVector] = []
    for i in range(0, len(points), sector_size):
        sector = points[i : i + sector_size]
        if not sector:
            continue
        throttle_values = [p.throttle_pct or 0.0 for p in sector]
        if len(throttle_values) < 2:
            smoothness = 1.0
        else:
            deltas = [abs(throttle_values[j] - throttle_values[j - 1]) for j in range(1, len(throttle_values))]
            smoothness = max(0.0, 1.0 - (fmean(deltas) / 100.0))

        vector = FeatureVector(
            session_id=session_id,
            sector_id=f"sector_{len(vectors) + 1}",
            avg_speed_kmh=round(fmean(p.speed_kmh for p in sector), 2),
            max_yaw_rate_dps=round(max(abs(p.yaw_rate_dps) for p in sector), 2),
            avg_lateral_g=round(fmean(abs(p.lateral_g) for p in sector), 3),
            throttle_smoothness=round(smoothness, 3),
            stability_score=round(min(100.0, smoothness * 100.0), 2),
        )
        vectors.append(vector)
    return vectors
