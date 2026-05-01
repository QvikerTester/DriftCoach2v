from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class MapLifecycle(str, Enum):
    DRAFT = "draft"
    VALIDATED = "validated"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    ARCHIVED = "archived"


class AnalysisStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RawChunkManifest(BaseModel):
    chunk_id: str
    object_key: str
    checksum_sha256: str
    byte_size: int = Field(ge=1)
    content_type: str = "application/json"
    sample_count: int = Field(ge=0)


class RawSessionManifest(BaseModel):
    session_id: str
    owner_user_id: str
    device_id: str
    calibration_snapshot: dict[str, Any] = Field(default_factory=dict)
    context_metadata: dict[str, Any] = Field(default_factory=dict)
    chunks: list[RawChunkManifest] = Field(default_factory=list)
    upload_completed_at: datetime | None = None
    hardware_sku: str | None = None
    vehicle_profile_id: str | None = None
    decoder_version: str | None = None


class AnalysisRequest(BaseModel):
    session_id: str
    map_version_id: str
    force_reanalyze: bool = False
    baseline_run_id: str | None = None


class MetricConfidence(BaseModel):
    name: str
    value: float | str | None
    confidence: str
    reason_code: str | None = None


class RunSummary(BaseModel):
    run_id: str
    start_ts_ms: int
    end_ts_ms: int
    metrics: list[MetricConfidence] = Field(default_factory=list)
    deduction_flags: list[str] = Field(default_factory=list)
    confidence: str = "medium"


class AnalysisResultPayload(BaseModel):
    analysis_id: str
    session_id: str
    map_version_id: str
    analyzer_version: str
    status: AnalysisStatus
    failure_code: str | None = None
    sync_report: dict[str, Any] = Field(default_factory=dict)
    session_confidence: str = "medium"
    segment_confidence: list[dict[str, Any]] = Field(default_factory=list)
    metric_confidence: list[dict[str, Any]] = Field(default_factory=list)
    runs: list[RunSummary] = Field(default_factory=list)
    best_run_id: str | None = None
    best_run_policy_id: str = "best_run_policy_v1"
    gating_reasons: list[str] = Field(default_factory=list)
    line_score: float | None = None
    angle_score: float | None = None
    style_score: float | None = None
    speed_score: float | None = None
    disclaimer: str = "For track-use review only. Not safety-critical guidance."
    track_use_only: bool = True
