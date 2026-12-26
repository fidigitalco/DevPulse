"""Live activity notifications: sign-ups, deletions, Premium and store payments."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Application, Integration, Notification, RevenueRecord
from app.services import activity
from tests.test_audience import _new_app, _set_plan, _ws_id


@pytest.fixture()
def pro(client):
    _set_plan(client, "pro")
    yield client
    _set_plan(client, "free")


def _activity(c) -> dict[str, dict]:
    """template -> params of the workspace's activity notifications."""
    return {n["template"]: n for n in c.get("/api/notifications").json() if n["kind"] == "activity"}


def test_signups_deletions_and_premium_are_announced_once_per_hour(pro, anon):
    app_id, key = _new_app(pro, "Bell App")
    h = {"X-DevPulse-Key": key}
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "a", "email": "a@x.io"})
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "b"})
    # The same user again is not a new sign-up.
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "a", "name": "A"})
    # A user first seen through an event counts too.
    anon.post("/api/ingest/v1/events", headers=h, json={"user_id": "c", "events": [{"name": "open"}]})
    n = _activity(pro)["activity_new_user"]
    assert n["params"]["count"] == 3 and n["params"]["app"] == "Bell App"
    assert n["link"] == "/users" and n["read_at"] is None

    # Paid Premium is announced; a trial is not.
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "a", "premium": {"active": True, "source": "store"}})  # fmt: skip
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "b", "premium": {"active": True, "source": "trial"}})  # fmt: skip
    # Still Premium on the next report: no second announcement.
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "a", "premium": {"active": True, "source": "store"}})  # fmt: skip
    assert _activity(pro)["activity_new_premium"]["params"]["count"] == 1

    anon.post("/api/ingest/v1/delete-user", headers=h, json={"user_id": "b", "reason": "not_useful"})
    anon.post("/api/ingest/v1/delete-user", headers=h, json={"user_id": "c", "source": "merge"})
    assert _activity(pro)["activity_deleted_user"]["params"]["count"] == 1

    # Once read, the next sign-up starts a new notification.
    pro.post("/api/notifications/read-all")
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "d"})
    fresh = [n for n in pro.get("/api/notifications").json() if n["template"] == "activity_new_user"]
    assert [n["params"]["count"] for n in fresh] == [1, 3]


def test_existing_users_from_a_backend_are_not_new_signups(pro, anon):
    _, key = _new_app(pro, "Backfill App")
    long_ago = (datetime.now() - timedelta(days=400)).isoformat()
    users = [
        {"user_id": f"old{i}", "first_seen_at": long_ago, "premium": {"active": True, "source": "store"}}
        for i in range(5)
    ]
    users.append({"user_id": "new1"})
    r = anon.post("/api/ingest/v1/identify/batch", headers={"X-DevPulse-Key": key}, json={"users": users})
    assert r.status_code == 202
    got = _activity(pro)
    assert got["activity_new_user"]["params"]["count"] == 1
    assert "activity_new_premium" not in got


def test_preferences_turn_kinds_off(pro, anon):
    me = pro.get("/api/settings").json()["user"]
    prefs = {**me["notification_prefs"], "new_users": False}
    assert pro.patch("/api/me", json={"notification_prefs": prefs}).status_code == 200
    assert pro.get("/api/settings").json()["user"]["notification_prefs"]["sound"] is True
    _, key = _new_app(pro, "Quiet App")
    anon.post("/api/ingest/v1/identify", headers={"X-DevPulse-Key": key}, json={"user_id": "q"})
    assert "activity_new_user" not in _activity(pro)


def test_payments_added_by_a_sync_are_announced(pro):
    ws = _ws_id(pro)
    app_id, _ = _new_app(pro, "Paid App")
    today = date.today()

    def add(ref: str, amount: int, day: date = today, kind: str = "purchase"):
        db.add(
            RevenueRecord(
                workspace_id=ws, application_id=app_id, provider="app_store_connect", store="app_store",
                kind=kind, transaction_ref=ref, occurred_on=day, amount_minor=amount, fee_minor=0,
                currency="USD", is_demo=False,
            )
        )  # fmt: skip
        db.flush()

    with SessionLocal() as db:
        before = activity.revenue_snapshot(db, ws, "app_store_connect")
        add("t1", 499)
        add("t2", 999, kind="subscription")
        add("old", 100, day=today - timedelta(days=30))  # history
        add("r1", -499, kind="refund")
        after = activity.revenue_snapshot(db, ws, "app_store_connect")
        assert activity.announce_payments(db, ws, before, after) == 2
        db.commit()
    n = _activity(pro)["activity_payment"]
    assert n["params"]["count"] == 2 and n["params"]["amount"] == " (14.98 USD)"
    assert n["link"] == "/revenue"


def test_first_sync_does_not_announce_history(pro, monkeypatch):
    from app.integrations.base import FetchResult, NormalizedRevenue
    from app.services import sync

    ws = _ws_id(pro)
    app_id, _ = _new_app(pro, "Synced App")
    calls = []

    def fake_fetch(self, creds, start, end, http, fx=None):
        calls.append(1)
        return FetchResult(
            revenue=[
                NormalizedRevenue(
                    application_ref="asc:synced", store="app_store", kind="purchase",
                    transaction_ref=f"s{len(calls)}", occurred_on=date.today(), amount_minor=300,
                    fee_minor=0, currency="USD",
                )
            ]
        )  # fmt: skip

    with SessionLocal() as db:
        integ = db.scalar(
            select(Integration).where(
                Integration.workspace_id == ws, Integration.provider == "app_store_connect"
            )
        )
        integ.status, integ.last_synced_at = "connected", None
        app = db.get(Application, app_id)
        db.commit()
        adapter = type(sync.REGISTRY["app_store_connect"])
        monkeypatch.setattr(adapter, "fetch", fake_fetch)
        monkeypatch.setattr(sync, "load_credentials", lambda i: {})
        monkeypatch.setattr(sync, "_resolve_app", lambda *a, **k: app.id)
        assert sync.run_live_sync(db, integ).status == "succeeded"
        assert "activity_payment" not in _activity(pro)
        assert sync.run_live_sync(db, integ).status == "succeeded"
    assert _activity(pro)["activity_payment"]["params"]["count"] == 1


def test_demo_apps_are_never_announced(pro):
    with SessionLocal() as db:
        demo = db.scalar(select(Application).where(Application.is_demo.is_(True)))
        if demo is None:
            return
        assert activity.note(db, demo.workspace_id, "new_user", app=demo) is None
        assert not db.scalars(select(Notification).where(Notification.template == "activity_new_user")).all()
