"""Password reset, address verification, changing the password and deleting the account."""

import re

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import User, Workspace
from tests.conftest import PASSWORD, login

NEW = "another long password"


@pytest.fixture()
def mail(monkeypatch):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "smtp_host", "smtp.example")
    monkeypatch.setattr(cfg, "smtp_from", "devpulse@app.example")
    monkeypatch.setattr(cfg, "public_url", "https://app.example")
    box = []
    monkeypatch.setattr(
        "app.services.account_mail.send_email", lambda to, subject, body: box.append((to, subject, body))
    )
    return box


def _token(body: str) -> str:
    return re.search(r"https://app\.example/[\w-]+#token=([\w-]+)", body).group(1)


def _me(c) -> dict:
    return c.get("/api/auth/me").json()["user"]


def test_reset_password(make_user, anon, mail):
    c = make_user("Reset")
    email = _me(c)["email"]
    mail.clear()
    unknown = anon.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    known = anon.post(
        "/api/auth/forgot-password", json={"email": email.upper()}, headers={"host": "evil.example"}
    )
    assert (unknown.status_code, unknown.json()) == (known.status_code, known.json()) == (202, {"ok": True})
    assert [m[0] for m in mail] == [email]
    first = _token(mail[0][2])
    anon.post("/api/auth/forgot-password", json={"email": email})
    token = _token(mail[1][2])
    # A newer link voids the older one, and a verification link is not a reset link.
    bad = {"token": first, "password": NEW}
    assert anon.post("/api/auth/reset-password", json=bad).status_code == 400
    assert anon.post("/api/auth/verify-email", json={"token": token}).status_code == 400
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": "short"}).status_code == 422
    body = {"token": token, "password": NEW}
    assert anon.post("/api/auth/reset-password", json=body).status_code == 204
    assert anon.post("/api/auth/reset-password", json=body).status_code == 400  # single use
    assert c.get("/api/auth/me").status_code == 401  # every device is signed out
    login(anon, email, NEW)
    assert _me(anon)["email_verified_at"]


def test_reset_needs_mail_and_is_limited(anon, mail, monkeypatch):
    for _ in range(5):
        assert anon.post("/api/auth/forgot-password", json={"email": "x@example.com"}).status_code == 202
    assert anon.post("/api/auth/forgot-password", json={"email": "x@example.com"}).status_code == 429
    monkeypatch.setattr(get_settings(), "public_url", "")
    assert anon.post("/api/auth/forgot-password", json={"email": "y@example.com"}).status_code == 409


def test_verify_email(make_user, mail):
    c = make_user("Verify")
    assert _me(c)["email_verified_at"] is None and len(mail) == 1
    token = _token(mail[0][2])
    # The link proves the address it was sent to, not one entered later.
    moved = f"moved.{_me(c)['email']}"
    r = c.patch("/api/me", json={"email": moved, "current_password": PASSWORD})
    assert r.status_code == 200, r.text
    assert mail[-1][0] == moved
    assert c.post("/api/auth/verify-email", json={"token": token}).status_code == 400
    assert c.post("/api/auth/verify-email", json={"token": _token(mail[-1][2])}).status_code == 204
    assert _me(c)["email_verified_at"]
    n = len(mail)
    assert c.post("/api/auth/resend-verification").status_code == 202 and len(mail) == n


def test_change_password(make_user, anon):
    c = make_user("Change")
    email = _me(c)["email"]
    login(anon, email)
    wrong = {"current_password": "not it", "password": NEW}
    assert c.post("/api/auth/change-password", json=wrong).status_code == 403
    r = c.post("/api/auth/change-password", json={"current_password": PASSWORD, "password": NEW})
    assert r.status_code == 204
    assert c.get("/api/auth/me").status_code == 200 and anon.get("/api/auth/me").status_code == 401


def test_delete_account(make_user):
    c = make_user("Leaver")
    email, ws_id = _me(c)["email"], c.get("/api/auth/me").json()["workspaces"][0]["id"]
    assert c.post("/api/auth/delete-account", json={"password": "wrong one"}).status_code == 403
    assert c.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 204
    assert c.get("/api/auth/me").status_code == 401
    with SessionLocal() as db:
        assert db.get(Workspace, ws_id) is None
        assert db.scalar(select(User).where(User.email == email)) is None


def test_free_history_is_30_days(client):
    with SessionLocal() as db:
        db.get(Workspace, client.get("/api/auth/me").json()["workspaces"][0]["id"]).plan = "free"
        db.commit()
    url = "/api/analytics/dashboard"
    assert client.get(url, params={"preset": "30d"}).status_code == 200
    assert client.get(url, params={"preset": "custom", "start": "2026-01-01", "end": "2026-01-31"}).status_code == 402
    assert client.get(url, params={"preset": "this_month"}).status_code == 200
