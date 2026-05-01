"""Canonical raw stream samples for Box loggers (async streams, dual timestamps).

Validated at API boundaries and in edge tooling; blob payloads may be NDJSON or JSON arrays
per chunk. Schema version is bumped when fields are added.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


RAW_STREAM_SCHEMA_VERSION = "raw_streams_v1"


class ClockSource(str, Enum):
    LOGGER_MONOTONIC = "logger_monotonic"
    LOGGER_WALL = "logger_wall"
    GNSS = "gnss"
    SENSOR = "sensor"


class StreamSampleBase(BaseModel):
    """Dual-clock model: sensor vs logger receive time (microseconds)."""

    sensor_timestamp_us: int | None = Field(default=None, ge=0)
    logger_timestamp_us: int = Field(ge=0)
    received_sequence: int = Field(ge=0)
    clock_source: ClockSource = ClockSource.LOGGER_MONOTONIC


class GnssTimeFields(BaseModel):
    gps_week: int | None = Field(default=None, ge=0)
    time_of_week_ms: int | None = Field(default=None, ge=0)
    utc_time_iso: str | None = None
    time_valid: bool = False


class GnssSample(StreamSampleBase, GnssTimeFields):
    lat: float
    lon: float
    altitude_m: float | None = None
    ground_speed_mps: float | None = Field(default=None, ge=0)
    course_over_ground_deg: float | None = None
    horizontal_accuracy_m: float | None = Field(default=None, ge=0)
    vertical_accuracy_m: float | None = Field(default=None, ge=0)
    fix_type: str | None = None
    satellite_count: int | None = Field(default=None, ge=0)
    hdop: float | None = Field(default=None, ge=0)
    pdop: float | None = Field(default=None, ge=0)
    fix_flags_raw: int | None = None
    rtk_fix_status: str | None = None
    carrier_solution_status: str | None = None
    correction_age_s: float | None = None
    base_station_id: str | None = None


class ImuSample(StreamSampleBase):
    accel_x_mps2: float
    accel_y_mps2: float
    accel_z_mps2: float
    gyro_x_rads: float
    gyro_y_rads: float
    gyro_z_rads: float
    temperature_c: float | None = None
    sample_counter: int | None = Field(default=None, ge=0)


class MagnetometerSample(StreamSampleBase):
    """Auxiliary only; analysis may ignore (magnetic noise in cars)."""

    mag_x_ut: float
    mag_y_ut: float
    mag_z_ut: float


class CanRawFrame(StreamSampleBase):
    bus: str = "primary"
    can_id: int = Field(ge=0)
    dlc: int = Field(ge=0, le=8)
    data_bytes_hex: str = Field(min_length=2, max_length=32)


class CanDecodedSample(StreamSampleBase):
    signal: str
    value: float
    unit: str
    source_can_id: int = Field(ge=0)
    decoder_version: str
    vehicle_profile_id: str


class EventMarker(BaseModel):
    logger_timestamp_us: int = Field(ge=0)
    label: str
    payload: dict[str, Any] = Field(default_factory=dict)


class StationaryCalibration(BaseModel):
    duration_s: float = Field(ge=0, le=120)
    gyro_bias_x: float | None = None
    gyro_bias_y: float | None = None
    gyro_bias_z: float | None = None
    accel_bias_x: float | None = None
    accel_bias_y: float | None = None
    accel_bias_z: float | None = None
    gravity_vector_box: tuple[float, float, float] | None = None


class FrameTransforms(BaseModel):
    """sensor → box → vehicle; rotation matrices or quaternions as flattened row-major."""

    sensor_to_box_quat: tuple[float, float, float, float] | None = None
    box_to_vehicle_quat: tuple[float, float, float, float] | None = None
    antenna_offset_vehicle_m: tuple[float, float, float] = (0.0, 0.0, 0.0)


class HardwareCalibrationSnapshot(BaseModel):
    stationary: StationaryCalibration | None = None
    frames: FrameTransforms = Field(default_factory=FrameTransforms)
    notes: str | None = None


class RawSessionStreamsDocument(BaseModel):
    """Single blob (e.g. one microSD segment or upload chunk) of raw streams."""

    schema_version: str = RAW_STREAM_SCHEMA_VERSION
    session_id: str
    chunk_id: str
    hardware_sku: str
    session_start_logger_us: int | None = Field(default=None, ge=0)
    calibration: HardwareCalibrationSnapshot = Field(default_factory=HardwareCalibrationSnapshot)
    gnss_stream: list[GnssSample] = Field(default_factory=list)
    imu_stream: list[ImuSample] = Field(default_factory=list)
    magnetometer_stream: list[MagnetometerSample] = Field(default_factory=list)
    can_raw_stream: list[CanRawFrame] = Field(default_factory=list)
    can_decoded_stream: list[CanDecodedSample] = Field(default_factory=list)
    event_markers: list[EventMarker] = Field(default_factory=list)
