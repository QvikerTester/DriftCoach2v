import os

from pydantic import BaseModel, Field


def _csv_keys(env_name: str) -> tuple[str, ...]:
    raw = os.getenv(env_name, "")
    return tuple(k.strip() for k in raw.split(",") if k.strip())


class Settings(BaseModel):
    app_name: str = "Drift Coach Backend"
    api_prefix: str = "/api/v1"
    ai_timeout_seconds: int = 45
    ai_retries: int = 3
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./driftcoach.db")
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    celery_task_always_eager: bool = os.getenv("CELERY_TASK_ALWAYS_EAGER", "false").lower() == "true"
    jwt_secret: str = os.getenv("JWT_SECRET", "change-me-in-production")
    jwt_algorithm: str = "HS256"
    jwt_exp_minutes: int = int(os.getenv("JWT_EXP_MINUTES", "120"))
    bootstrap_admin_email: str = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "admin@driftcoach.local")
    bootstrap_admin_password: str = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "Admin123!")
    hardware_device_api_keys: tuple[str, ...] = Field(default_factory=lambda: _csv_keys("HARDWARE_DEVICE_API_KEYS"))
    hardware_ingest_user_id: str | None = os.getenv("HARDWARE_INGEST_USER_ID") or None
    hardware_ota_manifest_url: str | None = os.getenv("HARDWARE_OTA_MANIFEST_URL") or None
    hardware_storage_high_endurance: bool = os.getenv("HARDWARE_STORAGE_HIGH_ENDURANCE", "false").lower() == "true"
    mobile_app_api_keys: tuple[str, ...] = Field(default_factory=lambda: _csv_keys("MOBILE_APP_API_KEYS"))
    mobile_ai_force_timeout: bool = os.getenv("MOBILE_AI_FORCE_TIMEOUT", "false").lower() == "true"

    def hardware_device_key_valid(self, key: str | None) -> bool:
        if not key or not self.hardware_device_api_keys:
            return False
        return key in self.hardware_device_api_keys

    def mobile_app_key_valid(self, key: str | None) -> bool:
        if not key or not self.mobile_app_api_keys:
            return False
        return key in self.mobile_app_api_keys


settings = Settings()
