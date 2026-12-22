"""Tracked links: short /go/<slug> links that tell where a user came from.

A link is shared as text (Instagram bio, TikTok, a Telegram post, an ad). When someone opens it:

1. the click is counted and stored with a keyed hash of the visitor's IP (never the IP itself);
2. the visitor is redirected to the store for their device: Google Play gets an install referrer
   (``utm_source``/``utm_campaign``) that the app can read on first launch, the App Store gets a
   campaign token (``ct``) that also shows up in App Store Connect;
3. when the app then identifies a *new* user from the same network within 48 hours, and the app
   did not report a source itself, the user is credited to the link's source and campaign.
"""

import re
import secrets
from datetime import datetime, timedelta
from typing import Annotated
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.api.deps import DB
from app.models import Application, AppUser, LinkClick, TrackedLink
from app.plans import require_feature
from app.security import keyed_hash

router = APIRouter(tags=["links"])

MATCH_WINDOW = timedelta(hours=48)
SLUG_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/l/i
_SOURCE_RE = re.compile(r"[^a-z0-9_.-]+")


# ------------------------------------------------------------------------------- helpers
def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else ""


def ip_fingerprint(request: Request) -> str:
    ip = client_ip(request)
    return keyed_hash(ip) if ip else ""


def device_platform(user_agent: str) -> str:
    ua = user_agent.lower()
    if "android" in ua:
        return "android"
    if any(k in ua for k in ("iphone", "ipad", "ipod")) or ("macintosh" in ua and "mobile" in ua):
        return "ios"
    return "web"


def _with_params(url: str, params: dict[str, str]) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update(params)
    return urlunsplit(parts._replace(query=urlencode(query)))


def link_campaign(link: TrackedLink) -> str:
    return link.campaign or link.slug


def destination(link: TrackedLink, platform: str) -> str | None:
    """Where a visitor on ``platform`` goes, with the attribution parameters the store keeps."""
    campaign = link_campaign(link)
    if platform == "android" and link.android_url:
        if "play.google.com" in link.android_url:
            referrer = urlencode(
                {"utm_source": link.source, "utm_campaign": campaign, "utm_content": link.slug}
            )
            return _with_params(link.android_url, {"referrer": referrer})
        return link.android_url
    if platform == "ios" and link.ios_url:
        if "apps.apple.com" in link.ios_url:
            return _with_params(link.ios_url, {"ct": link.slug, "mt": "8"})
        return link.ios_url
    return link.web_url or link.ios_url or link.android_url or None


def attribute_from_click(db: Session, app: Application, user: AppUser, ip_hash: str, now: datetime) -> bool:
    """Credit a new user without a source to the latest unmatched click from the same network."""
    if not ip_hash or user.source:
        return False
    conds = [
        LinkClick.application_id == app.id,
        LinkClick.ip_hash == ip_hash,
        LinkClick.app_user_id.is_(None),
        LinkClick.clicked_at >= now - MATCH_WINDOW,
        # Only users who first appeared after the click came from it.
        LinkClick.clicked_at <= user.first_seen_at + timedelta(minutes=5),
    ]
    if user.platform in ("ios", "android"):
        conds.append(LinkClick.platform == user.platform)
    click = db.scalar(select(LinkClick).where(and_(*conds)).order_by(LinkClick.clicked_at.desc()).limit(1))
    if click is None:
        return False
    link = db.get(TrackedLink, click.link_id)
    if link is None:
        return False
    user.source = link.source
    user.campaign = link_campaign(link)
    click.app_user_id = user.id
    return True


# ----------------------------------------------------------------------------- public redirect
@router.get("/go/{slug}", include_in_schema=False)
def follow(slug: str, request: Request, db: DB):
    link = db.scalar(select(TrackedLink).where(TrackedLink.slug == slug.lower()))
    if link is None:
        raise HTTPException(404, "Link not found")
    platform = device_platform(request.headers.get("user-agent", ""))
    target = destination(link, platform)
    if target is None:
        raise HTTPException(404, "This link has no destination yet.")
    # Link previews (Telegram, WhatsApp, iMessage…) fetch the page too: don't count them as clicks.
    ua = request.headers.get("user-agent", "").lower()
    if not any(b in ua for b in ("bot", "preview", "facebookexternalhit", "crawler", "spider", "slurp")):
        link.clicks += 1
        db.add(
            LinkClick(
                link_id=link.id,
                application_id=link.application_id,
                platform=platform,
                ip_hash=ip_fingerprint(request),
                clicked_at=datetime.now(),
            )
        )
        db.commit()
    return RedirectResponse(target, status_code=302, headers={"Cache-Control": "no-store"})


# ----------------------------------------------------------------------------- management API
class LinkCreate(BaseModel):
    application_id: int
    name: Annotated[str, Field(min_length=1, max_length=120)]
    source: Annotated[str, Field(min_length=1, max_length=64)]
    campaign: Annotated[str, Field(max_length=120)] = ""
    ios_url: Annotated[str, Field(max_length=500)] = ""
    android_url: Annotated[str, Field(max_length=500)] = ""
    web_url: Annotated[str, Field(max_length=500)] = ""


def _clean_url(value: str, label: str) -> str:
    v = value.strip()
    if not v:
        return ""
    if not re.match(r"^https?://[^\s/]+\.[^\s]+$", v):
        raise HTTPException(422, f"{label} must be a full https:// address.")
    return v


def _new_slug(db) -> str:
    for _ in range(20):
        slug = "".join(secrets.choice(SLUG_ALPHABET) for _ in range(7))
        if db.scalar(select(TrackedLink.id).where(TrackedLink.slug == slug)) is None:
            return slug
    raise HTTPException(500, "Could not create a link; try again.")


def _out(link: TrackedLink, app_name: str, users: int) -> dict:
    return {
        "id": link.id,
        "slug": link.slug,
        "path": f"/go/{link.slug}",
        "application_id": link.application_id,
        "application_name": app_name,
        "name": link.name,
        "source": link.source,
        "campaign": link_campaign(link),
        "ios_url": link.ios_url,
        "android_url": link.android_url,
        "web_url": link.web_url,
        "clicks": link.clicks,
        "users": users,
        "created_at": link.created_at,
    }


@router.get("/api/links")
def list_links(db: DB, ws: require_feature("sources"), app_id: Annotated[int | None, Query()] = None):
    stmt = select(TrackedLink).where(TrackedLink.workspace_id == ws.id)
    if app_id is not None:
        stmt = stmt.where(TrackedLink.application_id == app_id)
    links = db.scalars(stmt.order_by(TrackedLink.id.desc())).all()
    names = dict(
        db.execute(select(Application.id, Application.name).where(Application.workspace_id == ws.id)).all()
    )
    counts = {
        (a, s, c): n
        for a, s, c, n in db.execute(
            select(AppUser.application_id, AppUser.source, AppUser.campaign, func.count())
            .where(AppUser.workspace_id == ws.id, AppUser.deleted_at.is_(None), AppUser.campaign != "")
            .group_by(AppUser.application_id, AppUser.source, AppUser.campaign)
        ).all()
    }
    return [
        _out(
            link,
            names.get(link.application_id, ""),
            counts.get((link.application_id, link.source, link_campaign(link)), 0),
        )
        for link in links
    ]


@router.post("/api/links", status_code=201)
def create_link(db: DB, ws: require_feature("sources"), body: LinkCreate):
    app = db.get(Application, body.application_id)
    if app is None or app.workspace_id != ws.id:
        raise HTTPException(404, "Application not found")
    source = _SOURCE_RE.sub("_", body.source.strip().lower()).strip("_")[:64]
    if not source:
        raise HTTPException(422, "Source must contain letters or digits.")
    ios = _clean_url(body.ios_url, "App Store link")
    android = _clean_url(body.android_url, "Google Play link")
    web = _clean_url(body.web_url, "Website link")
    if not android and app.bundle_id and "android" in (app.platforms or []):
        android = f"https://play.google.com/store/apps/details?id={app.bundle_id}"
    if not (ios or android or web):
        raise HTTPException(422, "Add at least one destination: App Store, Google Play or a website.")
    link = TrackedLink(
        workspace_id=ws.id,
        application_id=app.id,
        slug=_new_slug(db),
        name=body.name.strip(),
        source=source,
        campaign=body.campaign.strip(),
        ios_url=ios,
        android_url=android,
        web_url=web,
        clicks=0,
        created_at=datetime.now(),
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return _out(link, app.name, 0)


@router.delete("/api/links/{link_id}", status_code=204)
def delete_link(db: DB, ws: require_feature("sources"), link_id: int):
    link = db.get(TrackedLink, link_id)
    if link is None or link.workspace_id != ws.id:
        raise HTTPException(404, "Link not found")
    db.delete(link)
    db.commit()
    return Response(status_code=204)
