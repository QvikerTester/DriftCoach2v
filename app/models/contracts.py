from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SessionState(str, Enum):
    PRECHECK = "precheck"
    RECORDING = "recording"
    SYNCING = "syncing"
    ANALYZING = "analyzing"
    REVIEW_READY = "review_ready"


class SensorHealth(str, Enum):
    GOOD = "good"
    DEGRADED = "degraded"
    BAD = "bad"


class TelemetryPoint(BaseModel):
    sequence_id: int = Field(ge=0)
    ts_ms: int = Field(ge=0)
    t_wall_ms: int | None = Field(default=None, ge=0)
    t_monotonic_ns: int | None = Field(default=None, ge=0)
    lat: float
    lng: float
    speed_kmh: float = Field(ge=0)
    yaw_rate_dps: float
    lateral_g: float
    longitudinal_g: float
    rpm: int | None = Field(default=None, ge=0)
    throttle_pct: float | None = Field(default=None, ge=0, le=100)
    coolant_c: float | None = None


class TelemetryChunkIngest(BaseModel):
    session_id: str
    driver_id: str
    device_id: str
    chunk_id: str
    sent_at: datetime
    points: list[TelemetryPoint]


class SessionQuality(BaseModel):
    session_id: str
    gps_health: SensorHealth
    imu_health: SensorHealth
    obd2_health: SensorHealth
    packet_loss_pct: float = Field(ge=0, le=100)
    score: float = Field(ge=0, le=100)
    notes: list[str] = Field(default_factory=list)


class DriftEventType(str, Enum):
    INITIATION = "initiation"
    TRANSITION = "transition"
    CORRECTION = "correction"
    EXIT_STABILITY = "exit_stability"
    SPIN = "spin"


class DriftEvent(BaseModel):
    session_id: str
    event_type: DriftEventType
    start_ts_ms: int
    end_ts_ms: int
    confidence: float = Field(ge=0, le=1)
    metadata: dict[str, Any] = Field(default_factory=dict)


class FeatureVector(BaseModel):
    session_id: str
    sector_id: str
    avg_speed_kmh: float
    max_yaw_rate_dps: float
    avg_lateral_g: float
    throttle_smoothness: float
    stability_score: float = Field(ge=0, le=100)


class CoachingCard(BaseModel):
    title: str
    message: str
    severity: str
    start_ts_ms: int
    end_ts_ms: int


class CoachingOutput(BaseModel):
    session_id: str
    model_version: str
    cards: list[CoachingCard]
    next_goal: str
