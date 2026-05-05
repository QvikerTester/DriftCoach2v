import os

from pydantic import BaseModel, Field


def _csv_keys(env_name: str) -> tuple[str, ...]:
    raw = os.getenv(env_name, "")
    return tuple(k.strip() for k in raw.split(",") if k.strip())


def _as_bool(env_name: str, default: bool = False) -> bool:
    raw = os.getenv(env_name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Settings(BaseModel):
    app_name: str = "Drift Coach Backend"
    api_prefix: str = "/api/v1"
    app_env: str = os.getenv("APP_ENV", os.getenv("ENV", "development")).strip().lower()
    ai_timeout_seconds: int = 45
    ai_retries: int = 3
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./driftcoach.db")
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    celery_task_always_eager: bool = _as_bool("CELERY_TASK_ALWAYS_EAGER", default=False)
    jwt_secret: str = os.getenv("JWT_SECRET", "dev-insecure-jwt-secret")
    jwt_algorithm: str = "HS256"
    jwt_exp_minutes: int = int(os.getenv("JWT_EXP_MINUTES", "120"))
    jwt_refresh_exp_days: int = int(os.getenv("JWT_REFRESH_EXP_DAYS", "30"))
    jwt_issuer: str = os.getenv("JWT_ISSUER", "driftcoach-backend")
    cors_allowed_origins: tuple[str, ...] = Field(default_factory=lambda: _csv_keys("CORS_ALLOWED_ORIGINS"))
    mobile_allow_unauthenticated: bool = _as_bool("MOBILE_ALLOW_UNAUTHENTICATED", default=True)
    auth_expose_action_tokens: bool = _as_bool("AUTH_EXPOSE_ACTION_TOKENS", default=True)
    bootstrap_admin_enabled: bool = _as_bool("BOOTSTRAP_ADMIN_ENABLED", default=True)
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

    @property
    def is_production(self) -> bool:
        return self.app_env in {"production", "prod"}

    def validate_production(self) -> None:
        if not self.is_production:
            return
        if self.jwt_secret in {"", "change-me-in-production", "dev-insecure-jwt-secret"} or len(self.jwt_secret) < 24:
            raise RuntimeError("JWT_SECRET must be set to a strong value in production.")
        if not self.database_url:
            raise RuntimeError("DATABASE_URL is required in production.")
        if not self.redis_url:
            raise RuntimeError("REDIS_URL is required in production.")
        if self.bootstrap_admin_enabled and (
            self.bootstrap_admin_password == "Admin123!" or len(self.bootstrap_admin_password) < 12
        ):
            raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD must be set to a strong value in production.")
        if self.mobile_allow_unauthenticated:
            raise RuntimeError("MOBILE_ALLOW_UNAUTHENTICATED must be false in production.")
        if self.auth_expose_action_tokens:
            raise RuntimeError("AUTH_EXPOSE_ACTION_TOKENS must be false in production.")


settings = Settings()
