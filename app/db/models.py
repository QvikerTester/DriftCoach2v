from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SessionORM(Base):
    __tablename__ = "sessions"
    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner_user_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    driver_id: Mapped[str] = mapped_column(String(128), index=True)
    car_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    state: Mapped[str] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class CalibrationORM(Base):
    __tablename__ = "calibrations"
    device_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    mount_orientation: Mapped[str] = mapped_column(String(64))
    imu_zeroed: Mapped[bool] = mapped_column(Boolean)
    obd2_capabilities: Mapped[list[str]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class TelemetryPointORM(Base):
    __tablename__ = "telemetry_points"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(128), index=True)
    chunk_id: Mapped[str] = mapped_column(String(128), index=True)
    sequence_id: Mapped[int] = mapped_column(Integer)
    ts_ms: Mapped[int] = mapped_column(Integer)
    t_wall_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    t_monotonic_ns: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    speed_kmh: Mapped[float] = mapped_column(Float)
    yaw_rate_dps: Mapped[float] = mapped_column(Float)
    lateral_g: Mapped[float] = mapped_column(Float)
    longitudinal_g: Mapped[float] = mapped_column(Float)
    rpm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    throttle_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    coolant_c: Mapped[float | None] = mapped_column(Float, nullable=True)


class IngestedChunkORM(Base):
    __tablename__ = "ingested_chunks"
    __table_args__ = (UniqueConstraint("session_id", "chunk_id", name="uq_session_chunk"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(128), index=True)
    chunk_id: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class DriftEventORM(Base):
    __tablename__ = "drift_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(128), index=True)
    event_type: Mapped[str] = mapped_column(String(64))
    start_ts_ms: Mapped[int] = mapped_column(Integer)
    end_ts_ms: Mapped[int] = mapped_column(Integer)
    confidence: Mapped[float] = mapped_column(Float)
    metadata_json: Mapped[dict] = mapped_column(JSON)


class FeatureORM(Base):
    __tablename__ = "features"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(128), index=True)
    sector_id: Mapped[str] = mapped_column(String(64))
    avg_speed_kmh: Mapped[float] = mapped_column(Float)
    max_yaw_rate_dps: Mapped[float] = mapped_column(Float)
    avg_lateral_g: Mapped[float] = mapped_column(Float)
    throttle_smoothness: Mapped[float] = mapped_column(Float)
    stability_score: Mapped[float] = mapped_column(Float)


class CoachingORM(Base):
    __tablename__ = "coaching_outputs"
    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    model_version: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class DeadLetterORM(Base):
    __tablename__ = "dead_letters"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(128), index=True)
    error: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class CarORM(Base):
    __tablename__ = "cars"
    car_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner_driver_id: Mapped[str] = mapped_column(String(128), index=True)
    nickname: Mapped[str] = mapped_column(String(128))
    make: Mapped[str] = mapped_column(String(128))
    model: Mapped[str] = mapped_column(String(128))
    year: Mapped[int] = mapped_column(Integer)
    drivetrain: Mapped[str] = mapped_column(String(64))
    mods: Mapped[list[str]] = mapped_column(JSON)


class SetupPresetORM(Base):
    __tablename__ = "setup_presets"
    preset_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    car_id: Mapped[str] = mapped_column(String(128), index=True)
    track_id: Mapped[str] = mapped_column(String(128), index=True)
    tire_pressure_front_psi: Mapped[float] = mapped_column(Float)
    tire_pressure_rear_psi: Mapped[float] = mapped_column(Float)
    notes: Mapped[str] = mapped_column(Text)


class MaintenanceORM(Base):
    __tablename__ = "maintenance_logs"
    entry_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    car_id: Mapped[str] = mapped_column(String(128), index=True)
    event_type: Mapped[str] = mapped_column(String(128))
    odometer_km: Mapped[int] = mapped_column(Integer)
    notes: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class UserORM(Base):
    __tablename__ = "users"
    user_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(32), index=True)
    tier: Mapped[str] = mapped_column(String(32), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class RefreshTokenORM(Base):
    __tablename__ = "refresh_tokens"
    token_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True)
    token_hash: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class UserActionTokenORM(Base):
    __tablename__ = "user_action_tokens"
    token_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True)
    action_type: Mapped[str] = mapped_column(String(64), index=True)  # email_verify, password_reset
    token_hash: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    is_used: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class RawSessionORM(Base):
    __tablename__ = "raw_sessions"
    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(String(128), index=True)
    device_id: Mapped[str] = mapped_column(String(128), index=True)
    calibration_snapshot: Mapped[dict] = mapped_column(JSON)
    context_metadata: Mapped[dict] = mapped_column(JSON)
    upload_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    hardware_sku: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    vehicle_profile_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    decoder_version: Mapped[str | None] = mapped_column(String(64), nullable=True)


class VehicleProfileORM(Base):
    __tablename__ = "vehicle_profiles"
    profile_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(String(128), index=True)
    make: Mapped[str] = mapped_column(String(128))
    model: Mapped[str] = mapped_column(String(128))
    year_min: Mapped[int] = mapped_column(Integer)
    year_max: Mapped[int] = mapped_column(Integer)
    bus_speed_kbps: Mapped[int] = mapped_column(Integer)
    decoder_version: Mapped[str] = mapped_column(String(64))
    signal_definitions: Mapped[list] = mapped_column(JSON)
    extra: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class RawChunkORM(Base):
    __tablename__ = "raw_chunks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(128), index=True)
    chunk_id: Mapped[str] = mapped_column(String(128), index=True)
    object_key: Mapped[str] = mapped_column(String(512))
    checksum_sha256: Mapped[str] = mapped_column(String(128))
    byte_size: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(String(128))
    sample_count: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class TrackMapVersionORM(Base):
    __tablename__ = "track_map_versions"
    map_version_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(String(128), index=True)
    track_id: Mapped[str] = mapped_column(String(128), index=True)
    lifecycle: Mapped[str] = mapped_column(String(32), index=True)
    geometry_ref: Mapped[str] = mapped_column(String(512))
    quality_summary: Mapped[dict] = mapped_column(JSON)
    parent_version_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class AnalysisRunORM(Base):
    __tablename__ = "analysis_runs"
    analysis_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), index=True)
    owner_user_id: Mapped[str] = mapped_column(String(128), index=True)
    map_version_id: Mapped[str] = mapped_column(String(128), index=True)
    analyzer_version: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), index=True)
    failure_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    job_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sync_report: Mapped[dict] = mapped_column(JSON)
    best_run_policy_id: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))


class AnalysisPayloadORM(Base):
    __tablename__ = "analysis_payloads"
    analysis_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=False))
