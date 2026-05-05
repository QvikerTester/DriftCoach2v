from sqlalchemy import inspect, text

from app.core.config import settings
from app.db.base import Base, engine


def init_db() -> None:
    from app.db import models  # noqa: F401

    # Schema changes are managed via Alembic migrations.
    # Keep create_all only for local sqlite bootstrapping convenience.
    if settings.database_url.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        dialect = conn.dialect.name
        if dialect == "postgresql":
            insp = inspect(conn)
            try:
                # Optional TimescaleDB setup when extension is available.
                if insp.has_table("telemetry_points"):
                    conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb"))
                    conn.execute(
                        text(
                            "SELECT create_hypertable('telemetry_points', 'ts_ms', if_not_exists => TRUE, migrate_data => TRUE)"
                        )
                    )
            except Exception:
                # Keep boot resilient even if TimescaleDB isn't installed.
                pass
