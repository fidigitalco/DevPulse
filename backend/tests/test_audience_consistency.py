"""QA 22.12: the same audience number must read the same on every page.

Sessions (user detail vs Sources), "today" sign-ups (one day boundary), total users (deleted
accounts), premium conversion (paying store subscribers only) and the workspace time zone the
app's own reports are asked for."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.db import SessionLocal
from app.models import AppUser, AppUserDay, Workspace
from tests.test_audience import _new_app, _ws_id, pro  # noqa: F401  (fixture)


def _user(db, ws_id, app_id, ext, **kw) -> AppUser:
    now = datetime.now()
    u = AppUser(
        workspace_id=ws_id,
        application_id=app_id,
        external_id=ext,
        platform="android",
        first_seen_at=kw.pop("first_seen_at", now),
        last_seen_at=kw.pop("last_seen_at", now),
        **kw,
    )
    db.add(u)
    db.flush()
    return u


@pytest.fixture()
def zone(pro):  # noqa: F811
    """The workspace reports in UTC+14, so its day never starts at the server's midnight."""
    with SessionLocal() as db:
        ws = db.get(Workspace, _ws_id(pro))
        old, ws.timezone = ws.timezone, "Pacific/Kiritimati"
        db.commit()
    yield ZoneInfo("Pacific/Kiritimati")
    with SessionLocal() as db:
        db.get(Workspace, _ws_id(pro)).timezone = old
        db.commit()


def test_sessions_are_the_same_on_users_detail_premium_and_sources(pro):  # noqa: F811
    """An app that never sends session_start: the detail page said 0 while Sources counted days."""
    app_id, _ = _new_app(pro, "Sessions everywhere")
    ws_id = _ws_id(pro)
    now = datetime.now()
    with SessionLocal() as db:
        u = _user(db, ws_id, app_id, "s1", sessions=0, source="reels", premium=True, premium_source="store",
                  first_seen_at=now - timedelta(days=5))  # fmt: skip
        for d in range(3):
            db.add(AppUserDay(workspace_id=ws_id, application_id=app_id, app_user_id=u.id,
                              day=(now - timedelta(days=d)).date()))  # fmt: skip
        _user(db, ws_id, app_id, "s2", sessions=7, source="reels")
        db.commit()
        uid = u.id
    users = pro.get("/api/audience/users", params={"app_id": app_id, "sort": "sessions"}).json()["items"]
    assert [(x["external_id"], x["sessions"]) for x in users] == [("s2", 7), ("s1", 3)]
    assert pro.get(f"/api/audience/users/{uid}").json()["sessions"] == 3
    premium = pro.get("/api/audience/premium", params={"app_id": app_id}).json()["users"]
    assert [x["sessions"] for x in premium] == [3]
    reels = next(r for r in pro.get("/api/audience/sources", params={"app_id": app_id}).json()["rows"])
    assert reels["avg_sessions"] == 5.0  # (3 + 7) / 2: the same per-user numbers
    pro.delete(f"/api/applications/{app_id}")


def test_daily_signups_use_the_workspace_day(pro, zone):  # noqa: F811
    """Users chart days start at the workspace zone's midnight, not the server's."""
    app_id, _ = _new_app(pro, "Zone days")
    ws_id = _ws_id(pro)
    today = datetime.now(zone).date()
    midnight = datetime.combine(today, time.min, tzinfo=zone).astimezone().replace(tzinfo=None)
    with SessionLocal() as db:
        _user(db, ws_id, app_id, "after", first_seen_at=midnight + timedelta(minutes=5))
        _user(db, ws_id, app_id, "before", first_seen_at=midnight - timedelta(minutes=5))
        # A deleted account is not counted in total users, so not among the day's new users either.
        _user(
            db,
            ws_id,
            app_id,
            "gone",
            first_seen_at=midnight + timedelta(minutes=9),
            deleted_at=datetime.now(),
        )
        db.commit()
    daily = {d["day"]: d for d in pro.get("/api/audience/stats", params={"app_id": app_id}).json()["daily"]}
    assert max(daily) == today.isoformat()
    assert daily[today.isoformat()]["signups"] == 1
    assert daily[(today - timedelta(days=1)).isoformat()]["signups"] == 1
    assert daily[today.isoformat()]["active"] >= 1
    pro.delete(f"/api/applications/{app_id}")


def test_total_users_agree_across_pages(pro):  # noqa: F811
    app_id, _ = _new_app(pro, "Totals")
    ws_id = _ws_id(pro)
    with SessionLocal() as db:
        for i in range(3):
            _user(db, ws_id, app_id, f"t{i}", source="ads")
        _user(db, ws_id, app_id, "deleted", source="ads", deleted_at=datetime.now())
        db.commit()
    stats = pro.get("/api/audience/stats", params={"app_id": app_id}).json()
    listed = pro.get("/api/audience/users", params={"app_id": app_id}).json()
    premium = pro.get("/api/audience/premium", params={"app_id": app_id}).json()
    sdk = pro.get(f"/api/applications/{app_id}/sdk").json()
    sources = pro.get("/api/audience/sources", params={"app_id": app_id}).json()
    assert (
        stats["total"] == listed["total"] == premium["total_users"] == sdk["users"] == sources["total"] == 3
    )
    assert stats["deleted"] == 1
    pro.delete(f"/api/applications/{app_id}")


def test_premium_conversion_counts_paying_subscribers_only(pro):  # noqa: F811
    app_id, _ = _new_app(pro, "Paid conversion")
    ws_id = _ws_id(pro)
    with SessionLocal() as db:
        kinds = ["store"] + ["trial"] * 2 + ["grant"] + [""] * 6
        for i, kind in enumerate(kinds):
            _user(db, ws_id, app_id, f"p{i}", premium=bool(kind), premium_source=kind)
        db.commit()
    d = pro.get("/api/audience/premium", params={"app_id": app_id}).json()
    assert (d["total_users"], d["premium_count"], d["paying_count"]) == (10, 4, 1)
    assert d["breakdown"] == {"store": 1, "trial": 2, "grant": 1}
    assert d["conversion"] == pytest.approx(0.1)  # 1 store subscriber of 10, not 4 of 10
    assert d["premium_share"] == pytest.approx(0.4)
    pro.delete(f"/api/applications/{app_id}")


def test_app_reports_get_the_workspace_zone(pro, zone, monkeypatch):  # noqa: F811
    """The app's own reports (Overview "today", funnel days) cut days where DevPulse does."""
    app_id, _ = _new_app(pro, "Report zone")
    seen = {}

    def fake(app, key, params):
        seen.update(params, key=key)
        return {"key": key, "sections": []}

    monkeypatch.setattr("app.api.actions.app_actions.report", fake)
    r = pro.get(f"/api/reports/app/{app_id}/funnel", params={"days": "30", "platform": "all"})
    assert r.status_code == 200, r.text
    assert seen == {"key": "funnel", "days": "30", "platform": "all", "tz": "Pacific/Kiritimati"}
    pro.delete(f"/api/applications/{app_id}")
