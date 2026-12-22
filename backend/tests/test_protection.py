"""Every API route except a short public list must refuse requests without a session.

The route list is read from the app's OpenAPI schema (which lists every API operation,
including those of included routers), so a route added later without protection fails here.
"""

import re

import pytest

from app.main import app

PUBLIC = {
    ("GET", "/api/health"),
    ("GET", "/api/auth/providers"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/forgot-password"),
    ("POST", "/api/auth/reset-password"),
    ("POST", "/api/auth/verify-email"),
}


def _api_routes() -> list[tuple[str, str]]:
    paths = app.openapi()["paths"]
    return sorted((m.upper(), p) for p, ops in paths.items() if p.startswith("/api/") for m in ops)


# SDK endpoints are authenticated by the application's ingest key instead of a session.
INGEST = [r for r in _api_routes() if r[1].startswith("/api/ingest/")]
PROTECTED = [r for r in _api_routes() if r not in PUBLIC and r not in INGEST]


def _concrete(path: str) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: "admob" if m.group(1) == "provider" else "1", path)


def test_route_inventory_is_complete():
    assert len(PROTECTED) >= 25
    paths = {p for _, p in PROTECTED}
    for expected in (
        "/api/applications",
        "/api/analytics/dashboard",
        "/api/integrations/{provider}/demo",
        "/api/settings",
        "/api/notifications",
        "/api/demo/reset",
        "/api/demo/clear",
        "/api/auth/me",
        "/api/auth/logout",
    ):
        assert expected in paths


@pytest.mark.parametrize(("method", "path"), PROTECTED, ids=[f"{m} {p}" for m, p in PROTECTED])
def test_unauthenticated_request_is_rejected(anon, method, path):
    res = anon.request(method, _concrete(path), json={} if method in {"POST", "PATCH", "PUT"} else None)
    assert res.status_code == 401, res.text
    assert res.json() == {"detail": "Not authenticated"}


@pytest.mark.parametrize(("method", "path"), sorted(PUBLIC))
def test_public_routes_need_no_session(anon, method, path):
    res = anon.request(method, path, json={} if method == "POST" else None)
    assert res.status_code != 401 or path == "/api/auth/login"


@pytest.mark.parametrize(("method", "path"), INGEST)
def test_ingest_routes_require_the_ingest_key(anon, method, path):
    assert anon.request(method, path, json={}).status_code == 401
    res = anon.request(method, path, json={}, headers={"X-DevPulse-Key": "dpk_wrong"})
    assert res.status_code == 401
    assert res.json() == {"detail": "Unknown ingest key."}
