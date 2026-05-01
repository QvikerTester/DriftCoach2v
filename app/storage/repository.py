from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.db.base import SessionLocal
from app.db.models import (
    CalibrationORM,
    CarORM,
    CoachingORM,
    DeadLetterORM,
    DriftEventORM,
    FeatureORM,
    IngestedChunkORM,
    MaintenanceORM,
    SessionORM,
    SetupPresetORM,
    TelemetryPointORM,
    RefreshTokenORM,
    UserORM,
    UserActionTokenORM,
)
from app.models.contracts import CoachingOutput, DriftEvent, FeatureVector, TelemetryPoint
from app.models.domain import CalibrationState, CarProfile, MaintenanceLog, SessionRecord, SetupPreset


class SqlRepository:
    def upsert_session(self, record: SessionRecord) -> None:
        with SessionLocal() as db:
            existing = db.get(SessionORM, record.session_id)
            if existing is None:
                existing = SessionORM(
                    session_id=record.session_id,
                    driver_id=record.driver_id,
                    car_id=record.car_id,
                    state=record.state.value,
                    created_at=record.created_at,
                    updated_at=record.updated_at,
                )
                db.add(existing)
            else:
                existing.driver_id = record.driver_id
                existing.car_id = record.car_id
                existing.state = record.state.value
                existing.updated_at = record.updated_at
            db.commit()

    def get_session(self, session_id: str) -> SessionRecord | None:
        with SessionLocal() as db:
            row = db.get(SessionORM, session_id)
            if row is None:
                return None
            return SessionRecord(
                session_id=row.session_id,
                driver_id=row.driver_id,
                car_id=row.car_id,
                state=row.state,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )

    def save_chunk_if_new(self, chunk_key: str, session_id: str, points: list[TelemetryPoint]) -> bool:
        _, chunk_id = chunk_key.split(":", maxsplit=1)
        with SessionLocal() as db:
            marker = IngestedChunkORM(session_id=session_id, chunk_id=chunk_id, created_at=self.now())
            db.add(marker)
            try:
                db.flush()
            except IntegrityError:
                db.rollback()
                return False
            db.add_all(
                [
                    TelemetryPointORM(
                        session_id=session_id,
                        chunk_id=chunk_id,
                        sequence_id=p.sequence_id,
                        ts_ms=p.ts_ms,
                        lat=p.lat,
                        lng=p.lng,
                        speed_kmh=p.speed_kmh,
                        yaw_rate_dps=p.yaw_rate_dps,
                        lateral_g=p.lateral_g,
                        longitudinal_g=p.longitudinal_g,
                        rpm=p.rpm,
                        throttle_pct=p.throttle_pct,
                        coolant_c=p.coolant_c,
                    )
                    for p in points
                ]
            )
            db.commit()
            return True

    def get_points(self, session_id: str) -> list[TelemetryPoint]:
        with SessionLocal() as db:
            rows = db.scalars(
                select(TelemetryPointORM)
                .where(TelemetryPointORM.session_id == session_id)
                .order_by(TelemetryPointORM.sequence_id.asc())
            ).all()
            return [
                TelemetryPoint(
                    sequence_id=r.sequence_id,
                    ts_ms=r.ts_ms,
                    lat=r.lat,
                    lng=r.lng,
                    speed_kmh=r.speed_kmh,
                    yaw_rate_dps=r.yaw_rate_dps,
                    lateral_g=r.lateral_g,
                    longitudinal_g=r.longitudinal_g,
                    rpm=r.rpm,
                    throttle_pct=r.throttle_pct,
                    coolant_c=r.coolant_c,
                )
                for r in rows
            ]

    def save_calibration(self, calibration: CalibrationState) -> None:
        with SessionLocal() as db:
            existing = db.get(CalibrationORM, calibration.device_id)
            if existing is None:
                existing = CalibrationORM(
                    device_id=calibration.device_id,
                    mount_orientation=calibration.mount_orientation,
                    imu_zeroed=calibration.imu_zeroed,
                    obd2_capabilities=calibration.obd2_capabilities,
                    updated_at=calibration.updated_at,
                )
                db.add(existing)
            else:
                existing.mount_orientation = calibration.mount_orientation
                existing.imu_zeroed = calibration.imu_zeroed
                existing.obd2_capabilities = calibration.obd2_capabilities
                existing.updated_at = calibration.updated_at
            db.commit()

    def set_session_state(self, session_id: str, state: str) -> None:
        with SessionLocal() as db:
            row = db.get(SessionORM, session_id)
            if row is None:
                return
            row.state = state
            row.updated_at = self.now()
            db.commit()

    def save_events(self, session_id: str, events: list[DriftEvent]) -> None:
        with SessionLocal() as db:
            db.execute(delete(DriftEventORM).where(DriftEventORM.session_id == session_id))
            db.add_all(
                [
                    DriftEventORM(
                        session_id=session_id,
                        event_type=e.event_type.value,
                        start_ts_ms=e.start_ts_ms,
                        end_ts_ms=e.end_ts_ms,
                        confidence=e.confidence,
                        metadata_json=e.metadata,
                    )
                    for e in events
                ]
            )
            db.commit()

    def get_events(self, session_id: str) -> list[DriftEvent]:
        with SessionLocal() as db:
            rows = db.scalars(select(DriftEventORM).where(DriftEventORM.session_id == session_id)).all()
            return [
                DriftEvent(
                    session_id=r.session_id,
                    event_type=r.event_type,
                    start_ts_ms=r.start_ts_ms,
                    end_ts_ms=r.end_ts_ms,
                    confidence=r.confidence,
                    metadata=r.metadata_json or {},
                )
                for r in rows
            ]

    def save_features(self, session_id: str, features: list[FeatureVector]) -> None:
        with SessionLocal() as db:
            db.execute(delete(FeatureORM).where(FeatureORM.session_id == session_id))
            db.add_all(
                [
                    FeatureORM(
                        session_id=session_id,
                        sector_id=f.sector_id,
                        avg_speed_kmh=f.avg_speed_kmh,
                        max_yaw_rate_dps=f.max_yaw_rate_dps,
                        avg_lateral_g=f.avg_lateral_g,
                        throttle_smoothness=f.throttle_smoothness,
                        stability_score=f.stability_score,
                    )
                    for f in features
                ]
            )
            db.commit()

    def get_features(self, session_id: str) -> list[FeatureVector]:
        with SessionLocal() as db:
            rows = db.scalars(select(FeatureORM).where(FeatureORM.session_id == session_id)).all()
            return [
                FeatureVector(
                    session_id=r.session_id,
                    sector_id=r.sector_id,
                    avg_speed_kmh=r.avg_speed_kmh,
                    max_yaw_rate_dps=r.max_yaw_rate_dps,
                    avg_lateral_g=r.avg_lateral_g,
                    throttle_smoothness=r.throttle_smoothness,
                    stability_score=r.stability_score,
                )
                for r in rows
            ]

    def save_coaching(self, output: CoachingOutput) -> None:
        with SessionLocal() as db:
            existing = db.get(CoachingORM, output.session_id)
            payload = output.model_dump()
            if existing is None:
                db.add(
                    CoachingORM(
                        session_id=output.session_id,
                        model_version=output.model_version,
                        payload=payload,
                        updated_at=self.now(),
                    )
                )
            else:
                existing.model_version = output.model_version
                existing.payload = payload
                existing.updated_at = self.now()
            db.commit()

    def get_coaching(self, session_id: str) -> CoachingOutput | None:
        with SessionLocal() as db:
            row = db.get(CoachingORM, session_id)
            if row is None:
                return None
            return CoachingOutput.model_validate(row.payload)

    def add_dead_letter(self, session_id: str, error: str) -> None:
        with SessionLocal() as db:
            db.add(DeadLetterORM(session_id=session_id, error=error, created_at=self.now()))
            db.commit()

    def list_dead_letters(self) -> list[dict[str, str]]:
        with SessionLocal() as db:
            rows = db.scalars(select(DeadLetterORM).order_by(DeadLetterORM.id.desc()).limit(100)).all()
            return [{"session_id": r.session_id, "error": r.error} for r in rows]

    def save_car(self, car: CarProfile) -> None:
        with SessionLocal() as db:
            existing = db.get(CarORM, car.car_id)
            if existing is None:
                db.add(
                    CarORM(
                        car_id=car.car_id,
                        owner_driver_id=car.owner_driver_id,
                        nickname=car.nickname,
                        make=car.make,
                        model=car.model,
                        year=car.year,
                        drivetrain=car.drivetrain,
                        mods=car.mods,
                    )
                )
            else:
                existing.owner_driver_id = car.owner_driver_id
                existing.nickname = car.nickname
                existing.make = car.make
                existing.model = car.model
                existing.year = car.year
                existing.drivetrain = car.drivetrain
                existing.mods = car.mods
            db.commit()

    def get_car(self, car_id: str) -> CarProfile | None:
        with SessionLocal() as db:
            row = db.get(CarORM, car_id)
            if row is None:
                return None
            return CarProfile(
                car_id=row.car_id,
                owner_driver_id=row.owner_driver_id,
                nickname=row.nickname,
                make=row.make,
                model=row.model,
                year=row.year,
                drivetrain=row.drivetrain,
                mods=row.mods or [],
            )

    def save_setup(self, setup: SetupPreset) -> None:
        with SessionLocal() as db:
            existing = db.get(SetupPresetORM, setup.preset_id)
            if existing is None:
                db.add(SetupPresetORM(**setup.model_dump()))
            else:
                existing.car_id = setup.car_id
                existing.track_id = setup.track_id
                existing.tire_pressure_front_psi = setup.tire_pressure_front_psi
                existing.tire_pressure_rear_psi = setup.tire_pressure_rear_psi
                existing.notes = setup.notes
            db.commit()

    def list_setups(self, car_id: str) -> list[SetupPreset]:
        with SessionLocal() as db:
            rows = db.scalars(select(SetupPresetORM).where(SetupPresetORM.car_id == car_id)).all()
            return [
                SetupPreset(
                    preset_id=r.preset_id,
                    car_id=r.car_id,
                    track_id=r.track_id,
                    tire_pressure_front_psi=r.tire_pressure_front_psi,
                    tire_pressure_rear_psi=r.tire_pressure_rear_psi,
                    notes=r.notes,
                )
                for r in rows
            ]

    def save_maintenance(self, item: MaintenanceLog) -> None:
        with SessionLocal() as db:
            existing = db.get(MaintenanceORM, item.entry_id)
            if existing is None:
                db.add(MaintenanceORM(**item.model_dump()))
            else:
                existing.car_id = item.car_id
                existing.event_type = item.event_type
                existing.odometer_km = item.odometer_km
                existing.notes = item.notes
                existing.occurred_at = item.occurred_at
            db.commit()

    def list_maintenance(self, car_id: str) -> list[MaintenanceLog]:
        with SessionLocal() as db:
            rows = db.scalars(select(MaintenanceORM).where(MaintenanceORM.car_id == car_id)).all()
            return [
                MaintenanceLog(
                    entry_id=r.entry_id,
                    car_id=r.car_id,
                    event_type=r.event_type,
                    odometer_km=r.odometer_km,
                    notes=r.notes,
                    occurred_at=r.occurred_at,
                )
                for r in rows
            ]

    def list_sessions_by_car(self, car_id: str) -> list[SessionRecord]:
        with SessionLocal() as db:
            rows = db.scalars(select(SessionORM).where(SessionORM.car_id == car_id)).all()
            return [
                SessionRecord(
                    session_id=r.session_id,
                    driver_id=r.driver_id,
                    car_id=r.car_id,
                    state=r.state,
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                )
                for r in rows
            ]

    def create_user(
        self,
        user_id: str,
        email: str,
        password_hash: str,
        display_name: str,
        role: str,
        tier: str,
    ) -> None:
        with SessionLocal() as db:
            db.add(
                UserORM(
                    user_id=user_id,
                    email=email.lower(),
                    password_hash=password_hash,
                    display_name=display_name,
                    role=role,
                    tier=tier,
                    is_active=True,
                    email_verified=False,
                    created_at=self.now(),
                    updated_at=self.now(),
                )
            )
            db.commit()

    def get_user_by_email(self, email: str) -> UserORM | None:
        with SessionLocal() as db:
            return db.scalar(select(UserORM).where(UserORM.email == email.lower()))

    def get_user_by_id(self, user_id: str) -> UserORM | None:
        with SessionLocal() as db:
            return db.get(UserORM, user_id)

    def update_user_tier(self, user_id: str, tier: str) -> None:
        with SessionLocal() as db:
            row = db.get(UserORM, user_id)
            if row is None:
                return
            row.tier = tier
            row.updated_at = self.now()
            db.commit()

    def set_user_email_verified(self, user_id: str, value: bool) -> None:
        with SessionLocal() as db:
            row = db.get(UserORM, user_id)
            if row is None:
                return
            row.email_verified = value
            row.updated_at = self.now()
            db.commit()

    def update_user_password_hash(self, user_id: str, password_hash: str) -> None:
        with SessionLocal() as db:
            row = db.get(UserORM, user_id)
            if row is None:
                return
            row.password_hash = password_hash
            row.updated_at = self.now()
            db.commit()

    def save_refresh_token(self, token_id: str, user_id: str, token_hash: str, expires_at: datetime) -> None:
        with SessionLocal() as db:
            db.add(
                RefreshTokenORM(
                    token_id=token_id,
                    user_id=user_id,
                    token_hash=token_hash,
                    is_revoked=False,
                    expires_at=expires_at,
                    created_at=self.now(),
                )
            )
            db.commit()

    def get_refresh_token(self, token_hash: str) -> RefreshTokenORM | None:
        with SessionLocal() as db:
            return db.scalar(select(RefreshTokenORM).where(RefreshTokenORM.token_hash == token_hash))

    def revoke_refresh_token(self, token_hash: str) -> None:
        with SessionLocal() as db:
            row = db.scalar(select(RefreshTokenORM).where(RefreshTokenORM.token_hash == token_hash))
            if row is None:
                return
            row.is_revoked = True
            db.commit()

    def save_action_token(
        self,
        token_id: str,
        user_id: str,
        action_type: str,
        token_hash: str,
        expires_at: datetime,
    ) -> None:
        with SessionLocal() as db:
            db.add(
                UserActionTokenORM(
                    token_id=token_id,
                    user_id=user_id,
                    action_type=action_type,
                    token_hash=token_hash,
                    is_used=False,
                    expires_at=expires_at,
                    created_at=self.now(),
                )
            )
            db.commit()

    def get_action_token(self, token_hash: str, action_type: str) -> UserActionTokenORM | None:
        with SessionLocal() as db:
            return db.scalar(
                select(UserActionTokenORM).where(
                    UserActionTokenORM.token_hash == token_hash,
                    UserActionTokenORM.action_type == action_type,
                )
            )

    def mark_action_token_used(self, token_id: str) -> None:
        with SessionLocal() as db:
            row = db.get(UserActionTokenORM, token_id)
            if row is None:
                return
            row.is_used = True
            db.commit()

    def stats_overview(self) -> dict[str, int]:
        with SessionLocal() as db:
            total_users = len(db.scalars(select(UserORM.user_id)).all())
            total_sessions = len(db.scalars(select(SessionORM.session_id)).all())
            total_cars = len(db.scalars(select(CarORM.car_id)).all())
            dead_letters = len(db.scalars(select(DeadLetterORM.id)).all())
        return {
            "users": total_users,
            "sessions": total_sessions,
            "cars": total_cars,
            "dead_letters": dead_letters,
        }

    def now(self) -> datetime:
        return datetime.utcnow()


repo = SqlRepository()
