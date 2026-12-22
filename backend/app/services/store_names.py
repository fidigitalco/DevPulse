"""Real names for applications a sync created under a bundle id ("com.droplio.game").

Some reports only carry the package name or SKU (Google Play's statistics files, App Store
sales rows without a title), so a sync can create an application called "app.wearwise". Its
name is then taken from another provider that knows it, or else from the public store listing:
Apple's iTunes lookup API and the Google Play details page.
"""

from __future__ import annotations

import html
import logging
import re
import time

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Application, AppLink

log = logging.getLogger(__name__)

_ID_RE = re.compile(r"^[A-Za-z0-9_\-]+(\.[A-Za-z0-9_\-]+)+$")
_RETRY_AFTER = 24 * 3600  # a listing that was not found is asked again a day later
_misses: dict[tuple[int, str], float] = {}
TIMEOUT = httpx.Timeout(10.0, connect=5.0)


def looks_like_identifier(name: str, app: Application | None = None) -> bool:
    """Whether a name is a bundle id, package name or store id rather than a title."""
    n = (name or "").strip()
    if not n:
        return True
    if app is not None and (n == app.bundle_id or n in (app.store_ids or [])):
        return True
    return n.isdigit() or bool(_ID_RE.match(n))


def better_name(current: str, candidate: str, app: Application | None = None) -> str | None:
    """``candidate`` when it is a real title and ``current`` is only an identifier."""
    if candidate and looks_like_identifier(current, app) and not looks_like_identifier(candidate, app):
        return candidate.strip()[:80]
    return None


def _app_store_name(http: httpx.Client, bundle_id: str | None, apple_ids: list[str]) -> str | None:
    queries = [{"id": x} for x in apple_ids if x.isdigit()]
    if bundle_id:
        queries.append({"bundleId": bundle_id})
    for params in queries:
        r = http.get("https://itunes.apple.com/lookup", params=params, timeout=TIMEOUT)
        if r.status_code != 200:
            continue
        for item in r.json().get("results") or []:
            if item.get("trackName"):
                return str(item["trackName"])
    return None


_PLAY_TITLE = re.compile(
    r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"|<title[^>]*>([^<]+)</title>', re.I
)
_PLAY_SUFFIX = re.compile(r"\s*[-–—]\s*(Apps on Google Play|Google Play)\s*$", re.I)


def _google_play_name(http: httpx.Client, package: str) -> str | None:
    r = http.get(
        "https://play.google.com/store/apps/details",
        params={"id": package, "hl": "en"},
        timeout=TIMEOUT,
    )
    if r.status_code != 200:
        return None
    for m in _PLAY_TITLE.finditer(r.text):
        title = html.unescape(m.group(1) or m.group(2) or "").strip()
        title = _PLAY_SUFFIX.sub("", title).strip()
        if title and title.lower() != "google play" and not looks_like_identifier(title):
            return title
    return None


def store_name(http: httpx.Client, app: Application) -> str | None:
    """The app's title from its public store listing, or None when no listing answers."""
    platforms = set(app.platforms or [])
    ids = [x for x in (app.store_ids or []) if x]
    candidates = [x for x in (app.bundle_id, *ids, app.name) if x and _ID_RE.match(x)]
    apple_ids = [x for x in (*ids, app.name) if x and x.isdigit()]
    if "ios" in platforms or apple_ids:
        name = _app_store_name(http, candidates[0] if candidates else None, apple_ids)
        if name:
            return name
    if "android" in platforms or not platforms or platforms == {"web"}:
        for package in dict.fromkeys(candidates):
            name = _google_play_name(http, package)
            if name:
                return name
    if "ios" not in platforms and candidates:
        return _app_store_name(http, candidates[0], [])
    return None


def fill_store_names(db: Session, workspace_id: int, http: httpx.Client) -> int:
    """Rename this workspace's applications still called by an identifier. Returns how many.

    Another provider's name for the same app is preferred; otherwise the store listing is asked.
    Failures never break a sync: the app keeps its name and is retried a day later."""
    renamed = 0
    apps = db.scalars(
        select(Application).where(Application.workspace_id == workspace_id, Application.is_demo.is_(False))
    ).all()
    now = time.monotonic()
    for app in apps:
        if not looks_like_identifier(app.name, app):
            continue
        name = None
        for ext in db.scalars(select(AppLink.external_name).where(AppLink.application_id == app.id)):
            name = better_name(app.name, ext or "", app)
            if name:
                break
        key = (app.id, app.name)
        if not name and now - _misses.get(key, -_RETRY_AFTER) >= _RETRY_AFTER:
            try:
                name = store_name(http, app)
            except Exception as e:  # noqa: BLE001 - a missing listing is not a sync failure
                log.info("store name lookup failed for %s: %s", app.name, type(e).__name__)
                name = None
            if not name:
                _misses[key] = now
        if name and name != app.name:
            log.info("renamed application %s %r -> %r", app.id, app.name, name)
            app.name = name[:80]
            renamed += 1
    return renamed
