from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import require_permission
from app.models.domain import CarProfile, MaintenanceLog, SetupPreset
from app.storage.repository import repo

router = APIRouter(prefix="/garage", tags=["garage"])


class CreateCarRequest(BaseModel):
    car_id: str
    owner_driver_id: str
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


@router.post("/cars")
def create_car(payload: CreateCarRequest, _user=Depends(require_permission("garage:manage"))) -> dict[str, object]:
    car = CarProfile(**payload.model_dump())
    repo.save_car(car)
    return {"status": "created", "car": car.model_dump()}


@router.get("/cars/{car_id}")
def get_car(car_id: str, _user=Depends(require_permission("garage:manage"))) -> dict[str, object]:
    car = repo.get_car(car_id)
    if car is None:
        return {"status": "not_found", "car_id": car_id}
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
