"""Admin connector: DevPulse reads a user's profile from the app's admin API and asks it to block,
delete, grant Pro or message the user (the protocol of SaveDo's api/devpulse_admin.py)."""

import hashlib
import hmac
import json
import re
import time

import httpx
import pytest

from app.db import SessionLocal
from app.models import AppUser
from tests.test_audience import _new_app, pro  # noqa: F401  (fixture)
from tests.test_live import mock_client

BASE = "https://app.example/api/devpulse/admin"


@pytest.fixture()
def app_backend(monkeypatch):
    """A fake admin connector: checks the signature like SaveDo does and records the calls."""

    class Box:
        secret = ""
        calls: list[tuple[str, str, dict]] = []
        users: dict[str, dict] = {}
        fail: tuple[int, dict] | None = None
        campaigns: list[dict] = []
        feedback: list[dict] = []
        logs: list[dict] = [
            {"id": 2, "level": "CRITICAL", "message": "Down", "endpoint": "/api/x", "at": "2026-12-17T10:00:00Z"},
            {"id": 1, "level": "ERROR", "message": "Boom", "endpoint": "", "user": "Ali", "email": "a@x.com",
             "device": "iPhone", "at": "2026-12-17T09:00:00Z"},
        ]  # fmt: skip
        no_campaigns = False

    def handler(req: httpx.Request):
        path = req.url.path.removeprefix("/api/devpulse/admin")
        ts = req.headers["x-devpulse-timestamp"]
        msg = f"{ts}\n{req.method}\n{path}\n".encode() + req.content
        if (
            req.headers["x-devpulse-signature"]
            != hmac.new(Box.secret.encode(), msg, hashlib.sha256).hexdigest()
        ):
            return httpx.Response(403, json={"error": "forbidden"})
        assert abs(time.time() - int(ts)) < 60
        body = json.loads(req.content) if req.content else {}
        Box.calls.append((req.method, path, body))
        if Box.fail:
            return httpx.Response(Box.fail[0], json=Box.fail[1])
        if path.startswith("/campaigns") and Box.no_campaigns:
            return httpx.Response(404, json={"error": "not found"})
        if path == "/campaigns" and req.method == "GET":
            return httpx.Response(200, json={"items": Box.campaigns, "targets": {"all": 3, "never_pro": 1},
                                             "automatic": [{"kind": "birthday", "title": {"en": "Birthday"},
                                                            "description": "At 09:00"}], "languages": ["az", "en"]})  # fmt: skip
        if path == "/campaigns" and req.method == "POST":
            if body["target"] == "user" and body["target_email"] == "nobody@x.com":
                return httpx.Response(
                    400, json={"error": "Nobody matches this audience", "code": "no_audience"}
                )
            item = {"id": len(Box.campaigns) + 1, **body, "kind": "manual", "recipients": 3, "delivered": None,
                    "sent_by": "boss", "sent_at": "16/12/2026 12:00"}  # fmt: skip
            Box.campaigns.insert(0, item)
            return httpx.Response(201, json=item)
        if path == "/campaigns/translate":
            return httpx.Response(200, json={"translations": {"en": {"title": "Hi", "body": "News"}}})
        if path.startswith("/campaigns/") and req.method == "DELETE":
            Box.campaigns = [c for c in Box.campaigns if c["id"] != int(path.rsplit("/", 1)[1])]
            return httpx.Response(200, json={"ok": True})
        if path == "/feedback" and req.method == "GET":
            status = req.url.params.get("status", "")
            items = [g for g in Box.feedback if not status or g["status"] == status]
            counts = {"all": len(Box.feedback), "new": sum(g["status"] == "new" for g in Box.feedback)}
            return httpx.Response(200, json={"counts": counts, "items": items, "statuses": ["new", "read", "resolved"],
                                             "categories": ["bug", "feature"]})  # fmt: skip
        if path == "/feedback/bulk":
            ids = set(body["ids"])
            if req.method == "DELETE":
                Box.feedback = [g for g in Box.feedback if not ids & set(g["ids"])]
                return httpx.Response(200, json={"deleted": len(ids)})
            for g in Box.feedback:
                if ids & set(g["ids"]):
                    g["status"] = body["status"]
            return httpx.Response(200, json={"status": body["status"], "updated": len(ids)})
        if path == "/logs" and req.method == "GET":
            level = req.url.params.get("level", "")
            rows = [x for x in Box.logs if not level or x["level"] == level]
            return httpx.Response(
                200, json={"counts": {"ERROR": 1, "CRITICAL": 1}, "items": rows, "has_more": False}
            )
        if path == "/logs" and req.method == "DELETE":
            return httpx.Response(200, json={"deleted": len(Box.logs)})
        if path.startswith("/logs/"):
            return httpx.Response(200 if path == "/logs/1" else 404, json={})
        if path == "/reports":
            return httpx.Response(200, json={"reports": [{"key": "overview", "title": {"en": "Overview"}},
                                                         {"key": "funnel", "title": "Funnel", "filters": {"days": [7, 30]}}]})  # fmt: skip
        if path.startswith("/reports/"):
            key = path.rsplit("/", 1)[1]
            if key == "broken":
                return httpx.Response(500, json={"error": "This report could not be built (KeyError)."})
            sections = [{"type": "kpis", "items": [{"label": "Users", "value": 3}]}]
            return httpx.Response(
                200, json={"key": key, "days": req.url.params.get("days"), "sections": sections}
            )
        if path == "/ping":
            return httpx.Response(200, json={"ok": True, "app": "Save & Do", "actions": ["premium", "block"]})
        m = re.match(r"^/users/([^/]+)(?:/(\w+))?$", path)
        uid, action = m.group(1), m.group(2)
        if uid not in Box.users:
            return httpx.Response(404, json={"error": "not found"})
        if action is None and req.method == "GET":
            return httpx.Response(
                200, json={"blocked": False, "stats": [{"key": "saves", "label": "Saves", "value": 7}]}
            )
        if action is None and req.method == "DELETE":
            del Box.users[uid]
            return httpx.Response(200, json={"ok": True})
        if action == "block":
            return httpx.Response(200, json={"blocked": body["blocked"]})
        if action == "premium":
            until = "2027-01-15T10:00:00+00:00" if body.get("premium") and body.get("days") else None
            return httpx.Response(
                200,
                json={"premium": body["premium"], "premium_until": until, "grant_active": body["premium"]},
            )
        if action == "message":
            return httpx.Response(200, json={"ok": True, "recipients": 1})
        return httpx.Response(404)

    monkeypatch.setattr("app.services.app_actions.make_http_client", lambda: mock_client(handler))
    Box.calls, Box.users, Box.fail, Box.campaigns, Box.no_campaigns = [], {}, None, [], False
    Box.feedback = [
        {"id": 2, "ids": [2, 1], "count": 2, "user": "Ali", "user_id": 5, "email": "a@x.com", "category": "bug",
         "message": "It crashes", "status": "new", "created_at": "16/12/2026 10:00", "first_at": "15/12/2026 09:00",
         "screenshots": ["https://app.example/media/s.png"]},
    ]  # fmt: skip
    return Box


def _setup(pro, anon, app_backend, name="Acts"):  # noqa: F811
    app_id, key = _new_app(pro, name)
    r = pro.put(f"/api/applications/{app_id}/actions", json={"url": BASE + "/"})
    assert r.status_code == 200, r.text
    assert r.json()["configured"] and r.json()["secret"].startswith("dpa_")
    app_backend.secret = r.json()["secret"]
    app_backend.users["u-1"] = {}
    anon.post(
        "/api/ingest/v1/identify", headers={"X-DevPulse-Key": key}, json={"user_id": "u-1", "email": "a@b.c"}
    )
    user = pro.get("/api/audience/users", params={"app_id": app_id}).json()["items"][0]
    return app_id, user["id"]


def test_setup_requires_https_and_shows_the_secret_once(pro, app_backend):  # noqa: F811
    app_id, _ = _new_app(pro, "Setup")
    assert (
        pro.put(f"/api/applications/{app_id}/actions", json={"url": "http://app.example/x"}).status_code
        == 422
    )
    first = pro.put(f"/api/applications/{app_id}/actions", json={"url": BASE}).json()
    again = pro.put(f"/api/applications/{app_id}/actions", json={"url": BASE + "/"}).json()
    assert "secret" in first and "secret" not in again  # created once, never shown again
    assert pro.get(f"/api/applications/{app_id}/actions").json() == {"url": BASE, "configured": True}
    app_backend.secret = first["secret"]
    assert pro.post(f"/api/applications/{app_id}/actions/test").json() == {
        "ok": True,
        "app": "Save & Do",
        "actions": ["premium", "block"],
    }
    rotated = pro.post(f"/api/applications/{app_id}/actions/rotate").json()["secret"]
    assert pro.post(f"/api/applications/{app_id}/actions/test").json()["ok"] is False  # app has the old one
    app_backend.secret = rotated
    assert pro.post(f"/api/applications/{app_id}/actions/test").json()["ok"] is True
    # A secret the app already uses can be pasted instead.
    pro.put(f"/api/applications/{app_id}/actions", json={"url": BASE, "secret": "s" * 32})
    app_backend.secret = "s" * 32
    assert pro.post(f"/api/applications/{app_id}/actions/test").json()["ok"] is True


def test_profile_block_grant_revoke_and_message(pro, anon, app_backend):  # noqa: F811
    _app_id, uid = _setup(pro, anon, app_backend)

    def act(action, **params):
        return pro.post(f"/api/audience/users/{uid}/actions", json={"action": action, "params": params})

    live = pro.get(f"/api/audience/users/{uid}/app-profile").json()
    assert live["available"] and live["profile"]["stats"][0]["value"] == 7

    assert act("block").status_code == 200
    assert app_backend.calls[-1] == ("POST", "/users/u-1/block", {"blocked": True})
    assert pro.get(f"/api/audience/users/{uid}").json()["blocked"] is True
    assert pro.get("/api/audience/stats").json()["blocked"] >= 1
    act("unblock")
    assert pro.get(f"/api/audience/users/{uid}").json()["blocked"] is False

    assert act("grant_premium", days=30).status_code == 200
    assert app_backend.calls[-1] == ("POST", "/users/u-1/premium", {"premium": True, "days": 30})
    profile = pro.get(f"/api/audience/users/{uid}").json()
    assert (profile["premium"], profile["premium_source"]) == (True, "grant")
    assert profile["premium_until"].startswith("2027-01-15") and profile["actions_available"] is True

    assert act("revoke_premium").status_code == 200
    assert pro.get(f"/api/audience/users/{uid}").json()["premium"] is False

    assert act("notify", title="Hi", body="Welcome back").status_code == 200
    assert app_backend.calls[-1] == ("POST", "/users/u-1/message", {"title": "Hi", "body": "Welcome back"})
    assert act("notify", title="", body="x").status_code == 422
    assert act("grant_premium", days=0).status_code == 422


def test_delete_is_recorded_with_who_did_it(pro, anon, app_backend):  # noqa: F811
    app_id, uid = _setup(pro, anon, app_backend, "Deletes")
    r = pro.post(f"/api/audience/users/{uid}/actions", json={"action": "delete"})
    assert r.json() == {"ok": True, "deleted": True}
    assert app_backend.calls[-1][:2] == ("DELETE", "/users/u-1")
    with SessionLocal() as db:
        u = db.get(AppUser, uid)
        assert u.deleted_at is not None and u.email == "" and u.delete_source == "admin"
        assert u.delete_via == "devpulse" and u.deleted_by
    deleted = pro.get("/api/audience/deleted", params={"app_id": app_id}).json()
    assert deleted["by_source"]["admin"] == 1 and deleted["by_admin"][0]["count"] == 1
    assert pro.post(f"/api/audience/users/{uid}/actions", json={"action": "block"}).status_code == 409
    assert pro.get(f"/api/audience/users/{uid}/app-profile").json() == {"available": False}


def test_app_errors_are_shown_and_nothing_changes(pro, anon, app_backend):  # noqa: F811
    _app_id, uid = _setup(pro, anon, app_backend, "Errors")
    app_backend.fail = (400, {"error": "Cannot delete admin accounts"})
    r = pro.post(f"/api/audience/users/{uid}/actions", json={"action": "delete"})
    assert r.status_code == 502 and r.json()["detail"] == "Cannot delete admin accounts"
    assert pro.get(f"/api/audience/users/{uid}").json()["email"] == "a@b.c"
    app_backend.fail = None
    app_backend.secret = "wrong-secret-on-the-app-side"
    r = pro.post(f"/api/audience/users/{uid}/actions", json={"action": "block"})
    assert r.status_code == 502 and "secret" in r.json()["detail"]


def test_other_workspaces_cannot_act(pro, anon, app_backend, make_user):  # noqa: F811
    _app_id, uid = _setup(pro, anon, app_backend, "Members")
    calls = len(app_backend.calls)
    other = make_user("Stranger")
    assert other.post(f"/api/audience/users/{uid}/actions", json={"action": "block"}).status_code in (
        402,
        403,
        404,
    )
    assert len(app_backend.calls) == calls  # nothing was sent


def test_app_reports_blocked_and_who_deleted(pro, anon):  # noqa: F811
    app_id, key = _new_app(pro, "Reports")
    h = {"X-DevPulse-Key": key}
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "b", "blocked": True})
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "c"})
    anon.post("/api/ingest/v1/delete-user", headers=h,
              json={"user_id": "c", "source": "admin", "via": "admin", "deleted_by": "Fuad"})  # fmt: skip
    users = pro.get("/api/audience/users", params={"app_id": app_id, "status": "blocked"}).json()["items"]
    assert [u["external_id"] for u in users] == ["b"]
    deleted = pro.get("/api/audience/deleted", params={"app_id": app_id}).json()
    assert deleted["items"][0]["deleted_by"] == "Fuad" and deleted["items"][0]["via"] == "admin"


def test_campaigns_go_through_the_app(pro, anon, app_backend):  # noqa: F811
    app_id, _uid = _setup(pro, anon, app_backend, "Campaigns")
    d = pro.get(f"/api/push/app/{app_id}").json()
    assert d["supported"] and d["targets"]["never_pro"] == 1 and d["automatic"][0]["kind"] == "birthday"
    t = pro.post(f"/api/push/app/{app_id}/translate", json={"title": "Salam", "body": "Xəbər"}).json()
    assert t["translations"]["en"]["title"] == "Hi"
    sent = pro.post(
        f"/api/push/app/{app_id}/campaigns",
        json={"title": "Hi", "body": "News", "target": "never_pro", "translations": t["translations"]},
    )
    assert sent.status_code == 201 and sent.json()["recipients"] == 3
    assert app_backend.calls[-1][2]["target"] == "never_pro"
    nobody = pro.post(
        f"/api/push/app/{app_id}/campaigns",
        json={"title": "Hi", "body": "x", "target": "user", "target_email": "nobody@x.com"},
    )
    assert nobody.status_code == 502 and nobody.json()["detail"]["code"] == "no_audience"
    assert (
        pro.post(
            f"/api/push/app/{app_id}/campaigns", json={"title": "x", "body": "y", "target": "?"}
        ).status_code
        == 422
    )
    assert len(pro.get(f"/api/push/app/{app_id}").json()["items"]) == 1
    assert pro.delete(f"/api/push/app/{app_id}/campaigns/1").status_code == 204
    assert pro.get(f"/api/push/app/{app_id}").json()["items"] == []
    # A connector without campaigns, or none at all: DevPulse sends through Firebase itself.
    app_backend.no_campaigns = True
    assert pro.get(f"/api/push/app/{app_id}").json() == {"supported": False}
    other, _ = _new_app(pro, "No connector")
    assert pro.get(f"/api/push/app/{other}").json() == {"supported": False}


def test_native_audiences_trial_expiring_never_pro(pro, anon):  # noqa: F811
    app_id, key = _new_app(pro, "Audiences")
    h = {"X-DevPulse-Key": key}
    soon = "2099-01-01T00:00:00Z"
    for uid, premium in (
        ("t", {"active": True, "source": "trial", "until": soon}),
        ("ex", {"active": False}),
        ("never", None),
    ):
        anon.post(
            "/api/ingest/v1/identify",
            headers=h,
            json={"user_id": uid, **({"premium": premium} if premium else {})},
        )
    # "ex" was Pro once: it is free now but not "never Pro".
    anon.post(
        "/api/ingest/v1/identify",
        headers=h,
        json={"user_id": "ex2", "premium": {"active": True, "source": "store"}},
    )
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "ex2", "premium": {"active": False}})

    def users(target):
        return pro.get("/api/push/audience", params={"application_id": app_id, "target": target}).json()[
            "users"
        ]

    assert users("trial") == 1
    assert users("never_pro") == 2  # "ex" (never reported Pro) and "never"
    assert users("free") == 3
    assert users("expiring") == 0


def test_app_feedback_and_badge(pro, anon, app_backend):  # noqa: F811
    app_id, _uid = _setup(pro, anon, app_backend, "Feedback")
    d = pro.get(f"/api/feedback/app/{app_id}", params={"status": "new"}).json()
    assert d["supported"] and d["items"][0]["count"] == 2 and d["items"][0]["screenshots"]
    assert app_backend.calls[-1][1] == "/feedback"  # the query string is not part of the signed path
    badge = pro.get("/api/feedback/badge").json()
    assert badge["new"] >= 1
    # The "All apps" list only holds DevPulse's own feedback: the badge names the app holding the rest.
    assert any(a["id"] == app_id and a["new"] >= 1 for a in badge["apps"])
    assert badge["new"] == badge["own"] + sum(a["new"] for a in badge["apps"])
    r = pro.post(f"/api/feedback/app/{app_id}/bulk", json={"ids": [2, 1], "status": "resolved"})
    assert r.json()["updated"] == 2
    assert pro.get(f"/api/feedback/app/{app_id}", params={"status": "new"}).json()["items"] == []
    assert pro.post(f"/api/feedback/app/{app_id}/delete", json={"ids": [2, 1]}).json()["deleted"] == 2
    app_backend.no_campaigns = True  # the fake connector then answers 404 for /campaigns only
    other, _ = _new_app(pro, "No connector fb")
    assert pro.get(f"/api/feedback/app/{other}").json() == {"supported": False}


def test_native_feedback_groups_repeats_and_bulk(pro, anon):  # noqa: F811
    app_id, key = _new_app(pro, "Native feedback")
    h = {"X-DevPulse-Key": key}
    for _ in range(3):
        anon.post(
            "/api/ingest/v1/feedback",
            headers=h,
            json={"user_id": "u", "message": "Too slow", "category": "bug"},
        )
    anon.post(
        "/api/ingest/v1/feedback",
        headers=h,
        json={"user_id": "u", "message": "Love it", "category": "praise"},
    )
    items = pro.get("/api/feedback", params={"app_id": app_id}).json()["items"]
    slow = next(i for i in items if i["message"] == "Too slow")
    assert slow["count"] == 3 and len(slow["ids"]) == 3 and len(items) == 2
    assert pro.post("/api/feedback/bulk", json={"ids": slow["ids"], "status": "resolved"}).json() == {
        "updated": 3
    }
    assert pro.get("/api/feedback", params={"app_id": app_id}).json()["counts"]["resolved"] == 3
    assert pro.post("/api/feedback/bulk", json={"ids": slow["ids"]}).json() == {"deleted": 3}
    assert len(pro.get("/api/feedback", params={"app_id": app_id}).json()["items"]) == 1


def test_app_reports(pro, anon, app_backend):  # noqa: F811
    app_id, _uid = _setup(pro, anon, app_backend, "Reports app")
    listed = pro.get(f"/api/reports/app/{app_id}").json()
    assert listed["supported"] and [r["key"] for r in listed["reports"]] == ["overview", "funnel"]
    r = pro.get(f"/api/reports/app/{app_id}/funnel", params={"days": "7"}).json()
    assert r["days"] == "7" and r["sections"][0]["type"] == "kpis"
    broken = pro.get(f"/api/reports/app/{app_id}/broken")
    assert broken.status_code == 502 and "could not be built" in broken.json()["detail"]
    other, _ = _new_app(pro, "No connector reports")
    assert pro.get(f"/api/reports/app/{other}").json() == {"supported": False}


def test_activity_properties_show_and_sort(pro, anon):  # noqa: F811
    app_id, key = _new_app(pro, "Activity")
    h = {"X-DevPulse-Key": key}
    for uid, saves in (("a", 3), ("b", 40), ("c", 7)):
        anon.post(
            "/api/ingest/v1/identify",
            headers=h,
            json={
                "user_id": uid,
                "properties": {"saves": saves, "folders": 1, "storage_bytes": saves * 1000},
            },
        )
    items = pro.get("/api/audience/users", params={"app_id": app_id, "sort": "saves"}).json()["items"]
    assert [u["external_id"] for u in items] == ["b", "c", "a"]
    assert items[0]["activity"] == {"saves": 40, "folders": 1, "storage_bytes": 40000}
    items = pro.get("/api/audience/users", params={"app_id": app_id, "sort": "storage_bytes"}).json()["items"]
    assert items[0]["external_id"] == "b"


def test_all_apps_feedback_lists_connector_feedback(pro, anon, app_backend):  # noqa: F811
    """QA: the badge said 1 new, "All apps" listed nothing while the app itself showed its reviews.
    The "All apps" scope now lists every connector's feedback, and its "new" total is the badge's."""
    app_id, _uid = _setup(pro, anon, app_backend, "All apps fb")
    app_backend.feedback.append(
        {"id": 7, "ids": [7], "count": 1, "user": "Vera", "user_id": 6, "email": "", "category": "feature",
         "message": "Dark mode", "status": "read", "created_at": "17/12/2026 10:00",
         "first_at": "17/12/2026 10:00", "screenshots": []}
    )  # fmt: skip
    every = pro.get("/api/feedback/connected").json()["apps"]
    mine = next(a for a in every if a["id"] == app_id)
    assert mine["name"] == "All apps fb" and len(mine["items"]) == 2
    assert all(g["application_id"] == app_id and g["application"] == "All apps fb" for g in mine["items"])
    new = pro.get("/api/feedback/connected", params={"status": "new"}).json()["apps"]
    assert [g["message"] for g in next(a for a in new if a["id"] == app_id)["items"]] == ["It crashes"]
    own = pro.get("/api/feedback", params={"status": "new"}).json()["counts"]["new"]
    badge = pro.get("/api/feedback/badge").json()
    assert badge["new"] == own + sum(int(a["counts"].get("new") or 0) for a in every)
    # A connector that does not serve feedback is left out; one that fails says so.
    app_backend.fail = (500, {"error": "db down"})
    failed = next(a for a in pro.get("/api/feedback/connected").json()["apps"] if a["id"] == app_id)
    assert failed["error"] == "db down" and failed["items"] == []
    app_backend.fail = (404, {})
    assert all(a["id"] != app_id for a in pro.get("/api/feedback/connected").json()["apps"])


def test_app_logs(pro, anon, app_backend):  # noqa: F811
    app_id, _uid = _setup(pro, anon, app_backend, "Logs app")
    d = pro.get(f"/api/logs/app/{app_id}").json()
    assert d["supported"] and d["counts"] == {"error": 1, "critical": 1}
    assert [x["level"] for x in d["items"]] == ["critical", "error"] and d["items"][1]["email"] == "a@x.com"
    assert len(pro.get(f"/api/logs/app/{app_id}", params={"level": "error"}).json()["items"]) == 1
    assert pro.get(f"/api/logs/app/{app_id}", params={"level": "nope"}).status_code == 422
    assert pro.delete(f"/api/logs/app/{app_id}/1").status_code == 204
    assert pro.delete(f"/api/logs/app/{app_id}/9").status_code == 404
    # A misspelt level must not clear everything.
    assert pro.delete(f"/api/logs/app/{app_id}", params={"level": "nope"}).status_code == 422
    assert pro.delete(f"/api/logs/app/{app_id}", params={"level": "error"}).json() == {"deleted": 2}
    assert app_backend.calls[-1] == ("DELETE", "/logs", {"level": "ERROR"})
    other, _ = _new_app(pro, "No connector logs")
    assert pro.get(f"/api/logs/app/{other}").json() == {"supported": False}


def test_users_filter_by_country_and_sign_in(pro, anon):  # noqa: F811
    app_id, key = _new_app(pro, "Filters")
    for uid, extra in (
        ("a", {"country": "AZ", "auth_provider": "google"}),
        ("b", {"country": "TR"}),
        ("c", {}),
    ):
        anon.post("/api/ingest/v1/identify", headers={"X-DevPulse-Key": key}, json={"user_id": uid, **extra})

    def ids(**params):
        r = pro.get("/api/audience/users", params={"app_id": app_id, **params})
        return {u["external_id"] for u in r.json()["items"]}

    assert ids(country="AZ") == {"a"} and ids(provider="google") == {"a"}
    assert ids(provider="unknown") == {"b", "c"} and ids(country="unknown") == {"c"}
    assert ids(country="TR", provider="google") == set()
