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
    Box.calls, Box.users, Box.fail = [], {}, None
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
