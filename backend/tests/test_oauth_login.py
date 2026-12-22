"""Signing in with Google and Apple, against a fake token endpoint."""

import time
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth import oauth
from app.config import get_settings
from app.db import SessionLocal
from app.main import app
from app.models import AuthSession, User, UserIdentity, Workspace
from tests.conftest import PASSWORD, login, register

URL = "https://app.example"
KEY = ec.generate_private_key(ec.SECP256R1())
PEM = KEY.private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
).decode()


class Provider:
    """Answers the token request with an ID token built from ``claims``."""

    def __init__(self):
        self.claims: dict = {}
        self.requests: list[tuple[str, dict]] = []
        self.status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        self.requests.append((str(request.url), body))
        if self.status != 200:
            return httpx.Response(self.status, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"id_token": jwt.encode(self.claims, "x" * 32, algorithm="HS256")})


@pytest.fixture()
def provider(monkeypatch):
    cfg = get_settings()
    for name, value in {
        "public_url": URL,
        "google_oauth_client_id": "google-client",
        "google_oauth_client_secret": "google-secret",
        "apple_client_id": "com.example.web",
        "apple_team_id": "TEAM123456",
        "apple_key_id": "KEY1234567",
        "apple_private_key": PEM.replace("\n", "\\n"),
        "allow_registration": True,
    }.items():
        monkeypatch.setattr(cfg, name, value)
    fake = Provider()
    monkeypatch.setattr(oauth, "make_http_client", lambda: httpx.Client(transport=httpx.MockTransport(fake)))
    return fake


@pytest.fixture()
def web():
    with TestClient(app, base_url=URL, follow_redirects=False) as c:
        yield c


def _start(c, provider: str) -> dict[str, str]:
    res = c.get(f"/api/auth/oauth/{provider}/start")
    assert res.status_code == 303
    return {k: v[0] for k, v in parse_qs(urlsplit(res.headers["location"]).query).items()}


def _claims(q: dict, sub: str, email: str, **more) -> dict:
    return {
        "iss": "https://accounts.google.com",
        "aud": q["client_id"],
        "sub": sub,
        "email": email,
        "email_verified": True,
        "nonce": q["nonce"],
        "exp": int(time.time()) + 600,
        "name": "Gina Google",
        **more,
    }


def _google(c, provider: Provider, sub: str, email: str, **more) -> str:
    """A whole Google sign-in; returns where the browser ends up."""
    q = _start(c, "google")
    provider.claims = _claims(q, sub, email, **more)
    res = c.get("/api/auth/oauth/google/callback", params={"code": "c", "state": q["state"]})
    assert res.status_code == 303
    return res.headers["location"]


def _error(location: str) -> str:
    assert location.startswith(f"{URL}/login?")
    return parse_qs(urlsplit(location).query)["oauth_error"][0]


def test_only_configured_providers_are_offered(web, monkeypatch, provider):
    assert web.get("/api/auth/providers").json() == {"google": True, "apple": True}
    monkeypatch.setattr(get_settings(), "public_url", "http://app.example")  # Apple needs HTTPS
    assert web.get("/api/auth/providers").json() == {"google": True, "apple": False}
    monkeypatch.setattr(get_settings(), "public_url", "")
    assert web.get("/api/auth/providers").json() == {"google": False, "apple": False}
    assert web.get("/api/auth/oauth/google/start").status_code == 404
    assert web.get("/api/auth/oauth/google/callback").status_code == 404
    assert web.get("/api/auth/oauth/other/start").status_code == 404


def test_google_creates_an_account_once(web, provider):
    assert _google(web, provider, "g-1", "Gina@Example.com") == f"{URL}/"
    url, body = provider.requests[0]
    assert url == oauth.GOOGLE_TOKEN
    assert body["redirect_uri"] == f"{URL}/api/auth/oauth/google/callback"
    assert len(body["code_verifier"]) >= 43
    me = web.get("/api/auth/me").json()
    assert (me["user"]["name"], me["user"]["email"]) == ("Gina Google", "gina@example.com")
    assert me["user"]["email_verified_at"]
    assert me["user"]["has_password"] is False
    assert len(me["workspaces"]) == 1
    # The permanent id decides next time, even with another address.
    web.cookies.clear()
    assert _google(web, provider, "g-1", "renamed@example.com") == f"{URL}/"
    assert web.get("/api/auth/me").json()["user"]["id"] == me["user"]["id"]


def test_google_opens_a_verified_account_and_keeps_its_password(web, provider, anon):
    register(anon, "Vera", "vera@example.com")
    with SessionLocal() as db:
        db.scalar(select(User).where(User.email == "vera@example.com")).email_verified_at = db.scalar(
            select(AuthSession.created_at).limit(1)
        )
        db.commit()
    assert _google(web, provider, "g-vera", "vera@example.com") == f"{URL}/"
    assert web.get("/api/auth/me").json()["user"]["has_password"] is True
    login(anon, "vera@example.com", PASSWORD)


def test_unproven_password_does_not_survive_the_owner_signing_in(web, provider, anon):
    register(anon, "Squatter", "owner@example.com")
    assert (
        _google(web, provider, "g-owner", "owner@example.com")
        == f"{URL}/settings?tab=account&password_removed=1"
    )
    assert anon.get("/api/auth/me").status_code == 401
    body = {"email": "owner@example.com", "password": PASSWORD}
    assert anon.post("/api/auth/login", json=body).status_code == 401
    assert web.get("/api/auth/me").json()["user"]["email"] == "owner@example.com"


def test_refusals(web, provider, monkeypatch, anon):
    def bad(address: str = "bad@example.com", **more):
        return _error(_google(web, provider, "g-bad", address, **more))

    assert bad(email_verified=False) == "unverified"
    assert bad("") == "unverified"
    assert bad(nonce="other") == bad(aud="other") == bad(iss="https://evil.example") == "failed"
    assert bad(exp=int(time.time()) - 600) == "failed"
    provider.status = 400
    assert bad() == "failed"
    provider.status = 200
    monkeypatch.setattr(get_settings(), "allow_registration", False)
    assert bad() == "closed"
    monkeypatch.setattr(get_settings(), "allow_registration", True)
    with SessionLocal() as db:
        assert db.scalar(select(User.id).where(User.email == "bad@example.com")) is None

    assert _google(web, provider, "g-off", "off@example.com") == f"{URL}/"
    with SessionLocal() as db:
        db.scalar(select(User).where(User.email == "off@example.com")).is_active = False
        db.commit()
    web.cookies.clear()
    assert _error(_google(web, provider, "g-off", "off@example.com")) == "disabled"
    assert _error(_google(web, provider, "g-off-2", "off@example.com")) == "disabled"


def test_the_answer_must_belong_to_this_browser(web, provider):
    path = "/api/auth/oauth/google/callback"
    q = _start(web, "google")
    assert _error(web.get(path, params={"code": "c", "state": "forged"}).headers["location"]) == "expired"
    # The state is used up by the first answer, and another browser has none.
    answer = {"code": "c", "state": q["state"]}
    assert _error(web.get(path, params=answer).headers["location"]) == "expired"
    q = _start(web, "google")
    cancelled = {"error": "access_denied", "state": q["state"]}
    assert _error(web.get(path, params=cancelled).headers["location"]) == "cancelled"
    # An answer started with one provider is not accepted for the other.
    q = _start(web, "google")
    res = web.post("/api/auth/oauth/apple/callback", data={"code": "c", "state": q["state"]})
    assert _error(res.headers["location"]) == "expired"
    assert provider.requests == []


def test_apple_posts_its_answer(web, provider):
    res = web.get("/api/auth/oauth/apple/start")
    cookie = res.headers["set-cookie"].lower()
    assert "samesite=none" in cookie and "secure" in cookie and "httponly" in cookie
    q = {k: v[0] for k, v in parse_qs(urlsplit(res.headers["location"]).query).items()}
    assert q["response_mode"] == "form_post"
    provider.claims = {
        "iss": oauth.APPLE,
        "aud": "com.example.web",
        "sub": "a-1",
        "email": "x1@privaterelay.appleid.com",
        "email_verified": "true",
        "nonce": q["nonce"],
        "exp": int(time.time()) + 600,
    }
    form = {"code": "c", "state": q["state"], "user": '{"name":{"firstName":"Ada","lastName":"Apple"}}'}
    res = web.post("/api/auth/oauth/apple/callback", data=form, headers={"Origin": oauth.APPLE})
    assert res.headers["location"] == f"{URL}/"
    assert web.get("/api/auth/me").json()["user"]["name"] == "Ada Apple"
    url, body = provider.requests[0]
    assert url == "https://appleid.apple.com/auth/token"
    secret = jwt.decode(body["client_secret"], KEY.public_key(), ["ES256"], audience=oauth.APPLE)
    assert (secret["iss"], secret["sub"]) == ("TEAM123456", "com.example.web")
    assert jwt.get_unverified_header(body["client_secret"])["kid"] == "KEY1234567"


def test_account_without_a_password(web, provider):
    _google(web, provider, "g-np", "np@example.com")
    with SessionLocal() as db:
        session = db.scalar(select(AuthSession).order_by(AuthSession.id.desc()).limit(1))
        fresh = session.created_at
        session.created_at = fresh.replace(year=fresh.year - 1)
        db.commit()
    headers = {"Origin": URL}
    new = {"password": "a brand new password"}
    old = web.post("/api/auth/change-password", json=new, headers=headers)
    assert (old.status_code, old.json()["detail"]["code"]) == (403, "reauth")
    assert web.post("/api/auth/delete-account", json={}, headers=headers).status_code == 403
    web.cookies.clear()
    _google(web, provider, "g-np", "np@example.com")
    assert web.post("/api/auth/change-password", json=new, headers=headers).status_code == 204
    assert web.get("/api/auth/me").json()["user"]["has_password"] is True
    # From now on the password is asked for again.
    assert web.post("/api/auth/delete-account", json={}, headers=headers).status_code == 403
    ok = web.post("/api/auth/delete-account", json=new, headers=headers)
    assert ok.status_code == 204
    with SessionLocal() as db:
        assert db.scalar(select(User.id).where(User.email == "np@example.com")) is None
        assert db.scalar(select(UserIdentity.id).where(UserIdentity.subject == "g-np")) is None
        assert db.scalar(select(Workspace.id).where(Workspace.name.like("np%"))) is None
