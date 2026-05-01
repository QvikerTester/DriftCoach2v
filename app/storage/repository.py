from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.db.base import SessionLocal
from app.db.models import (
    AnalysisPayloadORM,
    AnalysisRunORM,
    CalibrationORM,
    CarORM,
    CoachingORM,
    DeadLetterORM,
    DriftEventORM,
    FeatureORM,
    IngestedChunkORM,
    MaintenanceORM,
    RawChunkORM,
    RawSessionORM,
    SessionORM,
    SetupPresetORM,
    TelemetryPointORM,
    TrackMapVersionORM,
    VehicleProfileORM,
    RefreshTokenORM,
    UserORM,
    UserActionTokenORM,
)
from app.models.contracts import CoachingOutput, DriftEvent, FeatureVector, TelemetryPoint
from app.models.domain import CalibrationState, CarProfile, MaintenanceLog, SessionRecord, SetupPreset
from app.models.postsession import AnalysisResultPayload, AnalysisStatus, MapLifecycle, RawChunkManifest, RawSessionManifest
from app.models.vehicle_profile import VehicleProfile


class SqlRepository:
    @staticmethod
    def _state_value(state) -> str:
        return state.value if hasattr(state, "value") else str(state)

    def upsert_session(self, record: SessionRecord) -> None:
        with SessionLocal() as db:
            existing = db.get(SessionORM, record.session_id)
            if existing is None:
                existing = SessionORM(
                    session_id=record.session_id,
                    owner_user_id=record.owner_user_id,
                    driver_id=record.driver_id,
                    car_id=record.car_id,
                    state=self._state_value(record.state),
                    created_at=record.created_at,
                    updated_at=record.updated_at,
                )
                db.add(existing)
            else:
                existing.owner_user_id = record.owner_user_id
                existing.driver_id = record.driver_id
                existing.car_id = record.car_id
                existing.state = self._state_value(record.state)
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
                owner_user_id=row.owner_user_id,
                car_id=row.car_id,
                state=row.state,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )

    def get_session_owned_by(self, session_id: str, user_id: str) -> SessionRecord | None:
        session = self.get_session(session_id)
        if session is None:
            return None
        if session.owner_user_id != user_id:
            return None
        return session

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
                        t_wall_ms=p.t_wall_ms,
                        t_monotonic_ns=p.t_monotonic_ns,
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
                    t_wall_ms=r.t_wall_ms,
                    t_monotonic_ns=r.t_monotonic_ns,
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
                    owner_user_id=r.owner_user_id,
                    car_id=r.car_id,
                    state=r.state,
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                )
                for r in rows
            ]

    # ---------- raw session / blob manifest ----------
    def upsert_raw_session_manifest(self, manifest: RawSessionManifest) -> None:
        with SessionLocal() as db:
            existing = db.get(RawSessionORM, manifest.session_id)
            if existing is None:
                existing = RawSessionORM(
                    session_id=manifest.session_id,
                    owner_user_id=manifest.owner_user_id,
                    device_id=manifest.device_id,
                    calibration_snapshot=manifest.calibration_snapshot,
                    context_metadata=manifest.context_metadata,
                    upload_completed_at=manifest.upload_completed_at,
                    created_at=self.now(),
                    hardware_sku=manifest.hardware_sku,
                    vehicle_profile_id=manifest.vehicle_profile_id,
                    decoder_version=manifest.decoder_version,
                )
                db.add(existing)
            else:
                existing.owner_user_id = manifest.owner_user_id
                existing.device_id = manifest.device_id
                existing.calibration_snapshot = manifest.calibration_snapshot
                existing.context_metadata = manifest.context_metadata
                existing.upload_completed_at = manifest.upload_completed_at
                existing.hardware_sku = manifest.hardware_sku
                existing.vehicle_profile_id = manifest.vehicle_profile_id
                existing.decoder_version = manifest.decoder_version
            db.commit()

    def replace_raw_chunks(self, session_id: str, chunks: list[RawChunkManifest]) -> None:
        with SessionLocal() as db:
            db.execute(delete(RawChunkORM).where(RawChunkORM.session_id == session_id))
            db.add_all(
                [
                    RawChunkORM(
                        session_id=session_id,
                        chunk_id=c.chunk_id,
                        object_key=c.object_key,
                        checksum_sha256=c.checksum_sha256,
                        byte_size=c.byte_size,
                        content_type=c.content_type,
                        sample_count=c.sample_count,
                        created_at=self.now(),
                    )
                    for c in chunks
                ]
            )
            db.commit()

    def get_raw_session_manifest(self, session_id: str) -> RawSessionManifest | None:
        with SessionLocal() as db:
            session = db.get(RawSessionORM, session_id)
            if session is None:
                return None
            chunks = db.scalars(select(RawChunkORM).where(RawChunkORM.session_id == session_id)).all()
            return RawSessionManifest(
                session_id=session.session_id,
                owner_user_id=session.owner_user_id,
                device_id=session.device_id,
                calibration_snapshot=session.calibration_snapshot or {},
                context_metadata=session.context_metadata or {},
                chunks=[
                    RawChunkManifest(
                        chunk_id=c.chunk_id,
                        object_key=c.object_key,
                        checksum_sha256=c.checksum_sha256,
                        byte_size=c.byte_size,
                        content_type=c.content_type,
                        sample_count=c.sample_count,
                    )
                    for c in chunks
                ],
                upload_completed_at=session.upload_completed_at,
                hardware_sku=getattr(session, "hardware_sku", None),
                vehicle_profile_id=getattr(session, "vehicle_profile_id", None),
                decoder_version=getattr(session, "decoder_version", None),
            )

    # ---------- map lifecycle ----------
    def upsert_track_map(
        self,
        map_version_id: str,
        owner_user_id: str,
        track_id: str,
        lifecycle: str,
        geometry_ref: str,
        quality_summary: dict,
        parent_version_id: str | None = None,
    ) -> None:
        with SessionLocal() as db:
            existing = db.get(TrackMapVersionORM, map_version_id)
            if existing is None:
                db.add(
                    TrackMapVersionORM(
                        map_version_id=map_version_id,
                        owner_user_id=owner_user_id,
                        track_id=track_id,
                        lifecycle=lifecycle,
                        geometry_ref=geometry_ref,
                        quality_summary=quality_summary,
                        parent_version_id=parent_version_id,
                        created_at=self.now(),
                        updated_at=self.now(),
                    )
                )
            else:
                existing.lifecycle = lifecycle
                existing.geometry_ref = geometry_ref
                existing.quality_summary = quality_summary
                existing.parent_version_id = parent_version_id
                existing.updated_at = self.now()
            db.commit()

    def get_track_map(self, map_version_id: str) -> TrackMapVersionORM | None:
        with SessionLocal() as db:
            return db.get(TrackMapVersionORM, map_version_id)

    def list_track_maps_for_user(self, owner_user_id: str) -> list[dict]:
        with SessionLocal() as db:
            rows = db.scalars(
                select(TrackMapVersionORM).where(TrackMapVersionORM.owner_user_id == owner_user_id)
            ).all()
            return [
                {
                    "map_version_id": r.map_version_id,
                    "track_id": r.track_id,
                    "lifecycle": r.lifecycle,
                    "quality_summary": r.quality_summary or {},
                    "geometry_ref": r.geometry_ref,
                    "parent_version_id": r.parent_version_id,
                }
                for r in rows
            ]

    def promote_track_map(self, owner_user_id: str, map_version_id: str) -> bool:
        with SessionLocal() as db:
            target = db.get(TrackMapVersionORM, map_version_id)
            if target is None:
                return False
            if target.owner_user_id != owner_user_id:
                return False
            previous_active = db.scalars(
                select(TrackMapVersionORM).where(
                    TrackMapVersionORM.owner_user_id == owner_user_id,
                    TrackMapVersionORM.track_id == target.track_id,
                    TrackMapVersionORM.lifecycle == MapLifecycle.ACTIVE.value,
                )
            ).all()
            for row in previous_active:
                if row.map_version_id != map_version_id:
                    row.lifecycle = MapLifecycle.SUPERSEDED.value
                    row.updated_at = self.now()
            target.lifecycle = MapLifecycle.ACTIVE.value
            target.updated_at = self.now()
            db.commit()
            return True

    def set_track_map_lifecycle(self, owner_user_id: str, map_version_id: str, lifecycle: str) -> bool:
        with SessionLocal() as db:
            target = db.get(TrackMapVersionORM, map_version_id)
            if target is None or target.owner_user_id != owner_user_id:
                return False
            target.lifecycle = lifecycle
            target.updated_at = self.now()
            db.commit()
            return True

    # ---------- analysis lifecycle ----------
    def create_analysis_run(
        self,
        analysis_id: str,
        session_id: str,
        owner_user_id: str,
        map_version_id: str,
        analyzer_version: str,
        best_run_policy_id: str = "best_run_policy_v1",
    ) -> None:
        with SessionLocal() as db:
            db.add(
                AnalysisRunORM(
                    analysis_id=analysis_id,
                    session_id=session_id,
                    owner_user_id=owner_user_id,
                    map_version_id=map_version_id,
                    analyzer_version=analyzer_version,
                    status=AnalysisStatus.QUEUED.value,
                    failure_code=None,
                    job_id=None,
                    sync_report={},
                    best_run_policy_id=best_run_policy_id,
                    started_at=None,
                    finished_at=None,
                    created_at=self.now(),
                )
            )
            db.commit()

    def set_analysis_job(self, analysis_id: str, job_id: str | None = None) -> None:
        with SessionLocal() as db:
            row = db.get(AnalysisRunORM, analysis_id)
            if row is None:
                return
            row.job_id = job_id
            db.commit()

    def set_analysis_status(
        self,
        analysis_id: str,
        status: AnalysisStatus,
        failure_code: str | None = None,
        sync_report: dict | None = None,
    ) -> None:
        with SessionLocal() as db:
            row = db.get(AnalysisRunORM, analysis_id)
            if row is None:
                return
            row.status = status.value
            row.failure_code = failure_code
            if sync_report is not None:
                row.sync_report = sync_report
            if status == AnalysisStatus.RUNNING:
                row.started_at = self.now()
            if status in {AnalysisStatus.SUCCEEDED, AnalysisStatus.FAILED, AnalysisStatus.CANCELLED}:
                row.finished_at = self.now()
            db.commit()

    def save_analysis_payload(self, payload: AnalysisResultPayload) -> None:
        with SessionLocal() as db:
            existing = db.get(AnalysisPayloadORM, payload.analysis_id)
            value = payload.model_dump()
            if existing is None:
                db.add(
                    AnalysisPayloadORM(
                        analysis_id=payload.analysis_id,
                        session_id=payload.session_id,
                        payload=value,
                        created_at=self.now(),
                        updated_at=self.now(),
                    )
                )
            else:
                existing.payload = value
                existing.updated_at = self.now()
            db.commit()

    def get_analysis_run(self, analysis_id: str) -> dict | None:
        with SessionLocal() as db:
            row = db.get(AnalysisRunORM, analysis_id)
            if row is None:
                return None
            return {
                "analysis_id": row.analysis_id,
                "session_id": row.session_id,
                "owner_user_id": row.owner_user_id,
                "map_version_id": row.map_version_id,
                "analyzer_version": row.analyzer_version,
                "status": row.status,
                "failure_code": row.failure_code,
                "job_id": row.job_id,
                "sync_report": row.sync_report or {},
                "best_run_policy_id": row.best_run_policy_id,
                "started_at": row.started_at,
                "finished_at": row.finished_at,
                "created_at": row.created_at,
            }

    def get_analysis_payload(self, analysis_id: str) -> AnalysisResultPayload | None:
        with SessionLocal() as db:
            row = db.get(AnalysisPayloadORM, analysis_id)
            if row is None:
                return None
            return AnalysisResultPayload.model_validate(row.payload)

    def list_analyses_for_session(self, session_id: str, owner_user_id: str) -> list[dict]:
        with SessionLocal() as db:
            rows = db.scalars(
                select(AnalysisRunORM).where(
                    AnalysisRunORM.session_id == session_id,
                    AnalysisRunORM.owner_user_id == owner_user_id,
                )
            ).all()
            return [
                {
                    "analysis_id": r.analysis_id,
                    "status": r.status,
                    "failure_code": r.failure_code,
                    "map_version_id": r.map_version_id,
                    "analyzer_version": r.analyzer_version,
                    "created_at": r.created_at,
                    "started_at": r.started_at,
                    "finished_at": r.finished_at,
                }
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

    def upsert_vehicle_profile(self, profile: VehicleProfile, owner_user_id: str) -> None:
        now = self.now()
        with SessionLocal() as db:
            existing = db.get(VehicleProfileORM, profile.profile_id)
            payload = {
                "owner_user_id": owner_user_id,
                "make": profile.make,
                "model": profile.model,
                "year_min": profile.year_min,
                "year_max": profile.year_max,
                "bus_speed_kbps": profile.bus_speed_kbps,
                "decoder_version": profile.decoder_version,
                "signal_definitions": [s.model_dump() for s in profile.signal_definitions],
                "extra": dict(profile.extra),
                "updated_at": now,
            }
            if existing is None:
                db.add(
                    VehicleProfileORM(
                        profile_id=profile.profile_id,
                        created_at=now,
                        **payload,
                    )
                )
            else:
                if existing.owner_user_id != owner_user_id:
                    db.rollback()
                    raise ValueError("vehicle_profile_owner_mismatch")
                for k, v in payload.items():
                    setattr(existing, k, v)
            db.commit()

    def get_vehicle_profile(self, profile_id: str) -> VehicleProfile | None:
        with SessionLocal() as db:
            row = db.get(VehicleProfileORM, profile_id)
            if row is None:
                return None
            from app.models.vehicle_profile import CanSignalDefinition

            return VehicleProfile(
                profile_id=row.profile_id,
                make=row.make,
                model=row.model,
                year_min=row.year_min,
                year_max=row.year_max,
                bus_speed_kbps=row.bus_speed_kbps,
                decoder_version=row.decoder_version,
                signal_definitions=[CanSignalDefinition(**s) for s in (row.signal_definitions or [])],
                extra=dict(row.extra or {}),
            )

    def get_vehicle_profile_owned(self, profile_id: str, owner_user_id: str) -> VehicleProfile | None:
        with SessionLocal() as db:
            row = db.get(VehicleProfileORM, profile_id)
            if row is None or row.owner_user_id != owner_user_id:
                return None
            from app.models.vehicle_profile import CanSignalDefinition

            return VehicleProfile(
                profile_id=row.profile_id,
                make=row.make,
                model=row.model,
                year_min=row.year_min,
                year_max=row.year_max,
                bus_speed_kbps=row.bus_speed_kbps,
                decoder_version=row.decoder_version,
                signal_definitions=[CanSignalDefinition(**s) for s in (row.signal_definitions or [])],
                extra=dict(row.extra or {}),
            )

    def list_vehicle_profiles_for_user(self, owner_user_id: str) -> list[VehicleProfile]:
        with SessionLocal() as db:
            rows = db.scalars(select(VehicleProfileORM).where(VehicleProfileORM.owner_user_id == owner_user_id)).all()
            from app.models.vehicle_profile import CanSignalDefinition

            out: list[VehicleProfile] = []
            for row in rows:
                out.append(
                    VehicleProfile(
                        profile_id=row.profile_id,
                        make=row.make,
                        model=row.model,
                        year_min=row.year_min,
                        year_max=row.year_max,
                        bus_speed_kbps=row.bus_speed_kbps,
                        decoder_version=row.decoder_version,
                        signal_definitions=[CanSignalDefinition(**s) for s in (row.signal_definitions or [])],
                        extra=dict(row.extra or {}),
                    )
                )
            return out

    def stats_overview(self) -> dict[str, int]:
        with SessionLocal() as db:
            total_users = len(db.scalars(select(UserORM.user_id)).all())
            total_sessions = len(db.scalars(select(SessionORM.session_id)).all())
            total_cars = len(db.scalars(select(CarORM.car_id)).all())
            dead_letters = len(db.scalars(select(DeadLetterORM.id)).all())
            maps = len(db.scalars(select(TrackMapVersionORM.map_version_id)).all())
            analyses = len(db.scalars(select(AnalysisRunORM.analysis_id)).all())
            vehicle_profiles = len(db.scalars(select(VehicleProfileORM.profile_id)).all())
        return {
            "users": total_users,
            "sessions": total_sessions,
            "cars": total_cars,
            "dead_letters": dead_letters,
            "maps": maps,
            "analyses": analyses,
            "vehicle_profiles": vehicle_profiles,
        }

    def now(self) -> datetime:
        return datetime.utcnow()


repo = SqlRepository()
