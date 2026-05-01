"""Append-only NDJSON logger aligned with `app.models.raw_streams`.

This module does not talk to SPI/UART hardware; integrate `spidev`/serial in your Pi image.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TextIO

from app.models.raw_streams import (
    GnssSample,
    ImuSample,
    RawSessionStreamsDocument,
)


class NdjsonRawRecorder:
    def __init__(self, path: Path, session_id: str, chunk_id: str, hardware_sku: str) -> None:
        self.path = path
        self.session_id = session_id
        self.chunk_id = chunk_id
        self.hardware_sku = hardware_sku
        self._fh: TextIO | None = None
        self._seq = 0
        self._start_us = int(time.time() * 1_000_000)

    def __enter__(self) -> NdjsonRawRecorder:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.path.open("a", encoding="utf-8")
        return self

    def __exit__(self, *args: object) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None

    def _logger_us(self) -> int:
        return int(time.time() * 1_000_000)

    def write_gnss(self, sample: GnssSample) -> None:
        self._write("gnss", sample.model_dump())

    def write_imu(self, sample: ImuSample) -> None:
        self._write("imu", sample.model_dump())

    def _write(self, stream: str, row: dict) -> None:
        if not self._fh:
            raise RuntimeError("Recorder not opened")
        self._seq += 1
        self._fh.write(json.dumps({"stream": stream, "row": row}) + "\n")
        self._fh.flush()

    def finalize_document_skeleton(self) -> RawSessionStreamsDocument:
        """Build an empty structured document; replay NDJSON to fill streams in post-process."""
        return RawSessionStreamsDocument(
            session_id=self.session_id,
            chunk_id=self.chunk_id,
            hardware_sku=self.hardware_sku,
            session_start_logger_us=self._start_us,
        )


def main() -> None:
    out = Path("/tmp/driftcoach_raw.ndjson")
    now = int(time.time() * 1_000_000)
    with NdjsonRawRecorder(out, session_id="demo-session", chunk_id="chunk-0", hardware_sku="box_v1") as rec:
        rec.write_imu(
            ImuSample(
                logger_timestamp_us=now,
                received_sequence=1,
                accel_x_mps2=0.0,
                accel_y_mps2=0.0,
                accel_z_mps2=-9.81,
                gyro_x_rads=0.0,
                gyro_y_rads=0.0,
                gyro_z_rads=0.0,
                sensor_timestamp_us=now,
            )
        )
        rec.write_gnss(
            GnssSample(
                logger_timestamp_us=now + 1000,
                received_sequence=2,
                lat=52.0,
                lon=4.0,
                ground_speed_mps=0.0,
                course_over_ground_deg=0.0,
                horizontal_accuracy_m=2.0,
                fix_type="3d",
                satellite_count=12,
                sensor_timestamp_us=now + 1000,
            )
        )
    print(f"wrote samples to {out}")


if __name__ == "__main__":
    main()
