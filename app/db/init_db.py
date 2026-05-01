from sqlalchemy import inspect, text

from app.db.base import Base, engine


def _sqlite_add_column_if_missing(conn, table: str, column: str, ddl: str) -> None:
    insp = inspect(conn)
    cols = {c["name"] for c in insp.get_columns(table)}
    if column not in cols:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))


def init_db() -> None:
    from app.db import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        dialect = conn.dialect.name
        if dialect == "sqlite":
            insp = inspect(conn)
            if insp.has_table("raw_sessions"):
                _sqlite_add_column_if_missing(conn, "raw_sessions", "hardware_sku", "hardware_sku VARCHAR(64)")
                _sqlite_add_column_if_missing(conn, "raw_sessions", "vehicle_profile_id", "vehicle_profile_id VARCHAR(128)")
                _sqlite_add_column_if_missing(conn, "raw_sessions", "decoder_version", "decoder_version VARCHAR(64)")
        if dialect == "postgresql":
            insp = inspect(conn)
            if insp.has_table("raw_sessions"):
                cols = {c["name"] for c in insp.get_columns("raw_sessions")}
                if "hardware_sku" not in cols:
                    conn.execute(text("ALTER TABLE raw_sessions ADD COLUMN hardware_sku VARCHAR(64)"))
                if "vehicle_profile_id" not in cols:
                    conn.execute(text("ALTER TABLE raw_sessions ADD COLUMN vehicle_profile_id VARCHAR(128)"))
                if "decoder_version" not in cols:
                    conn.execute(text("ALTER TABLE raw_sessions ADD COLUMN decoder_version VARCHAR(64)"))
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
