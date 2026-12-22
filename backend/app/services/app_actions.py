"""Admin connector: the app's own admin API that DevPulse calls to show and manage a user.

DevPulse cannot block an account, delete it or grant Pro by itself: those live in the app's
database. An application can therefore name its *admin connector*, a small signed API on its
backend (``actions_url`` is its base URL, e.g. ``https://api.example.com/api/devpulse/admin``):

    GET    /ping                  {"ok": true, "app": "...", "actions": ["premium", ...]}
    GET    /users/<id>            the account's full profile (see below)
    POST   /users/<id>/premium    {"premium": true, "days": 30 | null} / {"premium": false}
    POST   /users/<id>/block      {"blocked": true | false}
    POST   /users/<id>/message    {"title": "...", "body": "..."}
    DELETE /users/<id>            delete the account

``<id>`` is the app's own user id (the ``user_id`` its SDK / backend sends). Every request is
signed with the shared secret::

    X-DevPulse-Timestamp: <unix seconds>
    X-DevPulse-Signature: hex(HMAC-SHA256(secret, "<ts>\\n<METHOD>\\n<path>\\n" + body))

where ``path`` is the part after the base URL (``/users/42``) and ``body`` the raw request body
(empty for GET and DELETE). The app refuses requests older than five minutes.

The profile is generic, so any app can fill it: ``stats`` [{key, label, value}], ``fields``
[{label, value, kind?}], ``sessions`` / ``devices`` [{platform, active, last_seen, count}],
``storage`` {total_bytes, files, parts[{label, bytes}]}, ``breakdown`` {title, note, items},
``security`` [{at, message}], ``grant`` {active, until, store_active}, ``blocked``, ``staff``
and ``actions`` {premium, block, delete, message}. Labels may be strings or {lang: text}.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import httpx
from sqlalchemy.orm import Session

from app.integrations import make_http_client
from app.models import Application, AppUser
from app.security import decrypt_credentials, encrypt_credentials

USER_ACTIONS = ("block", "unblock", "delete", "grant_premium", "revoke_premium", "notify")
MAX_GRANT_DAYS = 3650
TIMEOUT = httpx.Timeout(20.0, connect=10.0)


class ActionError(Exception):
    """The connector call failed. ``message`` is shown to the admin."""

    def __init__(self, message: str, status: int = 502, code: str = ""):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code  # the app's machine-readable reason, e.g. "no_audience"


def configured(app: Application) -> bool:
    return bool(app.actions_url and app.actions_secret)


def clean_url(url: str) -> str:
    url = url.strip().rstrip("/")
    parts = urlsplit(url)
    local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    if parts.scheme not in ("https", "http") or not parts.hostname or (parts.scheme == "http" and not local):
        raise ActionError("Use an https:// address of your backend (http:// only for localhost).", 422)
    return url


def new_secret() -> str:
    return "dpa_" + secrets.token_urlsafe(32)


def store_secret(app: Application, secret: str) -> None:
    app.actions_secret = encrypt_credentials({"secret": secret})


def _secret(app: Application) -> str:
    return decrypt_credentials(app.actions_secret or "")["secret"]


def signature(secret: str, ts: int, method: str, path: str, body: bytes = b"") -> str:
    msg = f"{ts}\n{method.upper()}\n{path}\n".encode() + body
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def call(
    app: Application, method: str, path: str, payload: dict | None = None, params: dict | None = None
) -> dict:
    """One signed request to the app's admin connector. Returns its JSON answer.

    ``params`` go in the query string, which is not part of the signature (read-only filters)."""
    if not configured(app):
        raise ActionError("The admin connector is not set up for this application.", 409)
    body = json.dumps(payload, separators=(",", ":")).encode() if payload is not None else b""
    ts = int(time.time())
    headers = {
        "X-DevPulse-Timestamp": str(ts),
        "X-DevPulse-Signature": signature(_secret(app), ts, method, path, body),
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    try:
        with make_http_client() as http:
            resp = http.request(
                method, app.actions_url + path, content=body, headers=headers, params=params, timeout=TIMEOUT
            )
    except httpx.HTTPError as e:
        raise ActionError(f"Could not reach the app ({type(e).__name__}).") from e
    try:
        data = resp.json() if resp.content else {}
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    if resp.status_code >= 400:
        detail = str(data.get("error") or data.get("detail") or "")[:300]
        if resp.status_code in (401, 403):
            raise ActionError("The app refused the signature. Check that both sides use the same secret.")
        if resp.status_code == 404 and path.startswith("/users/"):
            raise ActionError("The app has no such account any more.", 404)
        if resp.status_code == 404 and path.startswith("/logs/"):
            raise ActionError("This log entry no longer exists.", 404)
        if resp.status_code == 404 and path.startswith(("/campaigns", "/feedback", "/reports", "/logs")):
            raise ActionError("The app's admin connector has no campaigns.", 404, "unsupported")
        raise ActionError(
            detail or f"The app answered HTTP {resp.status_code}.", 502, str(data.get("code") or "")
        )
    return data


# ----------------------------------------------------------------------- campaigns
def campaigns(app: Application) -> dict:
    """History, audience sizes per segment, the app's automatic messages and languages."""
    return call(app, "GET", "/campaigns")


def send_campaign(app: Application, payload: dict) -> dict:
    return call(app, "POST", "/campaigns", payload)


def translate(app: Application, title: str, body: str) -> dict:
    return call(app, "POST", "/campaigns/translate", {"title": title, "body": body})


def delete_campaign(app: Application, campaign_id: int) -> dict:
    return call(app, "DELETE", f"/campaigns/{campaign_id}")


def ping(app: Application) -> dict:
    return call(app, "GET", "/ping")


def profile(app: Application, user: AppUser) -> dict:
    return call(app, "GET", f"/users/{_id(user)}")


def _id(user: AppUser) -> str:
    """The app's user id, safe in a path."""
    ext = user.external_id
    if not ext or "/" in ext or ext.startswith("deleted:"):
        raise ActionError("This user has no account id the app can look up.", 409)
    return ext


def perform(db: Session, app: Application, user: AppUser, action: str, params: dict, actor: str) -> dict:
    """Carry out ``action`` for ``user`` through the connector, then mirror it in DevPulse."""
    if action not in USER_ACTIONS:
        raise ActionError("Unknown action.", 422)
    if user.deleted_at is not None:
        raise ActionError("This account was already deleted.", 409)
    uid = _id(user)
    if action in ("block", "unblock"):
        answer = call(app, "POST", f"/users/{uid}/block", {"blocked": action == "block"})
        user.blocked = bool(answer.get("blocked", action == "block"))
    elif action == "grant_premium":
        days = params.get("days")
        if days is not None and (not isinstance(days, int) or not 1 <= days <= MAX_GRANT_DAYS):
            raise ActionError(f"Days must be between 1 and {MAX_GRANT_DAYS}, or empty for no end date.", 422)
        answer = call(app, "POST", f"/users/{uid}/premium", {"premium": True, "days": days})
        user.premium = True
        user.ever_premium = True
        user.premium_source = "grant"
        if "premium_until" in answer:
            user.premium_until = _until(answer.get("premium_until"))
        else:
            user.premium_until = datetime.now() + timedelta(days=days) if days else None
    elif action == "revoke_premium":
        answer = call(app, "POST", f"/users/{uid}/premium", {"premium": False})
        if user.premium_source == "grant":
            user.premium, user.premium_source, user.premium_until = False, "", None
    elif action == "notify":
        title = str(params.get("title") or "").strip()[:100]
        body = str(params.get("body") or "").strip()[:500]
        if not title or not body:
            raise ActionError("Write a title and a message.", 422)
        answer = call(app, "POST", f"/users/{uid}/message", {"title": title, "body": body})
    else:  # delete
        answer = call(app, "DELETE", f"/users/{uid}")
        from app.api.ingest import anonymize  # local import: ingest imports services

        anonymize(db, user, "", "")
        user.delete_source = "admin"
        user.delete_via = "devpulse"
        user.deleted_by = actor[:160]
    return answer


def _until(value) -> datetime | None:
    """An ISO time from the app as the server's naive local time, like every other column."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt


# ------------------------------------------------------------------------ feedback
def feedback(app: Application, status: str = "", category: str = "") -> dict:
    """Feedback grouped like the app's panel: {counts, items, statuses, categories}."""
    return call(app, "GET", "/feedback", params={"status": status, "category": category})


def feedback_status(app: Application, ids: list[int], status: str) -> dict:
    return call(app, "POST", "/feedback/bulk", {"ids": ids, "status": status})


def feedback_delete(app: Application, ids: list[int]) -> dict:
    return call(app, "DELETE", "/feedback/bulk", {"ids": ids})


# ---------------------------------------------------------------------------- logs
def logs(
    app: Application,
    level: str = "",
    q: str = "",
    before_id: int | None = None,
    since: datetime | None = None,
) -> dict:
    """The app's own log, newest first: {counts: {LEVEL: n}, items, has_more}.

    ``since`` (ISO 8601, UTC) asks for entries no older than DevPulse's log retention; a connector
    that ignores it still has older entries filtered out before they are shown."""
    params = {"level": level, "q": q, "before_id": before_id or ""}
    if since is not None:
        params["since"] = since.isoformat()
    return call(app, "GET", "/logs", params=params)


def log_delete(app: Application, log_id: int) -> dict:
    return call(app, "DELETE", f"/logs/{log_id}")


def logs_clear(app: Application, level: str = "") -> dict:
    """Clear one level, or the whole log when ``level`` is empty."""
    return call(app, "DELETE", "/logs", {"level": level})


# ------------------------------------------------------------------------- reports
def reports(app: Application) -> list[dict]:
    """The reports the app offers: [{key, title, filters?}]."""
    return call(app, "GET", "/reports").get("reports") or []


def report(app: Application, key: str, params: dict) -> dict:
    """One report: {key, sections: [...]} (see SaveDo's api/devpulse_reports.py for the format)."""
    return call(app, "GET", f"/reports/{key}", params=params)
