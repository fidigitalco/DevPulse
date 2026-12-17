"""Migrations: fresh databases, pre-Alembic databases, and parity with the models."""

from datetime import datetime

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

import app.models  # noqa: F401
from app.db import Base
from app.migrate import alembic_config, upgrade_database

HEAD = "0011_lost_credentials"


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


def test_google_play_purchases_become_subscriptions(tmp_path):
    """0010: stored Google Play charges that SDK users or renewals show to be subscriptions."""
    engine = _engine(tmp_path)
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0009_ever_premium")
        conn.execute(text("INSERT INTO users (id, name, email, theme, notification_prefs) VALUES (1, 'A', 'a@x.io', 'dark', '{}')"))  # fmt: skip
        conn.execute(text("INSERT INTO workspaces (id, name, owner_id, timezone, currency, week_starts_on) VALUES (1, 'W', 1, 'UTC', 'USD', 'monday')"))  # fmt: skip
        conn.execute(text("INSERT INTO applications (id, workspace_id, name, icon, color, platforms, category, is_demo) VALUES (1, 1, 'App', 'box', '#000', '[]', 'Games', 0)"))  # fmt: skip
        conn.execute(text("INSERT INTO integrations (id, workspace_id, provider, status, backfill_requested) VALUES (1, 1, 'google_play_console', 'connected', 0)"))  # fmt: skip
        for i, (until, platform, source) in enumerate(
            [
                ("2026-12-25 10:00:00", "android", "store"),
                ("2027-01-06 09:00:00", "android", "store"),
                ("2027-01-01 00:00:00", "ios", "store"),
                ("2027-01-15 00:00:00", "android", "grant"),
            ]  # fmt: skip
        ):
            conn.execute(
                Base.metadata.tables["app_users"].insert(),
                {
                    "workspace_id": 1,
                    "application_id": 1,
                    "external_id": f"u{i}",
                    "platform": platform,
                    "premium": True,
                    "premium_source": source,
                    "premium_until": datetime.fromisoformat(until),
                    "first_seen_at": datetime(2026, 11, 1),
                    "last_seen_at": datetime(2026, 12, 16),
                },  # fmt: skip
            )
        for ref, day in [
            ("GPA.1", "2026-11-25"),  # one month before the first Android end day
            ("gpsales:GPA.2", "2026-12-06"),  # one month before the second
            ("GPA.3", "2026-12-01"),  # a one-time product: no end day matches
            ("GPA.4", "2026-10-01"),  # renewed by GPA.4..0
            ("GPA.4..0", "2026-11-01"),
        ]:
            conn.execute(
                text(
                    "INSERT INTO revenue_records (workspace_id, application_id, provider, store, kind, "
                    "transaction_ref, occurred_on, amount_minor, fee_minor, currency, is_demo) "
                    "VALUES (1, 1, 'google_play_console', 'google_play', 'purchase', :r, :d, 299, 45, 'USD', 0)"
                ),
                {"r": ref, "d": day},
            )
    upgrade_database(engine)
    with engine.connect() as c:
        kinds = dict(c.execute(text("SELECT transaction_ref, kind FROM revenue_records")).all())
        assert kinds == {
            "GPA.1": "subscription",
            "gpsales:GPA.2": "subscription",
            "GPA.3": "purchase",
            "GPA.4": "subscription",
            "GPA.4..0": "subscription",
        }
        assert c.execute(text("SELECT backfill_requested FROM integrations")).scalar() == 1


def test_sqlite_migrations_keep_integration_children(tmp_path):
    """QA 17.12 NEW-01/NEW-02: with the app's engine (foreign keys on), batch table rebuilds used to
    cascade-delete app links, stored credentials and sync runs of every integration."""
    from app.db import _make_engine

    engine = _make_engine(f"sqlite:///{tmp_path / 'fk.db'}")
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0005_audience")
        conn.execute(text("INSERT INTO users (id, name, email, theme, notification_prefs) VALUES (1, 'A', 'a@x.io', 'dark', '{}')"))  # fmt: skip
        conn.execute(text("INSERT INTO workspaces (id, name, owner_id, timezone, currency, week_starts_on) VALUES (1, 'W', 1, 'UTC', 'USD', 'monday')"))  # fmt: skip
        conn.execute(text("INSERT INTO applications (id, workspace_id, name, icon, color, platforms, category, is_demo) VALUES (1, 1, 'Cash Sort', 'box', '#000', '[]', 'Uncategorized', 0)"))  # fmt: skip
        conn.execute(text("INSERT INTO integrations (id, workspace_id, provider, status) VALUES (1, 1, 'admob', 'connected')"))  # fmt: skip
        conn.execute(text("INSERT INTO integration_credentials (integration_id, ciphertext, public, updated_at) VALUES (1, 'x', '{}', '2026-12-16 07:00:00')"))  # fmt: skip
        conn.execute(text("INSERT INTO app_links (integration_id, external_ref, external_name, application_id) VALUES (1, 'admob:1', 'Cash Sort', 1)"))  # fmt: skip
        conn.execute(text("INSERT INTO sync_runs (integration_id, started_at, status, records_received, records_inserted, duplicates_skipped, is_demo) VALUES (1, '2026-12-16 07:00:00', 'succeeded', 1, 1, 0, 0)"))  # fmt: skip
    upgrade_database(engine)
    with engine.connect() as c:
        for table in ("app_links", "integration_credentials", "sync_runs"):
            assert c.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 1, table
        assert c.execute(text("SELECT created_by FROM applications")).scalar() == "admob"
        assert c.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_integrations_without_keys_ask_to_reconnect(tmp_path):
    engine = _engine(tmp_path)
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0010_google_play_subscriptions")
        conn.execute(text("INSERT INTO users (id, name, email, theme, notification_prefs) VALUES (1, 'A', 'a@x.io', 'dark', '{}')"))  # fmt: skip
        conn.execute(text("INSERT INTO workspaces (id, name, owner_id, timezone, currency, week_starts_on) VALUES (1, 'W', 1, 'UTC', 'USD', 'monday')"))  # fmt: skip
        for i, (provider, status) in enumerate(
            [("admob", "connected"), ("stripe", "connected"), ("revenuecat", "demo")], start=1
        ):
            conn.execute(text("INSERT INTO integrations (id, workspace_id, provider, status, backfill_requested) VALUES (:i, 1, :p, :s, 0)"), {"i": i, "p": provider, "s": status})  # fmt: skip
        conn.execute(text("INSERT INTO integration_credentials (integration_id, ciphertext, public, updated_at) VALUES (2, 'x', '{}', '2026-12-16')"))  # fmt: skip
    upgrade_database(engine)
    with engine.connect() as c:
        status = dict(c.execute(text("SELECT provider, status FROM integrations")).all())
        assert status == {"admob": "error", "stripe": "connected", "revenuecat": "demo"}
