"""Admin views over SDK data: users, premium, sources, feedback, crashes, logs, and the SDK key."""

import json
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Select, and_, case, delete, distinct, func, or_, select

from app.api.deps import DB, WS, OwnerMembership
from app.api.ingest import anonymize
from app.integrations.base import InvalidCredentials
from app.integrations.google_auth import parse_service_account
from app.models import (
    AppEvent,
    Application,
    AppUser,
    AppUserDay,
    CrashEvent,
    CrashGroup,
    Feedback,
    LogEntry,
    PushDevice,
)
from app.plans import require_feature
from app.security import encrypt_credentials
from app.services.audience import (
    ensure_ingest_key,
    new_ingest_key,
    workspace_zone,
    zone_day,
    zone_day_start,
    zone_today,
)
from app.services.redact import mask_data, mask_text

router = APIRouter(prefix="/api", tags=["audience"])

ACTIVE_DAYS = 7
AppId = Annotated[int | None, Query()]


def _app_filter(db, ws, app_id: int | None, column):
    if app_id is None:
        return column.in_(select(Application.id).where(Application.workspace_id == ws.id))
    app = db.get(Application, app_id)
    if app is None or app.workspace_id != ws.id:
        raise HTTPException(404, "Application not found")
    return column == app_id


def _app_names(db, ws) -> dict[int, str]:
    return dict(
        db.execute(select(Application.id, Application.name).where(Application.workspace_id == ws.id)).all()
    )


def _active_days():
    """Distinct active days per user (join on ``app_user_id``)."""
    return select(AppUserDay.app_user_id, func.count().label("n")).group_by(AppUserDay.app_user_id).subquery()


def _sessions_expr(active_days):
    """Sessions per user, the one definition every page shows (Users, user detail, Sources).

    Every active day had at least one session, so the session_start counter is raised to the
    number of active days, and to 2 when the first and last seen days differ (apps that send
    session_start once per install, or never). Needs ``_active_days()`` outer-joined."""
    days_seen = func.coalesce(active_days.c.n, 0)
    span = case((func.date(AppUser.last_seen_at) > func.date(AppUser.first_seen_at), 2), else_=1)
    min_sessions = case((days_seen > span, days_seen), else_=span)
    return case((AppUser.sessions > min_sessions, AppUser.sessions), else_=min_sessions)


def _sessions_of(db, ids) -> dict[int, int]:
    """{app user id: sessions} by ``_sessions_expr``."""
    ids = list(ids)
    if not ids:
        return {}
    days = _active_days()
    rows = db.execute(
        select(AppUser.id, _sessions_expr(days))
        .outerjoin(days, days.c.app_user_id == AppUser.id)
        .where(AppUser.id.in_(ids))
    ).all()
    return {uid: int(n or 0) for uid, n in rows}


def _user_out(u: AppUser, names: dict[int, str], now: datetime, sessions: int | None = None) -> dict:
    return {
        "id": u.id,
        "external_id": u.external_id,
        "application_id": u.application_id,
        "application": names.get(u.application_id, ""),
        "email": u.email,
        "name": u.name,
        "platform": u.platform,
        "auth_provider": u.auth_provider,
        "app_version": u.app_version,
        "device": u.device,
        "country": u.country,
        "language": u.language,
        "source": u.source,
        "campaign": u.campaign,
        "premium": _is_premium(u, now),
        "premium_source": u.premium_source,
        "premium_until": u.premium_until,
        "blocked": u.blocked,
        # The app's own activity counts, when it reports them (list columns and sorting).
        "activity": {
            k: v
            for k, v in (u.properties or {}).items()
            if k in ("saves", "folders", "reminders", "storage_bytes") and isinstance(v, int)
        },
        "sessions": u.sessions if sessions is None else sessions,
        "first_seen_at": u.first_seen_at,
        "last_seen_at": u.last_seen_at,
        "active": u.last_seen_at >= now - timedelta(days=ACTIVE_DAYS),
        "deleted_at": u.deleted_at,
        "is_demo": u.is_demo,
    }


def _is_premium(u: AppUser, now: datetime) -> bool:
    return u.premium and (u.premium_until is None or u.premium_until > now)


def _premium_clause(now: datetime):
    return and_(AppUser.premium.is_(True), or_(AppUser.premium_until.is_(None), AppUser.premium_until > now))


# ------------------------------------------------------------------------------------- users
@router.get("/audience/users")
def list_users(
    db: DB,
    ws: require_feature("users"),
    app_id: AppId = None,
    q: str = "",
    platform: str = "",
    country: str = "",
    provider: str = "",
    premium: bool | None = None,
    status: Literal["all", "active", "inactive", "blocked"] = "all",
    sort: Literal[
        "last_seen", "first_seen", "sessions", "saves", "folders", "reminders", "storage_bytes", "name"
    ] = "last_seen",
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=1, le=200)] = 50,
):
    now = datetime.now()
    stmt: Select = select(AppUser).where(
        _app_filter(db, ws, app_id, AppUser.application_id), AppUser.deleted_at.is_(None)
    )
    if q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(AppUser.email).like(like),
                func.lower(AppUser.name).like(like),
                func.lower(AppUser.external_id).like(like),
            )
        )
    if platform:
        stmt = stmt.where(AppUser.platform == platform)
    # The values the country and sign-in breakdowns count, "unknown" included.
    for column, value in ((AppUser.country, country), (AppUser.auth_provider, provider)):
        if value == "unknown":
            stmt = stmt.where(or_(column.is_(None), column.in_(("", "unknown"))))
        elif value:
            stmt = stmt.where(column == value)
    if premium is True:
        stmt = stmt.where(_premium_clause(now))
    elif premium is False:
        stmt = stmt.where(~_premium_clause(now))
    cutoff = now - timedelta(days=ACTIVE_DAYS)
    if status == "active":
        stmt = stmt.where(AppUser.last_seen_at >= cutoff)
    elif status == "inactive":
        stmt = stmt.where(AppUser.last_seen_at < cutoff)
    elif status == "blocked":
        stmt = stmt.where(AppUser.blocked.is_(True))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    days = _active_days()
    order = {
        "last_seen": AppUser.last_seen_at.desc(),
        "first_seen": AppUser.first_seen_at.desc(),
        "sessions": _sessions_expr(days).desc(),
        "name": AppUser.name.asc(),
        # Activity the app reports in properties (SaveDo: saves, folders, reminders, storage).
        **{
            k: func.coalesce(AppUser.properties[k].as_integer(), 0).desc()
            for k in ("saves", "folders", "reminders", "storage_bytes")
        },
    }[sort]
    rows = db.execute(
        stmt.add_columns(_sessions_expr(days))
        .outerjoin(days, days.c.app_user_id == AppUser.id)
        .order_by(order, AppUser.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    ).all()
    names = _app_names(db, ws)
    return {
        "items": [_user_out(u, names, now, int(n or 0)) for u, n in rows],
        "total": total,
        "page": page,
        "pages": max(1, -(-total // per_page)),
        "per_page": per_page,
    }


def _buckets(db, base, column, now, limit: int | None = None) -> list[dict]:
    """Users per value of ``column``. Without a limit the buckets add up to all users; the UI folds
    the long tail into an "other" row so shares stay of the same total."""
    cutoff = now - timedelta(days=ACTIVE_DAYS)
    rows = db.execute(
        select(
            column,
            func.count(),
            func.sum(case((AppUser.last_seen_at >= cutoff, 1), else_=0)),
            func.sum(case((_premium_clause(now), 1), else_=0)),
        )
        .where(base)
        .group_by(column)
        .order_by(func.count().desc())
        .limit(limit)
    ).all()
    merged: dict[str, list[int]] = {}
    for k, n, a, p in rows:  # NULL, "" and "unknown" are the same "unknown" bucket
        m = merged.setdefault("" if k in (None, "", "unknown") else k, [0, 0, 0])
        m[0] += n
        m[1] += int(a or 0)
        m[2] += int(p or 0)
    rows = sorted(((k, *v) for k, v in merged.items()), key=lambda r: -r[1])
    return [{"key": k or "", "users": n, "active": int(a or 0), "pro": int(p or 0)} for k, n, a, p in rows]


@router.get("/audience/stats")
def user_stats(db: DB, ws: require_feature("users"), app_id: AppId = None):
    now = datetime.now()
    in_app = _app_filter(db, ws, app_id, AppUser.application_id)
    base = and_(in_app, AppUser.deleted_at.is_(None))

    def count(*where) -> int:
        return db.scalar(select(func.count()).select_from(AppUser).where(*where)) or 0

    # Days are the workspace's reporting days (Settings → time zone), like every date range, so
    # "today" here is the same day the rest of DevPulse and the app's own reports call today.
    zone = workspace_zone(ws.timezone)
    start = zone_today(zone) - timedelta(days=29)
    since = zone_day_start(start, zone)
    signups = daily_signups(db, base, zone, since)
    dau = _daily_active(db, ws, app_id, since, zone)
    days = [start + timedelta(days=i) for i in range(30)]
    versions: dict[str, dict[str, int]] = {}
    for plat, ver, n in db.execute(
        select(AppUser.platform, AppUser.app_version, func.count())
        .where(base)
        .group_by(AppUser.platform, AppUser.app_version)
    ):
        # NULL and "" land in the same bucket: add, do not overwrite.
        bucket = versions.setdefault(plat or "unknown", {})
        bucket[ver or ""] = bucket.get(ver or "", 0) + n
    return {
        "total": count(base),
        "active": count(base, AppUser.last_seen_at >= now - timedelta(days=ACTIVE_DAYS)),
        "active_30d": count(base, AppUser.last_seen_at >= now - timedelta(days=30)),
        "new_30d": count(base, AppUser.first_seen_at >= now - timedelta(days=30)),
        "pro": count(base, _premium_clause(now)),
        "blocked": count(base, AppUser.blocked.is_(True)),
        "deleted": count(in_app, AppUser.deleted_at.is_not(None)),
        "active_window_days": ACTIVE_DAYS,
        "platform": _buckets(db, base, AppUser.platform, now),
        "country": _buckets(db, base, AppUser.country, now),
        "provider": _buckets(db, base, AppUser.auth_provider, now),
        "versions": [
            {
                "platform": plat,
                "users": sum(v.values()),
                "versions": sorted(
                    ({"version": k, "users": n} for k, n in v.items()),
                    key=lambda x: _version_key(x["version"]),
                    reverse=True,
                ),
            }
            for plat, v in sorted(versions.items())
        ],
        "daily": [
            {"day": d.isoformat(), "signups": signups.get(str(d), 0), "active": dau.get(str(d), 0)}
            for d in days
        ],
    }


def daily_signups(db, where, zone, since: datetime) -> dict[str, int]:
    """New users per reporting day of ``zone``: users matching ``where`` by the day they were first
    seen. Bucketed here rather than with SQL date(), which would cut days at the server's midnight."""
    out: dict[str, int] = {}
    for (ts,) in db.execute(select(AppUser.first_seen_at).where(where, AppUser.first_seen_at >= since)):
        d = zone_day(ts, zone).isoformat()
        out[d] = out.get(d, 0) + 1
    return out


def _daily_active(db, ws, app_id, since: datetime, zone=None) -> dict[str, int]:
    """Distinct active users per reporting day: SDK activity days, events, and each user's first
    and last seen day (so days before activity days were recorded are not empty)."""
    in_app = _app_filter(db, ws, app_id, AppUser.application_id)
    pairs: set[tuple[str, int]] = set()
    # Activity days are recorded as dates already.
    pairs.update(
        (str(d), uid)
        for d, uid in db.execute(
            select(func.date(AppUserDay.day), AppUserDay.app_user_id).where(
                _app_filter(db, ws, app_id, AppUserDay.application_id), AppUserDay.day >= since.date()
            )
        ).all()
    )
    timed = (
        select(AppEvent.occurred_at, AppEvent.app_user_id)
        .where(
            _app_filter(db, ws, app_id, AppEvent.application_id),
            AppEvent.occurred_at >= since,
            AppEvent.app_user_id.is_not(None),
        )
        .distinct(),
        select(AppUser.first_seen_at, AppUser.id).where(in_app, AppUser.first_seen_at >= since),
        select(AppUser.last_seen_at, AppUser.id).where(in_app, AppUser.last_seen_at >= since),
    )
    for q in timed:
        pairs.update((zone_day(ts, zone).isoformat(), uid) for ts, uid in db.execute(q).all())
    out: dict[str, int] = {}
    for d, _uid in pairs:
        out[d] = out.get(d, 0) + 1
    return out


def _version_key(v: str) -> tuple:
    parts = []
    for p in v.replace("-", ".").split("."):
        parts.append((0, int(p), "") if p.isdigit() else (-1, 0, p))
    return tuple(parts)


@router.get("/audience/users/{user_id}")
def user_profile(db: DB, ws: require_feature("users"), user_id: int):
    u = db.get(AppUser, user_id)
    if u is None or u.workspace_id != ws.id:
        raise HTTPException(404, "User not found")
    now = datetime.now()
    out = _user_out(u, _app_names(db, ws), now, _sessions_of(db, [u.id]).get(u.id))
    events = db.scalars(
        select(AppEvent).where(AppEvent.app_user_id == u.id).order_by(AppEvent.occurred_at.desc()).limit(25)
    )
    crashes = db.execute(
        select(CrashEvent, CrashGroup.title)
        .join(CrashGroup)
        .where(CrashEvent.app_user_id == u.id)
        .order_by(CrashEvent.occurred_at.desc())
        .limit(10)
    ).all()
    feedback = db.scalars(
        select(Feedback).where(Feedback.app_user_id == u.id).order_by(Feedback.created_at.desc()).limit(10)
    )
    out.update(
        properties=u.properties or {},
        events=[{"name": e.name, "at": e.occurred_at, "properties": e.properties} for e in events],
        event_counts=dict(
            db.execute(
                select(AppEvent.name, func.count())
                .where(AppEvent.app_user_id == u.id)
                .group_by(AppEvent.name)
                .order_by(func.count().desc())
                .limit(10)
            ).all()
        ),
        crashes=[
            {"group_id": c.group_id, "title": t, "app_version": c.app_version, "at": c.occurred_at}
            for c, t in crashes
        ],
        feedback=[
            {"id": f.id, "category": f.category, "message": f.message, "at": f.created_at} for f in feedback
        ],
        actions_available=bool(
            (app := db.get(Application, u.application_id)) and app.actions_url and app.actions_secret
        ),
        push_devices=db.scalar(
            select(func.count()).select_from(PushDevice).where(PushDevice.app_user_id == u.id)
        ),
    )
    return out


@router.delete("/audience/users/{user_id}", status_code=204)
def erase_user(db: DB, ws: require_feature("users"), user_id: int):
    """Erase a user's personal data (e.g. on a GDPR request). The anonymous row stays counted."""
    u = db.get(AppUser, user_id)
    if u is None or u.workspace_id != ws.id:
        raise HTTPException(404, "User not found")
    if u.deleted_at is None:
        anonymize(db, u, "", "Erased from DevPulse")
    db.commit()


def _by_delete_source(db, deleted) -> dict[str, int]:
    """Deletions per origin; rows from before the origin was recorded were the person's own."""
    out: dict[str, int] = {}
    rows = db.execute(
        select(AppUser.delete_source, func.count()).where(deleted).group_by(AppUser.delete_source)
    )
    for k, n in rows.all():
        out[k or "self"] = out.get(k or "self", 0) + n
    return out


@router.get("/audience/deleted")
def deleted_users(db: DB, ws: require_feature("users"), app_id: AppId = None):
    in_app = _app_filter(db, ws, app_id, AppUser.application_id)
    deleted = and_(in_app, AppUser.deleted_at.is_not(None))
    since = datetime.now() - timedelta(days=30)
    rows = db.scalars(select(AppUser).where(deleted).order_by(AppUser.deleted_at.desc()).limit(100))
    names = _app_names(db, ws)
    return {
        "total": db.scalar(select(func.count()).select_from(AppUser).where(deleted)) or 0,
        "last_30_days": db.scalar(
            select(func.count()).select_from(AppUser).where(deleted, AppUser.deleted_at >= since)
        )
        or 0,
        "by_source": _by_delete_source(db, deleted),
        "by_admin": [
            {"name": k, "count": n}
            for k, n in db.execute(
                select(AppUser.deleted_by, func.count())
                .where(deleted, AppUser.deleted_by != "")
                .group_by(AppUser.deleted_by)
                .order_by(func.count().desc())
            ).all()
        ],
        "by_reason": dict(
            db.execute(
                select(AppUser.delete_reason, func.count()).where(deleted).group_by(AppUser.delete_reason)
            ).all()
        ),
        "items": [
            {
                "id": u.id,
                "application": names.get(u.application_id, ""),
                "platform": u.platform,
                "first_seen_at": u.first_seen_at,
                "deleted_at": u.deleted_at,
                "reason": u.delete_reason,
                "note": u.delete_note,
                "was_premium": u.premium,
                "source": u.source,
                "deleted_source": u.delete_source or "self",
                "via": u.delete_via,
                "deleted_by": u.deleted_by,
            }
            for u in rows
        ],
    }


# ----------------------------------------------------------------------------------- premium
@router.get("/audience/premium")
def premium(db: DB, ws: require_feature("premium"), app_id: AppId = None):
    now = datetime.now()
    base = and_(_app_filter(db, ws, app_id, AppUser.application_id), AppUser.deleted_at.is_(None))
    pro = and_(base, _premium_clause(now))
    total = db.scalar(select(func.count()).select_from(AppUser).where(base)) or 0
    pro_count = db.scalar(select(func.count()).select_from(AppUser).where(pro)) or 0
    breakdown = {"store": 0, "grant": 0, "trial": 0}
    for src, n in db.execute(
        select(AppUser.premium_source, func.count()).where(pro).group_by(AppUser.premium_source)
    ):
        breakdown[src if src in breakdown else "store"] += n
    paying = breakdown["store"]
    soon = now + timedelta(days=7)
    expiring = db.scalar(
        select(func.count())
        .select_from(AppUser)
        .where(pro, AppUser.premium_until.is_not(None), AppUser.premium_until <= soon)
    )
    names = _app_names(db, ws)
    rows = db.scalars(select(AppUser).where(pro).order_by(AppUser.last_seen_at.desc()).limit(500)).all()
    sessions = _sessions_of(db, (u.id for u in rows))
    return {
        "total_users": total,
        "premium_count": pro_count,
        "non_premium": total - pro_count,
        # Conversion counts paying store subscribers only: a trial or access you granted is not a
        # sale. premium_share is everyone with premium access (store + trial + granted).
        "conversion": (paying / total) if total else None,
        "paying_count": paying,
        "premium_share": (pro_count / total) if total else None,
        "breakdown": breakdown,
        "expiring_7d": expiring or 0,
        "users": [_user_out(u, names, now, sessions.get(u.id)) for u in rows],
    }


# ----------------------------------------------------------------------------------- sources
UNKNOWN_SOURCES = {"", "unknown", "(not set)", "not set", "none", "null", "(none)"}


@router.get("/audience/sources")
def sources(
    db: DB,
    ws: require_feature("sources"),
    app_id: AppId = None,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
):
    now = datetime.now()
    since = now - timedelta(days=days)
    in_app = _app_filter(db, ws, app_id, AppUser.application_id)
    # Deleted accounts are left out, as on the Users and Premium pages.
    cohort = and_(in_app, AppUser.deleted_at.is_(None), AppUser.first_seen_at >= since)
    # Distinct active days per user; the first and last seen days count even before days were recorded.
    active_days = _active_days()
    user_sessions = _sessions_expr(active_days)
    rows = db.execute(
        select(
            AppUser.source,
            func.count(),
            func.sum(case((AppUser.last_seen_at >= now - timedelta(days=ACTIVE_DAYS), 1), else_=0)),
            func.sum(case((_premium_clause(now), 1), else_=0)),
            func.sum(
                case(
                    (
                        or_(
                            AppUser.sessions > 1,
                            func.coalesce(active_days.c.n, 1) > 1,
                            func.date(AppUser.last_seen_at) > func.date(AppUser.first_seen_at),
                        ),
                        1,
                    ),
                    else_=0,
                )
            ),
            func.avg(user_sessions),
        )
        .outerjoin(active_days, active_days.c.app_user_id == AppUser.id)
        .where(cohort)
        .group_by(AppUser.source)
        .order_by(func.count().desc())
    ).all()
    # "", NULL, "unknown", "(not set)" … are one "unknown" channel.
    merged: dict[str, list[float]] = {}
    for src, n, active, pro, returning, avg_sessions in rows:
        key = "" if (src or "").strip().lower() in UNKNOWN_SOURCES else src
        m = merged.setdefault(key, [0, 0, 0, 0, 0.0])
        m[0] += n
        m[1] += int(active or 0)
        m[2] += int(pro or 0)
        m[3] += int(returning or 0)
        m[4] += float(avg_sessions or 0) * n
    out = []
    for src, (n, active, pro, returning, session_sum) in sorted(merged.items(), key=lambda kv: -kv[1][0]):
        n = int(n)
        out.append(
            {
                "source": src,
                "users": n,
                "active": int(active),
                "premium": int(pro),
                "returning": int(returning),
                "conversion": pro / n if n else None,
                "retention": active / n if n else None,
                "avg_sessions": round(session_sum / n, 1) if n else 0.0,
            }
        )
    campaigns = db.execute(
        select(AppUser.source, AppUser.campaign, func.count())
        .where(cohort, AppUser.campaign != "")
        .group_by(AppUser.source, AppUser.campaign)
        .order_by(func.count().desc())
        .limit(20)
    ).all()
    events = db.execute(
        select(AppEvent.name, func.count())
        .where(_app_filter(db, ws, app_id, AppEvent.application_id), AppEvent.occurred_at >= since)
        .group_by(AppEvent.name)
        .order_by(func.count().desc())
        .limit(15)
    ).all()
    return {
        "days": days,
        "rows": out,
        "total": sum(r["users"] for r in out),
        "campaigns": [{"source": s or "", "campaign": c, "users": n} for s, c, n in campaigns],
        "events": [{"name": n, "count": c} for n, c in events],
    }


# ---------------------------------------------------------------------------------- feedback
FEEDBACK_STATUSES = ("new", "in_progress", "resolved")


@router.get("/feedback")
def list_feedback(
    db: DB,
    ws: require_feature("feedback"),
    app_id: AppId = None,
    status: str = "",
    category: str = "",
):
    base = _app_filter(db, ws, app_id, Feedback.application_id)
    counts = {s: 0 for s in FEEDBACK_STATUSES}
    counts.update(
        dict(db.execute(select(Feedback.status, func.count()).where(base).group_by(Feedback.status)).all())
    )
    stmt = select(Feedback, AppUser).outerjoin(AppUser, AppUser.id == Feedback.app_user_id).where(base)
    if status:
        stmt = stmt.where(Feedback.status == status)
    if category:
        stmt = stmt.where(Feedback.category == category)
    names = _app_names(db, ws)
    rows = db.execute(stmt.order_by(Feedback.created_at.desc()).limit(300)).all()
    ratings = db.execute(select(func.avg(Feedback.rating), func.count(Feedback.rating)).where(base)).one()
    return {
        "counts": counts,
        "average_rating": round(float(ratings[0]), 2) if ratings[0] is not None else None,
        "ratings": ratings[1],
        "items": _group_feedback(rows, names),
    }


FEEDBACK_RANK = {"new": 0, "in_progress": 1, "resolved": 2}


def _group_feedback(rows, names: dict[int, str]) -> list[dict]:
    """One entry per distinct message from the same person: apps ask more than once, so the
    same text arrives repeatedly. The group's status is the least finished of its parts."""
    groups: dict[tuple, dict] = {}
    for f, u in rows:  # newest first
        key = (f.application_id, f.app_user_id or f"anon:{f.id}", f.category, f.message.strip())
        g = groups.get(key)
        if g is None:
            groups[key] = {
                "id": f.id,
                "ids": [f.id],
                "count": 1,
                "application": names.get(f.application_id, ""),
                "user_id": u.id if u else None,
                "user": (u.name or u.email or u.external_id) if u else "",
                "email": f.email,
                "category": f.category,
                "message": f.message,
                "rating": f.rating,
                "status": f.status,
                "platform": f.platform,
                "app_version": f.app_version,
                "created_at": f.created_at,
                "first_at": f.created_at,
            }
            continue
        g["ids"].append(f.id)
        g["count"] += 1
        g["first_at"] = f.created_at
        if FEEDBACK_RANK.get(f.status, 0) < FEEDBACK_RANK.get(g["status"], 0):
            g["status"] = f.status
    return list(groups.values())[:200]


class FeedbackBulk(BaseModel):
    ids: Annotated[list[int], Field(min_length=1, max_length=1000)]
    status: Literal["new", "in_progress", "resolved"] | None = None


@router.post("/feedback/bulk")
def bulk_feedback(db: DB, ws: require_feature("feedback"), body: FeedbackBulk):
    """Set the status of, or (without a status) delete, a whole group of submissions."""
    rows = db.scalars(select(Feedback).where(Feedback.workspace_id == ws.id, Feedback.id.in_(body.ids))).all()
    for f in rows:
        if body.status:
            f.status = body.status
        else:
            db.delete(f)
    db.commit()
    return {"updated" if body.status else "deleted": len(rows)}


class FeedbackUpdate(BaseModel):
    status: Literal["new", "in_progress", "resolved"]


def _feedback(db, ws, fid: int) -> Feedback:
    f = db.get(Feedback, fid)
    if f is None or f.workspace_id != ws.id:
        raise HTTPException(404, "Feedback not found")
    return f


@router.patch("/feedback/{fid}")
def update_feedback(db: DB, ws: require_feature("feedback"), fid: int, body: FeedbackUpdate):
    f = _feedback(db, ws, fid)
    f.status = body.status
    db.commit()
    return {"id": f.id, "status": f.status}


@router.delete("/feedback/{fid}", status_code=204)
def delete_feedback(db: DB, ws: require_feature("feedback"), fid: int):
    db.delete(_feedback(db, ws, fid))
    db.commit()


# ----------------------------------------------------------------------------------- crashes
def _group_out(g: CrashGroup, users: int, names: dict[int, str]) -> dict:
    return {
        "id": g.id,
        "application": names.get(g.application_id, ""),
        "title": g.title,
        "platform": g.platform,
        "last_version": g.last_version,
        "occurrences": g.occurrences,
        "users_affected": users,
        "first_seen_at": g.first_seen_at,
        "last_seen_at": g.last_seen_at,
        "resolved": g.resolved_at is not None,
        "resolved_at": g.resolved_at,
    }


@router.get("/crashes")
def list_crashes(
    db: DB,
    ws: require_feature("crashes"),
    app_id: AppId = None,
    status: Literal["open", "resolved", "all"] = "open",
):
    base = _app_filter(db, ws, app_id, CrashGroup.application_id)
    # Only this workspace's (and app's) groups: unfiltered, it grouped every crash event stored.
    users = (
        select(CrashEvent.group_id, func.count(distinct(CrashEvent.app_user_id)).label("n"))
        .join(CrashGroup, CrashGroup.id == CrashEvent.group_id)
        .where(base)
        .group_by(CrashEvent.group_id)
        .subquery()
    )
    stmt = select(CrashGroup, users.c.n).outerjoin(users, users.c.group_id == CrashGroup.id).where(base)
    if status == "open":
        stmt = stmt.where(CrashGroup.resolved_at.is_(None))
    elif status == "resolved":
        stmt = stmt.where(CrashGroup.resolved_at.is_not(None))
    names = _app_names(db, ws)
    rows = db.execute(stmt.order_by(CrashGroup.last_seen_at.desc()).limit(300)).all()
    since = datetime.now() - timedelta(days=30)
    daily = db.execute(
        select(func.date(CrashEvent.occurred_at), func.count())
        .join(CrashGroup)
        .where(base, CrashEvent.occurred_at >= since)
        .group_by(func.date(CrashEvent.occurred_at))
    ).all()
    return {
        "open": db.scalar(
            select(func.count()).select_from(CrashGroup).where(base, CrashGroup.resolved_at.is_(None))
        ),
        "resolved": db.scalar(
            select(func.count()).select_from(CrashGroup).where(base, CrashGroup.resolved_at.is_not(None))
        ),
        "crashes_30d": sum(n for _, n in daily),
        "daily": [{"day": str(d), "count": n} for d, n in sorted(daily)],
        "items": [_group_out(g, n or 0, names) for g, n in rows],
    }


def _crash_group(db, ws, gid: int) -> CrashGroup:
    g = db.get(CrashGroup, gid)
    if g is None or g.workspace_id != ws.id:
        raise HTTPException(404, "Crash not found")
    return g


@router.get("/crashes/{gid}")
def crash_detail(db: DB, ws: require_feature("crashes"), gid: int):
    g = _crash_group(db, ws, gid)
    users = db.scalar(select(func.count(distinct(CrashEvent.app_user_id))).where(CrashEvent.group_id == g.id))
    out = _group_out(g, users or 0, _app_names(db, ws))
    events = db.execute(
        select(CrashEvent, AppUser)
        .outerjoin(AppUser, AppUser.id == CrashEvent.app_user_id)
        .where(CrashEvent.group_id == g.id)
        .order_by(CrashEvent.occurred_at.desc())
        .limit(20)
    ).all()
    versions = db.execute(
        select(CrashEvent.app_version, func.count())
        .where(CrashEvent.group_id == g.id)
        .group_by(CrashEvent.app_version)
        .order_by(func.count().desc())
    ).all()
    out.update(
        versions=[{"version": v or "", "count": n} for v, n in versions],
        events=[
            {
                "id": e.id,
                "message": e.message,
                "stack_trace": e.stack_trace,
                "platform": e.platform,
                "app_version": e.app_version,
                "device": e.device,
                "at": e.occurred_at,
                "user_id": u.id if u else None,
                "user": (u.name or u.email or u.external_id) if u else "",
            }
            for e, u in events
        ],
    )
    return out


class CrashUpdate(BaseModel):
    resolved: bool


@router.patch("/crashes/{gid}")
def update_crash(db: DB, ws: require_feature("crashes"), gid: int, body: CrashUpdate):
    g = _crash_group(db, ws, gid)
    g.resolved_at = datetime.now() if body.resolved else None
    db.commit()
    return {"id": g.id, "resolved": body.resolved}


@router.delete("/crashes/{gid}", status_code=204)
def delete_crash(db: DB, ws: require_feature("crashes"), gid: int):
    db.delete(_crash_group(db, ws, gid))
    db.commit()


# -------------------------------------------------------------------------------------- logs
@router.get("/logs")
def list_logs(
    db: DB,
    ws: require_feature("logs"),
    app_id: AppId = None,
    level: str = "",
    q: str = "",
    before_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
):
    base = _app_filter(db, ws, app_id, LogEntry.application_id)
    counts = dict(db.execute(select(LogEntry.level, func.count()).where(base).group_by(LogEntry.level)).all())
    stmt = select(LogEntry, AppUser).outerjoin(AppUser, AppUser.id == LogEntry.app_user_id).where(base)
    if level:
        stmt = stmt.where(LogEntry.level == level)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(func.lower(LogEntry.message).like(like), func.lower(LogEntry.context).like(like))
        )
    if before_id:
        stmt = stmt.where(LogEntry.id < before_id)
    rows = db.execute(stmt.order_by(LogEntry.id.desc()).limit(limit)).all()
    names = _app_names(db, ws)
    return {
        "counts": {lv: counts.get(lv, 0) for lv in ("debug", "info", "warning", "error")},
        "items": [
            {
                "id": e.id,
                "application": names.get(e.application_id, ""),
                "level": e.level,
                # Entries stored before masking existed are masked on the way out.
                "message": mask_text(e.message),
                "context": mask_text(e.context),
                "data": mask_data(e.data or {}),
                "platform": e.platform,
                "app_version": e.app_version,
                "user_id": u.id if u else None,
                "user": (u.name or u.email or u.external_id) if u else "",
                "at": e.occurred_at,
            }
            for e, u in rows
        ],
        "has_more": len(rows) == limit,
    }


@router.delete("/logs/{log_id}", status_code=204)
def delete_log(db: DB, ws: require_feature("logs"), log_id: int):
    e = db.get(LogEntry, log_id)
    if e is None or e.workspace_id != ws.id:
        raise HTTPException(404, "Log entry not found")
    db.delete(e)
    db.commit()


@router.delete("/logs")
def clear_logs(db: DB, ws: require_feature("logs"), app_id: AppId = None, level: str = ""):
    stmt = delete(LogEntry).where(
        LogEntry.workspace_id == ws.id, _app_filter(db, ws, app_id, LogEntry.application_id)
    )
    if level:
        stmt = stmt.where(LogEntry.level == level)
    n = db.execute(stmt).rowcount
    db.commit()
    return {"deleted": n}


# ------------------------------------------------------------------------------- SDK settings
def _own_app(db, ws, app_id: int) -> Application:
    app = db.get(Application, app_id)
    if app is None or app.workspace_id != ws.id:
        raise HTTPException(404, "Application not found")
    return app


def _sdk_out(db, app: Application) -> dict:
    last = db.scalar(select(func.max(AppUser.last_seen_at)).where(AppUser.application_id == app.id))
    return {
        "ingest_key": ensure_ingest_key(db, app),
        "endpoint": "/api/ingest/v1",
        "push_configured": bool(app.push_credential),
        "push_project": app.push_project,
        # Deleted accounts are not users any more: the same count as the Users page.
        "users": db.scalar(
            select(func.count())
            .select_from(AppUser)
            .where(AppUser.application_id == app.id, AppUser.deleted_at.is_(None))
        ),
        "last_seen_at": last,
    }


@router.get("/applications/{app_id}/sdk")
def sdk_settings(db: DB, ws: WS, app_id: int):
    return _sdk_out(db, _own_app(db, ws, app_id))


@router.post("/applications/{app_id}/sdk/rotate")
def rotate_key(db: DB, owner: OwnerMembership, app_id: int):
    app = _own_app(db, owner.workspace, app_id)
    app.ingest_key = new_ingest_key()
    db.commit()
    return _sdk_out(db, app)


class PushCredentialBody(BaseModel):
    service_account_json: str


@router.put("/applications/{app_id}/push")
def set_push_credential(db: DB, owner: OwnerMembership, app_id: int, body: PushCredentialBody):
    app = _own_app(db, owner.workspace, app_id)
    try:
        parse_service_account(body.service_account_json.strip())
    except InvalidCredentials as e:
        raise HTTPException(422, str(e)) from e
    project = json.loads(body.service_account_json).get("project_id") or ""
    if not project:
        raise HTTPException(422, "The service account JSON has no project_id.")
    app.push_credential = encrypt_credentials({"service_account_json": body.service_account_json.strip()})
    app.push_project = project
    db.commit()
    return _sdk_out(db, app)


@router.delete("/applications/{app_id}/push")
def clear_push_credential(db: DB, owner: OwnerMembership, app_id: int):
    app = _own_app(db, owner.workspace, app_id)
    app.push_credential = None
    app.push_project = None
    db.commit()
    return _sdk_out(db, app)
