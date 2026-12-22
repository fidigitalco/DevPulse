from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.auth.ratelimit import MAX_FAILURES
from app.auth.sessions import COOKIE_NAME, hash_token
from app.config import get_settings
from app.db import SessionLocal
from app.main import app
from app.models import AuthSession, User
from tests.conftest import PASSWORD, USER_A, login, register


def _token(c: TestClient) -> str:
    return c.cookies.get(COOKIE_NAME)


def test_register_sets_secure_cookie_and_hides_secrets(anon):
    res = register(anon, "Bob Builder", "Bob.Builder@Example.com")
    body = res.json()
    assert body["user"]["email"] == "bob.builder@example.com"  # normalised
    assert [w["role"] for w in body["workspaces"]] == ["owner"]
    assert PASSWORD not in res.text and "password_hash" not in res.text and "scrypt" not in res.text
    token = _token(anon)
    assert token and token not in res.text  # the token only travels in the cookie
    cookie = res.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/api" in cookie

    # The new workspace has its own demo data.
    dash = anon.get("/api/analytics/dashboard?preset=30d").json()
    assert dash["status"]["has_data"] and dash["status"]["is_demo"]


def test_database_stores_only_token_hash(anon):
    register(anon, "Hash Check", "hash.check@example.com")
    token = _token(anon)
    with SessionLocal() as db:
        hashes = set(db.scalars(select(AuthSession.token_hash)))
        user = db.scalar(select(User).where(User.email == "hash.check@example.com"))
    assert token not in hashes and hash_token(token) in hashes
    assert user.password_hash.startswith("scrypt$") and PASSWORD not in user.password_hash


def test_duplicate_email_is_rejected_case_insensitively(anon):
    res = anon.post(
        "/api/auth/register", json={"name": "Dup", "email": USER_A["email"].upper(), "password": PASSWORD}
    )
    assert res.status_code == 409


def test_password_rules(anon):
    short = anon.post("/api/auth/register", json={"name": "S", "email": "s@example.com", "password": "short"})
    assert short.status_code == 422
    blank = anon.post(
        "/api/auth/register", json={"name": "  ", "email": "b@example.com", "password": PASSWORD}
    )
    assert blank.status_code == 422


def test_login_failures_look_identical(anon):
    wrong = anon.post("/api/auth/login", json={"email": USER_A["email"], "password": "wrong password!"})
    unknown = anon.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": "wrong password!"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Invalid email or password"}
    assert COOKIE_NAME not in anon.cookies


def test_login_me_logout_flow(anon):
    login(anon, USER_A["email"].upper())  # email is case-insensitive
    token = _token(anon)
    me = anon.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["user"]["email"] == USER_A["email"]
    assert anon.post("/api/auth/logout").status_code == 204
    assert anon.get("/api/auth/me").status_code == 401
    # The revoked token is refused even when replayed as a Bearer token.
    with TestClient(app) as other:
        assert other.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_bearer_token_works_without_cookie(anon):
    login(anon, USER_A["email"])
    token = _token(anon)
    with TestClient(app) as api_client:
        res = api_client.get("/api/applications", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200
        bad = api_client.get("/api/applications", headers={"Authorization": "Bearer not-a-real-token"})
        assert bad.status_code == 401
        assert bad.headers["www-authenticate"] == "Bearer"


def test_expired_and_idle_sessions_are_rejected(anon):
    login(anon, USER_A["email"])
    h = hash_token(_token(anon))
    with SessionLocal() as db:
        db.execute(
            update(AuthSession)
            .where(AuthSession.token_hash == h)
            .values(expires_at=datetime.now() - timedelta(seconds=1))
        )
        db.commit()
    assert anon.get("/api/auth/me").status_code == 401

    login(anon, USER_A["email"])
    h = hash_token(_token(anon))
    idle = timedelta(days=get_settings().session_idle_days, hours=1)
    with SessionLocal() as db:
        db.execute(
            update(AuthSession).where(AuthSession.token_hash == h).values(last_used_at=datetime.now() - idle)
        )
        db.commit()
    assert anon.get("/api/auth/me").status_code == 401


def test_inactive_user_cannot_sign_in_or_use_sessions(anon):
    register(anon, "Inactive", "inactive@example.com")
    with SessionLocal() as db:
        db.execute(update(User).where(User.email == "inactive@example.com").values(is_active=False))
        db.commit()
    assert anon.get("/api/auth/me").status_code == 401
    res = anon.post("/api/auth/login", json={"email": "inactive@example.com", "password": PASSWORD})
    assert res.status_code == 401


def test_login_rate_limit(anon):
    for _ in range(MAX_FAILURES):
        assert (
            anon.post("/api/auth/login", json={"email": USER_A["email"], "password": "nope nope"}).status_code
            == 401
        )
    blocked = anon.post("/api/auth/login", json={"email": USER_A["email"], "password": PASSWORD})
    assert blocked.status_code == 429  # even the right password, until the window passes


def test_cross_origin_cookie_writes_are_rejected(client):
    evil = client.post("/api/applications/999/delete", headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    res = client.patch(
        "/api/workspace", json={"name": "Hijacked"}, headers={"Origin": "https://evil.example"}
    )
    assert res.status_code == 403
    assert client.get("/api/settings").json()["workspace"]["name"] != "Hijacked"
    # The configured frontend origin is allowed.
    ok = client.patch("/api/workspace", json={"name": "Mine"}, headers={"Origin": "http://localhost:5173"})
    assert ok.status_code == 200
    # Reads are not affected.
    assert client.get("/api/settings", headers={"Origin": "https://evil.example"}).status_code == 200


def test_bearer_requests_skip_origin_check(anon):
    login(anon, USER_A["email"])
    token = _token(anon)
    with TestClient(app) as api_client:
        res = api_client.patch(
            "/api/workspace",
            json={"name": "Via API"},
            headers={"Authorization": f"Bearer {token}", "Origin": "https://tool.example"},
        )
        assert res.status_code == 200


def test_registration_can_be_disabled(anon):
    cfg = get_settings()
    cfg.allow_registration = False
    try:
        res = anon.post(
            "/api/auth/register", json={"name": "N", "email": "n@example.com", "password": PASSWORD}
        )
        assert res.status_code == 403
    finally:
        cfg.allow_registration = True


def test_changing_email_to_a_taken_one_is_refused(client, make_user):
    other = make_user("Taken")
    taken = other.get("/api/auth/me").json()["user"]["email"]
    assert client.patch("/api/me", json={"email": taken.upper()}).status_code == 409
