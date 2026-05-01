import json

from app.hardware.sku import DriftHardwareSku, hardware_sku_priority
from app.models.postsession import RawSessionManifest
from app.models.raw_streams import ImuSample, RawSessionStreamsDocument
from app.services.hardware_pipeline import (
    hardware_pipeline_enabled,
    merge_sync_report,
    run_hardware_pipeline_stub,
)


def test_sku_priority_leads_with_box_v1():
    assert hardware_sku_priority()[0] == DriftHardwareSku.BOX_V1


def test_raw_session_streams_document_roundtrip():
    doc = RawSessionStreamsDocument(
        session_id="s1",
        chunk_id="c0",
        hardware_sku="box_v1",
        imu_stream=[
            ImuSample(
                logger_timestamp_us=1,
                received_sequence=1,
                accel_x_mps2=0.0,
                accel_y_mps2=0.0,
                accel_z_mps2=-9.81,
                gyro_x_rads=0.0,
                gyro_y_rads=0.0,
                gyro_z_rads=0.01,
            )
        ],
    )
    data = json.loads(doc.model_dump_json())
    restored = RawSessionStreamsDocument.model_validate(data)
    assert len(restored.imu_stream) == 1
    assert restored.imu_stream[0].gyro_z_rads == 0.01


def test_hardware_pipeline_enabled_from_manifest():
    m = RawSessionManifest(
        session_id="s",
        owner_user_id="u",
        device_id="d",
        hardware_sku="box_v1",
    )
    assert hardware_pipeline_enabled(m) is True
    m2 = RawSessionManifest(session_id="s", owner_user_id="u", device_id="d", context_metadata={"hardware_sku": "box_pro"})
    assert hardware_pipeline_enabled(m2) is True
    m3 = RawSessionManifest(session_id="s", owner_user_id="u", device_id="d")
    assert hardware_pipeline_enabled(m3) is False


def test_hardware_pipeline_stub_merges_into_sync_report():
    manifest = RawSessionManifest(
        session_id="s",
        owner_user_id="u",
        device_id="d",
        hardware_sku="box_v1",
    )
    hw = run_hardware_pipeline_stub(manifest, [])
    merged = merge_sync_report({"hz": 50}, hw)
    assert merged["hz"] == 50
    assert "hardware_pipeline" in merged
    assert len(merged["hardware_pipeline"]["stages"]) == 15

