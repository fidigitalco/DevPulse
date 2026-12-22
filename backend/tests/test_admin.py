"""Super admin: only SUPERADMIN_EMAILS see every account; everyone else is refused."""

from datetime import date, timedelta

import pytest
from conftest import USER_A, login, set_plan
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


@pytest.fixture()
def superadmin(monkeypatch) -> TestClient:
    monkeypatch.setattr(get_settings(), "superadmin_emails", f" {USER_A['email'].upper()} , other@example.com")
    with TestClient(app) as c:
        login(c, USER_A["email"])
        yield c


def test_regular_user_is_refused(make_user):
    c = make_user("Customer")
    assert c.get("/api/auth/me").json()["user"]["is_superadmin"] is False
    for method, path in (
        ("GET", "/api/admin/overview"),
        ("GET", "/api/admin/workspaces"),
        ("PATCH", "/api/admin/workspaces/1/plan"),
        ("PATCH", "/api/admin/users/1"),
    ):
        res = c.request(method, path, json={"plan": "pro"} if "plan" in path else {"is_active": False})
        assert res.status_code == 403, (method, path, res.text)


def test_superadmin_flag_and_overview(superadmin, make_user):
    make_user("Buyer")
    assert superadmin.get("/api/auth/me").json()["user"]["is_superadmin"] is True
    o = superadmin.get("/api/admin/overview").json()
    assert o["users"] >= 2 and o["workspaces"] >= 2
    assert o["users_new_30d"] >= 2
    assert len(o["signups"]) == 30
    assert o["signups"][-1]["day"] == date.today().isoformat()
    assert sum(d["count"] for d in o["signups"]) == o["users_new_30d"]
    # Demo apps are not counted as customer apps.
    assert o["applications"] == 0


def test_workspace_list_search_and_plan_change(superadmin, make_user):
    buyer = make_user("Plan Buyer")
    email = buyer.get("/api/auth/me").json()["user"]["email"]
    set_plan(email, "free")
    rows = superadmin.get("/api/admin/workspaces", params={"q": email.upper()}).json()
    assert len(rows) == 1
    row = rows[0]
    assert row["owner"]["email"] == email
    assert row["effective_plan"] == "free"
    assert row["applications"] == 0 and row["live_integrations"] == []
    # Nothing secret is exposed.
    assert not {"ingest_key", "credentials", "stripe_customer_id"} & set(row)

    until = date.today() + timedelta(days=30)
    res = superadmin.patch(f"/api/admin/workspaces/{row['id']}/plan", json={"plan": "pro", "until": until.isoformat()})
    assert res.status_code == 200, res.text
    assert res.json()["effective_plan"] == "pro"
    assert "users" in buyer.get("/api/settings").json()["plan"]["features"]
    assert [r["id"] for r in superadmin.get("/api/admin/workspaces", params={"plan": "pro"}).json()].count(row["id"]) == 1

    expired = superadmin.patch(
        f"/api/admin/workspaces/{row['id']}/plan", json={"plan": "pro", "until": (date.today() - timedelta(days=1)).isoformat()}
    )
    assert expired.json()["effective_plan"] == "free"
    assert superadmin.patch(f"/api/admin/workspaces/{row['id']}/plan", json={"plan": "free"}).json()["plan_until"] is None
    assert superadmin.patch("/api/admin/workspaces/999999/plan", json={"plan": "pro"}).status_code == 404


def test_disable_user_signs_them_out(superadmin, make_user):
    victim = make_user("Disabled")
    me = victim.get("/api/auth/me").json()["user"]
    res = superadmin.patch(f"/api/admin/users/{me['id']}", json={"is_active": False})
    assert res.status_code == 200 and res.json()["is_active"] is False
    assert victim.get("/api/auth/me").status_code == 401
    assert victim.post("/api/auth/login", json={"email": me["email"], "password": "correct horse battery staple"}).status_code == 401
    assert superadmin.patch(f"/api/admin/users/{me['id']}", json={"is_active": True}).json()["is_active"] is True
    assert victim.post("/api/auth/login", json={"email": me["email"], "password": "correct horse battery staple"}).status_code == 200


def test_cannot_disable_self(superadmin):
    me = superadmin.get("/api/auth/me").json()["user"]
    assert superadmin.patch(f"/api/admin/users/{me['id']}", json={"is_active": False}).status_code == 400
