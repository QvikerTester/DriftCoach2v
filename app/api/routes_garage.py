from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import require_permission
from app.models.domain import CarProfile, MaintenanceLog, SetupPreset
from app.models.vehicle_profile import CanSignalDefinition, VehicleProfile
from app.storage.repository import repo

router = APIRouter(prefix="/garage", tags=["garage"])


class CreateCarRequest(BaseModel):
    car_id: str
    nickname: str
    make: str
    model: str
    year: int
    drivetrain: str
    mods: list[str] = []


class CreateSetupRequest(BaseModel):
    preset_id: str
    car_id: str
    track_id: str
    tire_pressure_front_psi: float
    tire_pressure_rear_psi: float
    notes: str = ""


class CreateMaintenanceRequest(BaseModel):
    entry_id: str
    car_id: str
    event_type: str
    odometer_km: int
    notes: str


class UpsertVehicleProfileRequest(BaseModel):
    profile_id: str
    make: str
    model: str
    year_min: int = Field(ge=1900, le=2100)
    year_max: int = Field(ge=1900, le=2100)
    bus_speed_kbps: int = Field(default=500, ge=125, le=1000)
    decoder_version: str = "decoder_v0"
    signal_definitions: list[CanSignalDefinition] = Field(default_factory=list)
    extra: dict = Field(default_factory=dict)


@router.post("/cars")
def create_car(payload: CreateCarRequest, _user=Depends(require_permission("garage:manage"))) -> dict[str, object]:
    car = CarProfile(owner_driver_id=_user.user_id, **payload.model_dump())
    repo.save_car(car)
    return {"status": "created", "car": car.model_dump()}


@router.get("/cars/{car_id}")
def get_car(car_id: str, _user=Depends(require_permission("garage:manage"))) -> dict[str, object]:
    car = repo.get_car(car_id)
    if car is None:
        return {"status": "not_found", "car_id": car_id}
    if _user.role != "admin" and car.owner_driver_id != _user.user_id:
        return {"status": "forbidden", "car_id": car_id}
    return {"status": "ok", "car": car.model_dump()}


@router.post("/setups")
def create_setup(payload: CreateSetupRequest, _user=Depends(require_permission("garage:manage"))) -> dict[str, str]:
    preset = SetupPreset(**payload.model_dump())
    repo.save_setup(preset)
    return {"status": "created", "preset_id": payload.preset_id}


@router.get("/cars/{car_id}/setups")
def list_setups(car_id: str, _user=Depends(require_permission("garage:manage"))) -> dict[str, object]:
    return {"car_id": car_id, "setups": [s.model_dump() for s in repo.list_setups(car_id)]}


@router.post("/maintenance")
def add_maintenance(payload: CreateMaintenanceRequest, _user=Depends(require_permission("garage:manage"))) -> dict[str, str]:
    record = MaintenanceLog(
        **payload.model_dump(),
        occurred_at=datetime.utcnow(),
    )
    repo.save_maintenance(record)
    return {"status": "created", "entry_id": record.entry_id}


@router.get("/cars/{car_id}/maintenance")
def list_maintenance(car_id: str, _user=Depends(require_permission("garage:manage"))) -> dict[str, object]:
    return {"car_id": car_id, "entries": [m.model_dump() for m in repo.list_maintenance(car_id)]}


@router.get("/cars/{car_id}/insights")
def setup_performance_insights(car_id: str, _user=Depends(require_permission("garage:manage"))) -> dict[str, object]:
    related_sessions = repo.list_sessions_by_car(car_id)
    if not related_sessions:
        return {"car_id": car_id, "insights": ["No linked sessions yet."]}
    insight = f"{len(related_sessions)} sessions linked; compare setup presets against weakest sector stability."
    return {"car_id": car_id, "insights": [insight]}


@router.put("/vehicle-profiles")
def upsert_vehicle_profile(
    payload: UpsertVehicleProfileRequest, _user=Depends(require_permission("garage:manage"))
) -> dict[str, object]:
    profile = VehicleProfile(
        profile_id=payload.profile_id,
        make=payload.make,
        model=payload.model,
        year_min=payload.year_min,
        year_max=payload.year_max,
        bus_speed_kbps=payload.bus_speed_kbps,
        decoder_version=payload.decoder_version,
        signal_definitions=payload.signal_definitions,
        extra=payload.extra,
    )
    try:
        repo.upsert_vehicle_profile(profile, owner_user_id=_user.user_id)
    except ValueError as exc:
        if str(exc) == "vehicle_profile_owner_mismatch":
            raise HTTPException(status_code=403, detail="Vehicle profile is owned by another user.") from exc
        raise
    return {"status": "ok", "profile": profile.model_dump()}


@router.get("/vehicle-profiles")
def list_vehicle_profiles(_user=Depends(require_permission("garage:manage"))) -> dict[str, object]:
    profiles = repo.list_vehicle_profiles_for_user(_user.user_id)
    return {"profiles": [p.model_dump() for p in profiles]}


@router.get("/vehicle-profiles/{profile_id}")
def get_vehicle_profile(profile_id: str, _user=Depends(require_permission("garage:manage"))) -> dict[str, object]:
    profile = repo.get_vehicle_profile_owned(profile_id, owner_user_id=_user.user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Vehicle profile not found.")
    return {"profile": profile.model_dump()}
