from sqlalchemy import text

from app.db.base import Base, engine


def init_db() -> None:
    from app.db import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        dialect = conn.dialect.name
        if dialect == "postgresql":
            try:
                # Optional TimescaleDB setup when extension is available.
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb"))
                conn.execute(
                    text(
                        "SELECT create_hypertable('telemetry_points', 'ts_ms', if_not_exists => TRUE, migrate_data => TRUE)"
                    )
                )
            except Exception:
                # Keep boot resilient even if TimescaleDB isn't installed.
                pass
