from app.models.contracts import SensorHealth, SessionQuality, TelemetryPoint


def _health_from_ratio(ratio: float) -> SensorHealth:
    if ratio >= 0.95:
        return SensorHealth.GOOD
    if ratio >= 0.75:
        return SensorHealth.DEGRADED
    return SensorHealth.BAD


def score_session_quality(session_id: str, points: list[TelemetryPoint]) -> SessionQuality:
    if not points:
        return SessionQuality(
            session_id=session_id,
            gps_health=SensorHealth.BAD,
            imu_health=SensorHealth.BAD,
            obd2_health=SensorHealth.BAD,
            packet_loss_pct=100,
            score=0,
            notes=["No telemetry points found."],
        )

    total = len(points)
    gps_ok = sum(1 for p in points if abs(p.lat) <= 90 and abs(p.lng) <= 180) / total
    imu_ok = sum(1 for p in points if abs(p.yaw_rate_dps) < 400 and abs(p.lateral_g) < 4.5) / total
    obd_ok = sum(1 for p in points if p.rpm is not None and p.throttle_pct is not None) / total
    packet_loss = max(0.0, (1.0 - min(gps_ok, imu_ok)) * 100.0)
    score = (gps_ok * 0.35 + imu_ok * 0.4 + obd_ok * 0.25) * 100

    notes: list[str] = []
    if obd_ok < 0.7:
        notes.append("OBD2 stream incomplete; capability or adapter stability issue.")
    if imu_ok < 0.8:
        notes.append("IMU values contain noisy or out-of-range samples.")
    if gps_ok < 0.8:
        notes.append("GPS quality degraded; review phone placement and sky visibility.")

    return SessionQuality(
        session_id=session_id,
        gps_health=_health_from_ratio(gps_ok),
        imu_health=_health_from_ratio(imu_ok),
        obd2_health=_health_from_ratio(obd_ok),
        packet_loss_pct=round(packet_loss, 2),
        score=round(score, 2),
        notes=notes,
    )
