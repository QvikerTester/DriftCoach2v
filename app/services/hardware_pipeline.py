"""Post-session hardware pipeline: ordered stages from raw streams to fused telemetry.

Maps to the Box plan steps (import → … → report). Heavy fusion lives here over time;
today this module records stage metadata and merges into analysis `sync_report`.
"""

from __future__ import annotations

from enum import IntEnum
from typing import Any

from app.models.contracts import TelemetryPoint
from app.models.postsession import RawSessionManifest


class HardwarePipelineStep(IntEnum):
    IMPORT_RAW = 1
    VALIDATE_INTEGRITY = 2
    NORMALIZE_TIMESTAMPS = 3
    GNSS_TO_LOCAL = 4
    IMU_BIAS_CALIBRATION = 5
    IMU_TO_VEHICLE_FRAME = 6
    CAN_DECODE = 7
    ALIGN_STREAMS = 8
    FILTER_OUTLIERS = 9
    FUSION_SMOOTH = 10
    MAP_MATCH = 11
    SEGMENT_RUNS = 12
    EXTRACT_METRICS = 13
    SCORE_CONFIDENCE = 14
    GENERATE_REPORT = 15


STEP_LABELS: dict[HardwarePipelineStep, str] = {
    HardwarePipelineStep.IMPORT_RAW: "import_raw_session",
    HardwarePipelineStep.VALIDATE_INTEGRITY: "validate_sample_integrity",
    HardwarePipelineStep.NORMALIZE_TIMESTAMPS: "normalize_timestamps",
    HardwarePipelineStep.GNSS_TO_LOCAL: "gnss_to_local_coordinates",
    HardwarePipelineStep.IMU_BIAS_CALIBRATION: "calibrate_imu_biases",
    HardwarePipelineStep.IMU_TO_VEHICLE_FRAME: "transform_imu_vehicle_frame",
    HardwarePipelineStep.CAN_DECODE: "decode_can_profiles",
    HardwarePipelineStep.ALIGN_STREAMS: "align_can_gnss_imu",
    HardwarePipelineStep.FILTER_OUTLIERS: "filter_outlier_rejection",
    HardwarePipelineStep.FUSION_SMOOTH: "sensor_fusion_smoothing",
    HardwarePipelineStep.MAP_MATCH: "map_matching",
    HardwarePipelineStep.SEGMENT_RUNS: "segment_runs",
    HardwarePipelineStep.EXTRACT_METRICS: "extract_metrics",
    HardwarePipelineStep.SCORE_CONFIDENCE: "score_confidence",
    HardwarePipelineStep.GENERATE_REPORT: "generate_report",
}


def hardware_pipeline_enabled(manifest: RawSessionManifest | None) -> bool:
    if manifest is None:
        return False
    if manifest.hardware_sku:
        return True
    sku = (manifest.context_metadata or {}).get("hardware_sku")
    return bool(sku)


def run_hardware_pipeline_stub(
    manifest: RawSessionManifest,
    telemetry_points: list[TelemetryPoint],
) -> dict[str, Any]:
    """Run placeholder stages; real fusion replaces stub incrementally."""

    report: dict[str, Any] = {
        "hardware_sku": manifest.hardware_sku,
        "vehicle_profile_id": manifest.vehicle_profile_id,
        "decoder_version": manifest.decoder_version,
        "telemetry_point_count": len(telemetry_points),
        "raw_chunk_count": len(manifest.chunks),
        "stages": [],
    }
    for step in HardwarePipelineStep:
        report["stages"].append(
            {
                "step": int(step),
                "name": STEP_LABELS[step],
                "status": "stub",
                "detail": "pending_full_implementation",
            }
        )
    # When telemetry already exists (phone path), fusion can short-circuit later.
    if telemetry_points:
        report["stages"][int(HardwarePipelineStep.IMPORT_RAW) - 1]["status"] = "skipped"
        report["stages"][int(HardwarePipelineStep.IMPORT_RAW) - 1]["detail"] = "legacy_telemetry_present"
    return report


def merge_sync_report(base: dict[str, Any], hardware_addon: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    out["hardware_pipeline"] = hardware_addon
    return out
