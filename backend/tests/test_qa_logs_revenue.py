"""QA audit 16.12.2026: secrets in logs, log retention, and months before the first synced day."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, select

import app.scheduler as scheduler
from app.db import SessionLocal
from app.models import AdMetric, DailyAnalytics, LogEntry, RevenueRecord, SubscriptionSnapshot, Workspace
from app.services.analytics import _bucket_end
from app.services.redact import mask_data, mask_text
from tests.test_app_actions import _setup, app_backend  # noqa: F401  (fixture)
from tests.test_audience import _new_app, _ws_id, pro  # noqa: F401  (fixture)

PLAY_TOKEN = "gmkcdjhlpbfgidonllfohnmc.AO-J1OxJ3Ft9sQ_kLmN0pQrStUvWxYz1234567890abcdEFGH-ijklmnopQRSTUV"
JWS = "eyJhbGciOiJFUzI1NiIsIng1YyI6WyJNSUlFTURDQ0E3YWdBd0lCQWdJUWZUbGZkMGZOdkZXdnpDMVlJQU5zWGpBS0JnZ3Foa2pPUFFRREF6QjFNVVF3UWdZRFZRUURERHRCY0hCc1pTQlhiM0pzWkhkcFpHVWdSR1YyWld4dmNHVnlJRkpsYkdGMGFXOXVjeUJEWlhKMGFXWnBZMkYwYVc5dUlFRjFkR2h2Y21sMGVURUxNQWtHQTFVRUN3d0NSell4RXpBUkJnTlZCQW9NQ2tGd2NHeGxJRWx1WXk0eEN6QUpCZ05WQkFZVEFsVlRNQjRYRFRJek1Ea3hNakU1TlRFMU0xb1hEVEkxTVRBeE1URTVOVEUxTWxvd2daSXhRREErIl19.eyJ0cmFuc2FjdGlvbklkIjoiMjAwMDAwMDEyMzQ1Njc4OSJ9.c2lnbmF0dXJlLXZhbHVlLWhlcmU"  # noqa: E501
RECEIPT = "MIITtgYJKoZIhvcNAQcCoIITpzCCE6MCAQExCzAJBgUrDgMCGgUAMIIDVwYJKoZIhvcNAQcBoIIDSASCA0QxggNAMAoCAQgCAQEEAhYAMAoCARQCAQEEAgwA"  # noqa: E501
FCM = "dXyZ123abc45:APA91bHun4MxP5egoKMwt2KZFBaFUH-1RYqx1234567890abcdefghijklmnopqrst"


def _no_secret(text: str) -> None:
    for secret in (PLAY_TOKEN, JWS, RECEIPT, FCM, "2000000123456789"):
        assert secret not in text, text


# ----------------------------------------------------------------------------- 1. masking
def test_mask_text_keeps_only_the_ends_of_store_and_push_secrets():
    line = (
        f"Verified Play purchase purchaseToken={PLAY_TOKEN} order GPA.3312-1234-5678-90123; "
        f"apple signedTransactionInfo: {JWS} receipt-data={RECEIPT} fcm {FCM} "
        "transaction_id=2000000123456789 ExponentPushToken[AbCdEfGhIjKlMnOpQrStUv]"
    )
    out = mask_text(line)
    _no_secret(out)
    assert "AbCdEfGhIjKlMnOpQrStUv" not in out
    assert "gmkcdj…STUV" in out  # first and last characters stay to tell tokens apart
    assert "order GPA.3312-1234-5678-90123" in out  # order ids are not secrets
    assert mask_text(out) == out  # idempotent
    # Prose about tokens is left alone.
    assert mask_text("push token registered for device") == "push token registered for device"


def test_mask_data_masks_secret_fields_at_any_depth():
    data = {
        "purchaseToken": PLAY_TOKEN,
        "store": "google_play",
        "apple": {"receipt_data": RECEIPT, "transactionId": 2000000123456789, "ok": True},
        "devices": [{"push_token": FCM}, {"note": f"token {PLAY_TOKEN}"}],
        "count": 3,
    }
    out = mask_data(data)
    _no_secret(str(out))
    assert out["store"] == "google_play" and out["count"] == 3 and out["apple"]["ok"] is True
    assert out["purchaseToken"] == "gmkcdj…STUV"
    assert mask_data(out) == out


def test_sdk_logs_are_masked_when_stored_and_when_shown(pro, anon):  # noqa: F811
    app_id, key = _new_app(pro, "Masked logs")
    r = anon.post(
        "/api/ingest/v1/logs",
        headers={"X-DevPulse-Key": key},
        json={
            "logs": [
                {
                    "level": "info",
                    "message": f"Play purchase verified, purchaseToken={PLAY_TOKEN}",
                    "context": f"/verify?token={PLAY_TOKEN}",
                    "data": {"purchase_token": PLAY_TOKEN, "receipt": RECEIPT},
                }
            ]
        },
    )
    assert r.status_code == 202, r.text
    with SessionLocal() as db:
        stored = db.scalars(select(LogEntry).where(LogEntry.application_id == app_id)).all()
        assert len(stored) == 1
        _no_secret(f"{stored[0].message} {stored[0].context} {stored[0].data}")
        # An entry stored before masking existed ...
        stored[0].message = f"legacy purchaseToken={PLAY_TOKEN}"
        stored[0].data = {"purchaseToken": PLAY_TOKEN}
        db.commit()
    # ... is masked on the way out.
    items = pro.get("/api/logs", params={"app_id": app_id}).json()["items"]
    assert len(items) == 1
    _no_secret(str(items[0]))
    assert items[0]["data"]["purchaseToken"] == "gmkcdj…STUV"


def test_connector_logs_are_masked_and_limited_to_retention(pro, anon, app_backend):  # noqa: F811
    app_id, _ = _setup(pro, anon, app_backend, "Server log")
    now = datetime.now(UTC).replace(tzinfo=None)
    app_backend.logs = [
        {"id": 3, "level": "INFO", "message": f"Play ack purchaseToken={PLAY_TOKEN}",
         "endpoint": f"/billing/verify?purchase_token={PLAY_TOKEN}", "at": now.isoformat() + "Z"},
        {"id": 2, "level": "INFO", "message": "recent", "at": (now - timedelta(days=29)).isoformat() + "Z"},
        {"id": 1, "level": "INFO", "message": "october", "at": "2026-10-10T09:00:00Z"},
    ]  # fmt: skip
    d = pro.get(f"/api/logs/app/{app_id}").json()
    assert [x["id"] for x in d["items"]] == [3, 2]
    _no_secret(str(d["items"]))
    assert d["has_more"] is False


# ----------------------------------------------------------------------------- 2. retention
def test_scheduler_purges_old_logs_even_when_sync_fails(pro, monkeypatch):  # noqa: F811
    app_id, _ = _new_app(pro, "Retention")
    ws_id = _ws_id(pro)
    with SessionLocal() as db:
        for days in (85, 31, 29, 1):
            db.add(
                LogEntry(
                    workspace_id=ws_id,
                    application_id=app_id,
                    level="info",
                    message=f"{days} days old",
                    occurred_at=datetime.now() - timedelta(days=days),
                )
            )
        db.commit()

    def broken_sync(_db):
        raise RuntimeError("provider exploded")

    monkeypatch.setattr("app.services.sync.sync_all_due", broken_sync)
    monkeypatch.setattr("app.services.notify.send_weekly_digest", lambda *a, **k: False)
    report = scheduler.run_jobs_once()
    assert report["purged"] >= 2
    with SessionLocal() as db:
        left = db.scalars(select(LogEntry.message).where(LogEntry.application_id == app_id)).all()
    assert sorted(left) == ["1 days old", "29 days old"]


# ------------------------------------------------------------------ 3. months without data
def _revenue(c, **params):
    r = c.get("/api/analytics/revenue", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_months_before_the_first_synced_day_are_no_data_not_zero(client):
    ws_id = client.get("/api/settings").json()["workspace"]["id"]
    today = date.today()
    first = today - timedelta(days=89)  # a first sync that loaded 90 days
    with SessionLocal() as db:
        assert db.get(Workspace, ws_id) is not None
        for model, col in (
            (RevenueRecord, RevenueRecord.occurred_on),
            (AdMetric, AdMetric.day),
            (SubscriptionSnapshot, SubscriptionSnapshot.day),
            (DailyAnalytics, DailyAnalytics.day),
        ):
            db.execute(delete(model).where(model.workspace_id == ws_id, col < first))
        db.commit()

    for endpoint in ("revenue", "dashboard", "subscriptions", "advertising"):
        r = client.get(f"/api/analytics/{endpoint}", params={"preset": "6m", "granularity": "month"})
        assert r.status_code == 200, r.text
        series = r.json()["series"]
        assert len(series) >= 6
        for pt in series:
            end = _bucket_end(date.fromisoformat(pt["bucket"]), "month")
            if end < first:
                assert all(v is None for v in pt["values"].values()), (endpoint, pt)
            else:
                assert all(v is not None for v in pt["values"].values()), (endpoint, pt)
        assert any(all(v is None for v in pt["values"].values()) for pt in series)

    # Totals are unchanged: the known buckets still add up to the KPI.
    r = _revenue(client, preset="6m", granularity="month")
    gross = next(k for k in r["kpis"] if k["key"] == "gross_revenue")["value"]
    assert sum(pt["values"]["gross"] or 0 for pt in r["series"]) == gross

    # Weekly / daily buckets follow the same rule; a period fully after the first day has no gaps.
    weekly = _revenue(client, preset="6m", granularity="week")["series"]
    assert weekly[0]["values"]["gross"] is None and weekly[-1]["values"]["gross"] is not None
    recent = _revenue(client, preset="30d", granularity="day")["series"]
    assert all(pt["values"]["gross"] is not None for pt in recent)

    # Per application: the first day is the app's own (other tests can leave apps with older data).
    # Data of a provider that another test disconnected is not shown, so it does not count either.
    from sqlalchemy import func, select

    from app.models import Integration

    active = select(Integration.provider).where(
        Integration.workspace_id == ws_id, Integration.status != "not_connected"
    )
    checked = 0
    for app in client.get("/api/applications").json():
        with SessionLocal() as db:
            days = [
                db.scalar(
                    select(func.min(col)).where(model.application_id == app["id"], model.provider.in_(active))
                )
                for model, col in (
                    (RevenueRecord, RevenueRecord.occurred_on),
                    (AdMetric, AdMetric.day),
                    (SubscriptionSnapshot, SubscriptionSnapshot.day),
                    (DailyAnalytics, DailyAnalytics.day),
                )
            ]
        own_first = min((d for d in days if d is not None), default=None)
        if own_first is None:
            continue
        series = client.get(
            f"/api/analytics/applications/{app['id']}", params={"preset": "6m", "granularity": "month"}
        ).json()["series"]
        for pt in series:
            empty = _bucket_end(date.fromisoformat(pt["bucket"]), "month") < own_first
            assert (pt["values"]["gross"] is None) == empty, (app["name"], own_first, pt)
        checked += 1
    assert checked


def test_bucket_end():
    assert _bucket_end(date(2026, 2, 1), "month") == date(2026, 2, 28)
    assert _bucket_end(date(2026, 12, 1), "month") == date(2026, 12, 31)
    assert _bucket_end(date(2026, 12, 21), "week") == date(2026, 12, 27)
    assert _bucket_end(date(2026, 12, 21), "day") == date(2026, 12, 21)


# --------------------------------------------------------------- 4. one percent-change format
def test_percent_changes_use_a_thousands_separator():
    from app.insights.rules import _pct

    assert _pct(10.833) == "+1,083.3%"
    assert _pct(-0.052) == "-5.2%"
