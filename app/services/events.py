from app.models.contracts import DriftEvent, DriftEventType, TelemetryPoint


def detect_events(session_id: str, points: list[TelemetryPoint]) -> list[DriftEvent]:
    events: list[DriftEvent] = []
    if len(points) < 2:
        return events

    for idx in range(1, len(points)):
        prev = points[idx - 1]
        curr = points[idx]
        if abs(curr.yaw_rate_dps) > 45 and abs(prev.yaw_rate_dps) <= 45:
            events.append(
                DriftEvent(
                    session_id=session_id,
                    event_type=DriftEventType.INITIATION,
                    start_ts_ms=prev.ts_ms,
                    end_ts_ms=curr.ts_ms,
                    confidence=0.8,
                    metadata={"yaw_rate_dps": curr.yaw_rate_dps},
                )
            )
        if curr.lateral_g * prev.lateral_g < 0 and abs(curr.lateral_g - prev.lateral_g) > 0.7:
            events.append(
                DriftEvent(
                    session_id=session_id,
                    event_type=DriftEventType.TRANSITION,
                    start_ts_ms=prev.ts_ms,
                    end_ts_ms=curr.ts_ms,
                    confidence=0.75,
                    metadata={"lateral_g_change": curr.lateral_g - prev.lateral_g},
                )
            )
        if abs(curr.yaw_rate_dps) > 120 and curr.speed_kmh < 20:
            events.append(
                DriftEvent(
                    session_id=session_id,
                    event_type=DriftEventType.SPIN,
                    start_ts_ms=prev.ts_ms,
                    end_ts_ms=curr.ts_ms,
                    confidence=0.7,
                    metadata={"speed_kmh": curr.speed_kmh},
                )
            )
    return events
