import os

from pydantic import BaseModel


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


settings = Settings()
