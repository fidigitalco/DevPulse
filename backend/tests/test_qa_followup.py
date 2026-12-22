"""Follow-up QA report of 16.12.2026: app names, stray "web" platform and the Plan page."""

from datetime import datetime, timedelta

import httpx
from sqlalchemy import delete, select

from app.api import billing
from app.config import get_settings
from app.db import SessionLocal
from app.integrations.base import AppInfo
from app.models import Application, AppLink, Feedback, Workspace
from app.services import store_names
from tests.test_audience import _ws_id
from tests.test_live import mock_client
from tests.test_qa_fixes import _write, admob  # noqa: F401  (fixture)


# ---------------------------------------------------------------- app names from the store
def test_identifier_names():
    assert store_names.looks_like_identifier("com.droplio.game")
    assert store_names.looks_like_identifier("app.wearwise")
    assert store_names.looks_like_identifier("6799036939")
    assert not store_names.looks_like_identifier("Cash Sort: Money Sort Puzzle")
    assert not store_names.looks_like_identifier("Save & Do")


def test_app_created_under_a_package_takes_the_title_a_provider_reports(client, admob):  # noqa: F811
    ref = "admob:ca-app-pub-9~1"
    app_id = _write(admob, ref, AppInfo("com.droplio.game", ("android",), "com.droplio.game"))
    with SessionLocal() as db:
        assert db.get(Application, app_id).name == "com.droplio.game"
    _write(admob, ref, AppInfo("Droplio: Water Sort", ("android",), "com.droplio.game"))
    with SessionLocal() as db:
        assert db.get(Application, app_id).name == "Droplio: Water Sort"
        db.execute(delete(AppLink).where(AppLink.application_id == app_id))
        db.delete(db.get(Application, app_id))
        db.commit()


def test_names_are_filled_from_the_store_listings(client):
    ws_id = _ws_id(client)
    with SessionLocal() as db:
        play = Application(workspace_id=ws_id, name="com.droplio.game", platforms=["android"],
                           category="Uncategorized", bundle_id="com.droplio.game", created_by="google_play_console")  # fmt: skip
        ios = Application(workspace_id=ws_id, name="app.wearwise", platforms=["ios"], category="Uncategorized",
                          bundle_id="app.wearwise", store_ids=["6700000001"], created_by="app_store_connect")  # fmt: skip
        mine = Application(workspace_id=ws_id, name="Habit Flow", platforms=["ios"], category="Health")
        lost = Application(
            workspace_id=ws_id, name="com.nowhere.app", platforms=["android"], category="Uncategorized"
        )
        db.add_all([play, ios, mine, lost])
        db.commit()
        ids = [play.id, ios.id, mine.id, lost.id]

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "play.google.com":
            if req.url.params["id"] == "com.droplio.game":
                return httpx.Response(
                    200,
                    text='<meta property="og:title" content="Droplio &amp; Friends - Apps on Google Play">',
                )
            return httpx.Response(404)
        if req.url.host == "itunes.apple.com":
            if req.url.params.get("id") == "6700000001":
                return httpx.Response(
                    200, json={"resultCount": 1, "results": [{"trackName": "WearWise: Outfit Planner"}]}
                )
            return httpx.Response(200, json={"resultCount": 0, "results": []})
        raise AssertionError(req.url)

    with SessionLocal() as db:
        assert store_names.fill_store_names(db, ws_id, mock_client(handler)) == 2
        db.commit()
    with SessionLocal() as db:
        names = [db.get(Application, i).name for i in ids]
        assert names == ["Droplio & Friends", "WearWise: Outfit Planner", "Habit Flow", "com.nowhere.app"]
        for i in ids:
            db.delete(db.get(Application, i))
        db.commit()


# ------------------------------------------------------------ "web" left by an older sync
def test_stray_web_placeholder_is_dropped(client, admob):  # noqa: F811
    ws_id = _ws_id(client)
    with SessionLocal() as db:
        app = Application(workspace_id=ws_id, name="Cash Sort", platforms=["web", "ios"],
                          category="Uncategorized", created_by="admob")  # fmt: skip
        db.add(app)
        db.flush()
        db.add(AppLink(integration_id=admob, external_ref="admob:ca-app-pub-9~2", external_name="Cash Sort",
                       application_id=app.id))  # fmt: skip
        db.commit()
        app_id = app.id
    _write(admob, "admob:ca-app-pub-9~2", AppInfo("Cash Sort", ("ios",)))
    with SessionLocal() as db:
        assert db.get(Application, app_id).platforms == ["ios"]
        db.execute(delete(AppLink).where(AppLink.application_id == app_id))
        db.delete(db.get(Application, app_id))
        db.commit()


def test_web_set_by_the_user_is_kept(client, admob):  # noqa: F811
    r = client.post(
        "/api/applications", json={"name": "Cash Sort", "platforms": ["web", "ios"], "category": "Games"}
    )
    app_id = r.json()["id"]
    _write(admob, "admob:ca-app-pub-9~3", AppInfo("Cash Sort", ("ios",)))
    with SessionLocal() as db:
        assert "web" in db.get(Application, app_id).platforms
    client.delete(f"/api/applications/{app_id}")


# --------------------------------------------------------------------------- Plan page
def test_subscription_details_and_cancel(client, monkeypatch):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "billing_stripe_secret_key", "sk_test")
    monkeypatch.setattr(cfg, "billing_stripe_price_id", "price_1")
    ws_id = _ws_id(client)
    with SessionLocal() as db:
        ws = db.get(Workspace, ws_id)
        ws.stripe_customer_id, ws.stripe_subscription_id, ws.plan = "cus_1", "sub_1", "pro"
        db.commit()
    end = int((datetime.now() + timedelta(days=20)).timestamp())
    state = {"cancel": False}

    def fake(method, path, data=None):
        if path.startswith("/invoices"):
            return {"data": [
                {"id": "in_1", "created": end - 30 * 86400, "amount_paid": 900, "currency": "usd", "status": "paid",
                 "hosted_invoice_url": "https://invoice.stripe.com/i/1"},
                {"id": "in_0", "status": "draft"},
            ]}  # fmt: skip
        if method == "POST":
            state["cancel"] = data["cancel_at_period_end"] == "true"
        return {"id": "sub_1", "customer": "cus_1", "status": "active", "cancel_at_period_end": state["cancel"],
                "items": {"data": [{"current_period_end": end,
                                    "price": {"unit_amount": 900, "currency": "usd", "recurring": {"interval": "month"}}}]}}  # fmt: skip

    monkeypatch.setattr(billing, "_stripe", fake)
    try:
        body = client.get("/api/billing/subscription").json()
        assert body["subscription"]["amount_minor"] == 900
        assert body["subscription"]["interval"] == "month"
        assert body["subscription"]["current_period_end"]
        assert [i["id"] for i in body["invoices"]] == ["in_1"]
        assert client.post("/api/billing/cancel").json()["subscription"]["cancel_at_period_end"] is True
        assert client.get("/api/billing").json()["effective_plan"] == "pro"  # Pro until the period ends
        assert client.post("/api/billing/resume").json()["subscription"]["cancel_at_period_end"] is False
    finally:
        with SessionLocal() as db:
            ws = db.get(Workspace, ws_id)
            ws.stripe_customer_id = ws.stripe_subscription_id = None
            ws.plan, ws.plan_until = "free", None
            db.commit()


def test_subscription_without_billing_is_empty(client):
    assert client.get("/api/billing/subscription").json() == {"subscription": None, "invoices": []}


# ------------------------------------------------------------- NEW-08 feedback of a merged duplicate
def test_merging_a_duplicate_keeps_its_feedback(client, admob):  # noqa: F811
    ws_id = _ws_id(client)
    with SessionLocal() as db:
        dup = Application(
            workspace_id=ws_id,
            name="CashSortPuzzle",
            platforms=["ios"],
            category="Uncategorized",
            created_by="admob",
        )
        db.add(dup)
        db.flush()
        db.add(AppLink(integration_id=admob, external_ref="admob:ca-app-pub-9~4", external_name=dup.name,
                       application_id=dup.id))  # fmt: skip
        db.add(
            Feedback(
                workspace_id=ws_id,
                application_id=dup.id,
                message="Great game",
                status="new",
                created_at=datetime.now(),
            )
        )
        db.commit()
        dup_id = dup.id
    r = client.post(
        "/api/applications", json={"name": "Cash Sort", "platforms": ["ios"], "category": "Games"}
    )
    app_id = r.json()["id"]
    with SessionLocal() as db:
        db.get(Application, app_id).store_ids = ["123"]
        db.commit()
    assert (
        _write(admob, "admob:ca-app-pub-9~4", AppInfo("CashSortPuzzle", ("ios",), None, ("123",))) == app_id
    )
    with SessionLocal() as db:
        assert db.get(Application, dup_id) is None
        assert db.scalars(select(Feedback.message).where(Feedback.application_id == app_id)).all() == [
            "Great game"
        ]
    client.delete(f"/api/applications/{app_id}")
