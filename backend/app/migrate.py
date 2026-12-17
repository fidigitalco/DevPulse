"""Apply database migrations (Alembic) at startup.

A database created before Alembic was introduced has the baseline tables but no
``alembic_version`` table. It is stamped at the baseline revision first, so only the
newer migrations run against it and its data is kept.

On SQLite, foreign keys are switched off while migrating. Alembic's batch mode rebuilds a table
by copying it and dropping the original; with foreign keys on, that DROP cascades and silently
empties every child table (app links, stored credentials and sync runs of ``integrations``).
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

BACKEND_DIR = Path(__file__).resolve().parent.parent
BASELINE = "0001_baseline"


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["configure_logging"] = False
    return cfg


def upgrade_database(engine: Engine) -> None:
    cfg = alembic_config()
    sqlite = engine.dialect.name == "sqlite"
    with engine.connect() as conn:
        if sqlite:
            # Must run outside a transaction: SQLite ignores this pragma inside one.
            conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
            conn.commit()
        try:
            with conn.begin():
                cfg.attributes["connection"] = conn
                tables = set(inspect(conn).get_table_names())
                if "alembic_version" not in tables and "users" in tables:
                    command.stamp(cfg, BASELINE)
                command.upgrade(cfg, "head")
                if sqlite:
                    broken = conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                    if broken:
                        raise RuntimeError(f"migration left rows with broken foreign keys: {broken[:5]}")
        finally:
            if sqlite:
                conn.exec_driver_sql("PRAGMA foreign_keys=ON")
                conn.commit()
