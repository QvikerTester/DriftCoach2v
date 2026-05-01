"""DBC-like vehicle CAN profiles: decoding metadata without hardcoding a single chassis."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator


class CanSignalDefinition(BaseModel):
    """Simplified DBC-style signal bound to a CAN id."""

    name: str
    can_id: int = Field(ge=0)
    start_bit: int = Field(ge=0, le=63)
    length_bits: int = Field(ge=1, le=64)
    byte_order: str = "little_endian"
    signed: bool = False
    factor: float = 1.0
    offset: float = 0.0
    unit: str = ""
    comment: str | None = None


class VehicleProfile(BaseModel):
    profile_id: str
    make: str
    model: str
    year_min: int = Field(ge=1900, le=2100)
    year_max: int = Field(ge=1900, le=2100)
    bus_speed_kbps: int = Field(default=500, ge=125, le=1000)
    decoder_version: str = "decoder_v0"
    signal_definitions: list[CanSignalDefinition] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_year_range(self) -> VehicleProfile:
        if self.year_max < self.year_min:
            raise ValueError("year_max must be >= year_min")
        return self
