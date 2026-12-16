"""Migrations: fresh databases, pre-Alembic databases, and parity with the models."""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

import app.models  # noqa: F401
from app.db import Base
from app.migrate import alembic_config, upgrade_database

HEAD = "0006_tracked_links"


def _engine(tmp_path, name="test.db"):
    return create_engine(f"sqlite:///{tmp_path / name}")


def _version(engine) -> str:
    with engine.connect() as c:
        return c.execute(text("SELECT version_num FROM alembic_version")).scalar()


def _diff(engine) -> list:
    with engine.connect() as c:
        return compare_metadata(MigrationContext.configure(c), Base.metadata)


def _legacy_db(engine, with_notification_templates: bool = True) -> None:
    """A database as the pre-authentication app left it: baseline tables, no alembic_version."""
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0001_baseline")
        conn.execute(text("DROP TABLE alembic_version"))
        if not with_notification_templates:
            conn.execute(text("ALTER TABLE notifications DROP COLUMN template"))
            conn.execute(text("ALTER TABLE notifications DROP COLUMN params"))
        conn.execute(
            text(
                "INSERT INTO users (id, name, email, theme, notification_prefs) "
                "VALUES (1, 'Demo Developer', 'Demo.Developer@Example.com', 'dark', '{}')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO workspaces (id, name, owner_id, timezone, currency, week_starts_on) "
                "VALUES (1, 'Demo Studio', 1, 'UTC', 'USD', 'monday')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO applications "
                "(id, workspace_id, name, icon, color, platforms, category, is_demo) "
                "VALUES (1, 1, 'Legacy App', 'box', '#10b981', '[\"ios\"]', 'Games', 0)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO revenue_records (workspace_id, application_id, provider, store, kind, "
                "transaction_ref, occurred_on, amount_minor, fee_minor, currency, is_demo) "
                "VALUES (1, 1, 'stripe', 'stripe', 'purchase', 'legacy:1', '2026-01-01', 999, 30, 'USD', 0)"
            )
        )


def test_fresh_database_matches_models(tmp_path):
    engine = _engine(tmp_path)
    upgrade_database(engine)
    assert _version(engine) == HEAD
    assert _diff(engine) == []
    upgrade_database(engine)  # idempotent
    assert _version(engine) == HEAD


def test_pre_alembic_database_is_upgraded_without_data_loss(tmp_path):
    engine = _engine(tmp_path)
    _legacy_db(engine)
    upgrade_database(engine)
    assert _version(engine) == HEAD
    assert _diff(engine) == []
    with engine.connect() as c:
        assert c.execute(text("SELECT workspace_id, user_id, role FROM workspace_members")).all() == [
            (1, 1, "owner")
        ]
        assert c.execute(text("SELECT email, password_hash, is_active FROM users")).one() == (
            "demo.developer@example.com",
            None,  # the legacy demo user cannot sign in
            1,
        )
        assert c.execute(text("SELECT COUNT(*) FROM revenue_records")).scalar() == 1
        assert c.execute(text("SELECT name FROM applications")).scalar() == "Legacy App"


def test_very_old_database_gets_notification_columns(tmp_path):
    engine = _engine(tmp_path)
    _legacy_db(engine, with_notification_templates=False)
    upgrade_database(engine)
    cols = {c["name"] for c in inspect(engine).get_columns("notifications")}
    assert {"template", "params"} <= cols
    assert _diff(engine) == []


def test_auth_migration_can_be_rolled_back(tmp_path):
    engine = _engine(tmp_path)
    upgrade_database(engine)
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0001_baseline")
    tables = set(inspect(engine).get_table_names())
    assert "sessions" not in tables and "workspace_members" not in tables
    upgrade_database(engine)
    assert _diff(engine) == []


def test_integrations_branch_database_is_upgraded(tmp_path):
    """A deployment of the pre-auth integrations branch: its tables were made by create_all."""
    engine = _engine(tmp_path)
    _legacy_db(engine)
    with engine.begin() as conn:
        # Exactly what create_all did on that branch for the tables it added.
        for name in ("integration_credentials", "app_links", "fx_rates"):
            Base.metadata.tables[name].create(conn)
        conn.execute(text("INSERT INTO fx_rates (day, currency, per_eur) VALUES ('2026-12-01', 'USD', 1.05)"))
        conn.execute(text("ALTER TABLE sync_runs ADD COLUMN error TEXT"))
        conn.execute(text("ALTER TABLE users ADD COLUMN language VARCHAR(8)"))
        conn.execute(text("ALTER TABLE users ADD COLUMN last_digest_on DATE"))
    upgrade_database(engine)
    assert _version(engine) == HEAD
    assert _diff(engine) == []
    with engine.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM fx_rates")).scalar() == 1
        assert c.execute(text("SELECT COUNT(*) FROM workspace_members")).scalar() == 1
