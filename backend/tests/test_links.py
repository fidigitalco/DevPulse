"""Tracked links, user counts per application, and the RevenueCat / AdMob connection helpers."""

from urllib.parse import parse_qs, urlsplit

import httpx
from sqlalchemy import delete

from app.db import SessionLocal
from app.integrations.revenuecat import normalize_project_id
from app.models import SubscriptionSnapshot
from tests.test_audience import _new_app, pro  # noqa: F401  (fixture)
from tests.test_live import http  # noqa: F401  (fixture)

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"
ANDROID = "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36"


def _link(c, app_id, **kw):
    body = {
        "application_id": app_id,
        "name": "Bio link",
        "source": "Instagram",
        "ios_url": "https://apps.apple.com/app/id123456789",
        "android_url": "https://play.google.com/store/apps/details?id=com.example.app",
        **kw,
    }
    r = c.post("/api/links", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_link_redirects_per_platform_and_attributes_new_user(pro, anon):  # noqa: F811
    app_id, key = _new_app(pro, "Linked App")
    link = _link(pro, app_id, campaign="winter")
    assert link["source"] == "instagram" and link["path"] == f"/go/{link['slug']}"

    r = anon.get(link["path"], headers={"User-Agent": ANDROID}, follow_redirects=False)
    assert r.status_code == 302
    q = parse_qs(urlsplit(r.headers["location"]).query)
    assert q["id"] == ["com.example.app"]
    assert parse_qs(q["referrer"][0]) == {
        "utm_source": ["instagram"], "utm_campaign": ["winter"], "utm_content": [link["slug"]]}  # fmt: skip

    r = anon.get(link["path"], headers={"User-Agent": IPHONE}, follow_redirects=False)
    assert r.headers["location"].startswith("https://apps.apple.com/app/id123456789?")
    assert f"ct={link['slug']}" in r.headers["location"]

    # A link preview is not a click.
    anon.get(link["path"], headers={"User-Agent": "TelegramBot (like TwitterBot)"}, follow_redirects=False)

    # The app opens on the same network: the new user is credited to the link.
    h = {"X-DevPulse-Key": key}
    anon.post("/api/ingest/v1/identify", headers=h, json={"user_id": "fresh", "platform": "ios"})
    # A user who reports a source keeps it.
    anon.post(
        "/api/ingest/v1/identify",
        headers=h,
        json={"user_id": "own", "platform": "android", "source": "tiktok"},
    )

    users = {
        u["external_id"]: u for u in pro.get("/api/audience/users", params={"app_id": app_id}).json()["items"]
    }
    assert users["fresh"]["source"] == "instagram" and users["fresh"]["campaign"] == "winter"
    assert users["own"]["source"] == "tiktok"

    [row] = [x for x in pro.get("/api/links").json() if x["id"] == link["id"]]
    assert row["clicks"] == 2 and row["users"] == 1

    apps = {a["id"]: a for a in pro.get("/api/applications").json()}
    assert apps[app_id]["users"] == 2 and apps[app_id]["active_users_30d"] == 2
    assert pro.get(f"/api/applications/{app_id}").json()["users"] == 2

    assert pro.delete(f"/api/links/{link['id']}").status_code == 204
    assert anon.get(link["path"], follow_redirects=False).status_code == 404


def test_link_validation_and_plan(pro, client):  # noqa: F811
    app_id, _ = _new_app(pro, "Links Validation")
    r = pro.post("/api/links", json={"application_id": app_id, "name": "x", "source": "tiktok"})
    # The app has no bundle id, so there is no destination.
    assert r.status_code == 422
    r = pro.post(
        "/api/links",
        json={"application_id": app_id, "name": "x", "source": "tiktok", "web_url": "javascript:alert(1)"},
    )
    assert r.status_code == 422


def test_revenuecat_project_id_is_found_and_normalized(client, http):  # noqa: F811
    assert normalize_project_id("https://app.revenuecat.com/projects/1a2b3c4d/apps") == "proj1a2b3c4d"
    assert normalize_project_id("proj1a2b3c4d") == "proj1a2b3c4d"

    def handler(req):
        if req.url.path == "/v2/projects":
            return httpx.Response(200, json={"items": [{"id": "projabc", "name": "Habit"}]})
        if req.url.path == "/v2/projects/projabc/metrics/overview":
            return httpx.Response(
                200, json={"metrics": [{"id": "active_subscriptions", "value": 5}], "currency": "USD"}
            )
        return httpx.Response(404)

    http.handler = staticmethod(handler)
    r = client.post("/api/integrations/revenuecat/connect", json={"credentials": {"secret_api_key": "sk_x"}})
    assert r.status_code == 200, r.text
    assert r.json()["public_credentials"] == {"project_id": "projabc"}
    client.post("/api/integrations/revenuecat/disconnect")
    with SessionLocal() as db:  # disconnecting keeps records; other tests expect none
        db.execute(
            delete(SubscriptionSnapshot).where(
                SubscriptionSnapshot.provider == "revenuecat", SubscriptionSnapshot.is_demo.is_(False)
            )
        )
        db.commit()

    r = client.post(
        "/api/integrations/revenuecat/connect", json={"credentials": {"secret_api_key": "appl_x"}}
    )
    assert r.status_code == 422 and "public SDK key" in r.json()["detail"]

    http.handler = staticmethod(lambda req: httpx.Response(403, json={"message": "missing permission"}))
    r = client.post(
        "/api/integrations/revenuecat/connect",
        json={"credentials": {"secret_api_key": "sk_x", "project_id": "p"}},
    )
    assert r.status_code == 422 and "Charts & metrics" in r.json()["detail"]


def test_admob_publisher_id_is_optional(client, http):  # noqa: F811
    def handler(req):
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "at"})
        if req.url.path == "/v1/accounts":
            return httpx.Response(
                200, json={"account": [{"name": "accounts/pub-77", "publisherId": "pub-77"}]}
            )
        if req.url.path.endswith("networkReport:generate"):
            return httpx.Response(200, json=[{"header": {}}])
        return httpx.Response(404)

    http.handler = staticmethod(handler)
    creds = {"client_id": "cid", "client_secret": "cs", "refresh_token": "rt"}
    r = client.post("/api/integrations/admob/connect", json={"credentials": creds})
    assert r.status_code == 200, r.text
    assert r.json()["public_credentials"]["publisher_id"] == "pub-77"
    assert r.json()["oauth_available"] is False
    client.post("/api/integrations/admob/disconnect")
    assert client.get("/api/integrations/admob/oauth/start").status_code == 404


def test_admob_sign_in_with_google(client, http, monkeypatch):  # noqa: F811
    from app.config import get_settings

    cfg = get_settings()
    monkeypatch.setattr(cfg, "google_oauth_client_id", "server-cid")
    monkeypatch.setattr(cfg, "google_oauth_client_secret", "server-cs")
    origin = cfg.cors_origin_list[0]

    def handler(req):
        if req.url.host == "oauth2.googleapis.com":
            body = parse_qs(req.content.decode())
            if body["grant_type"] == ["authorization_code"]:
                assert body["code"] == ["the-code"] and body["redirect_uri"][0].startswith(origin)
                return httpx.Response(200, json={"access_token": "at", "refresh_token": "rt-from-google"})
            return httpx.Response(200, json={"access_token": "at"})
        if req.url.path == "/v1/accounts":
            return httpx.Response(200, json={"account": [{"name": "accounts/pub-5", "publisherId": "pub-5"}]})
        if req.url.path == "/v1/accounts/pub-5":
            return httpx.Response(200, json={"name": "accounts/pub-5"})
        if req.url.path.endswith("networkReport:generate"):
            return httpx.Response(200, json=[{"header": {}}])
        return httpx.Response(404)

    http.handler = staticmethod(handler)
    adm = next(i for i in client.get("/api/integrations").json() if i["provider"] == "admob")
    assert adm["oauth_available"] is True
    url = client.get("/api/integrations/admob/oauth/start", params={"origin": origin}).json()["url"]
    q = parse_qs(urlsplit(url).query)
    assert q["client_id"] == ["server-cid"] and q["access_type"] == ["offline"]
    assert (
        client.get(
            "/api/integrations/admob/oauth/start", params={"origin": "https://evil.example"}
        ).status_code
        == 422
    )

    r = client.get(
        "/api/integrations/admob/oauth/callback",
        params={"code": "the-code", "state": q["state"][0]},
        follow_redirects=False,
    )
    assert r.status_code == 303 and r.headers["location"].endswith("oauth=connected"), r.headers["location"]
    adm = next(i for i in client.get("/api/integrations").json() if i["provider"] == "admob")
    assert adm["status"] == "connected" and adm["public_credentials"]["publisher_id"] == "pub-5"
    client.post("/api/integrations/admob/disconnect")

    # A tampered state is refused.
    r = client.get("/api/integrations/admob/oauth/callback", params={"code": "x", "state": "nope"})
    assert r.status_code == 400


def test_integration_card_shows_revenue_per_app(client, http):  # noqa: F811
    from datetime import date

    day = date.today().strftime("%Y%m%d")

    def handler(req):
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "at"})
        if req.url.path == "/v1/accounts/pub-1":
            return httpx.Response(200, json={"name": "accounts/pub-1"})
        if req.url.path.endswith("networkReport:generate"):

            def row(app, micros):
                dims = {"DATE": {"value": day}, "APP": {"value": app, "displayLabel": app}}
                mets = {"IMPRESSIONS": {"integerValue": "10"}, "ESTIMATED_EARNINGS": {"microsValue": micros}}
                return {"row": {"dimensionValues": dims, "metricValues": mets}}

            return httpx.Response(200, json=[{"header": {"localizationSettings": {"currencyCode": "USD"}}},
                                             row("Alpha", "2000000"), row("Beta", "500000")])  # fmt: skip
        return httpx.Response(404)

    http.handler = staticmethod(handler)
    creds = {"publisher_id": "pub-1", "client_id": "c", "client_secret": "s", "refresh_token": "r"}
    client.post("/api/integrations/admob/connect", json={"credentials": creds})  # syncs in the background
    out = next(i for i in client.get("/api/integrations").json() if i["provider"] == "admob")
    by_name = {link["external_name"]: link for link in out["app_links"]}
    assert set(by_name) == {"Alpha", "Beta"}
    assert out["currency"]
    assert by_name["Alpha"]["revenue_30d_minor"] > by_name["Beta"]["revenue_30d_minor"] > 0
    assert by_name["Alpha"]["downloads_30d"] == 0  # AdMob reports no downloads
    client.post("/api/integrations/admob/disconnect")
