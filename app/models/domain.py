from datetime import datetime

from pydantic import BaseModel, Field

from app.models.contracts import SessionState


class CalibrationState(BaseModel):
    device_id: str
    mount_orientation: str
    imu_zeroed: bool = False
    obd2_capabilities: list[str] = Field(default_factory=list)
    updated_at: datetime


class SessionRecord(BaseModel):
    session_id: str
    driver_id: str
    owner_user_id: str | None = None
    car_id: str | None = None
    state: SessionState = SessionState.PRECHECK
    created_at: datetime
    updated_at: datetime


class CarProfile(BaseModel):
    car_id: str
    owner_driver_id: str
    nickname: str
    make: str
    model: str
    year: int
    drivetrain: str
    mods: list[str] = Field(default_factory=list)


class SetupPreset(BaseModel):
    preset_id: str
    car_id: str
    track_id: str
    tire_pressure_front_psi: float
    tire_pressure_rear_psi: float
    notes: str = ""


class MaintenanceLog(BaseModel):
    entry_id: str
    car_id: str
    event_type: str
    odometer_km: int
    notes: str
    occurred_at: datetime
