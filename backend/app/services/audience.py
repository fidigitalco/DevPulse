"""Recording what the DevPulse SDK reports: app users, events, crashes, logs, feedback, push tokens."""

import hashlib
import re
import secrets
from datetime import date, datetime, time, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Application, AppUser, AppUserDay, CrashEvent, CrashGroup

PLATFORMS = {"ios", "android", "web"}
DELETE_REASONS = {
    "not_using",
    "missing_feature",
    "bugs",
    "hard_to_use",
    "too_expensive",
    "other_app",
    "privacy",
    "new_account",
    "other",
}


def new_ingest_key() -> str:
    return "dpk_" + secrets.token_urlsafe(24)


def ensure_ingest_key(db: Session, app: Application) -> str:
    if not app.ingest_key:
        app.ingest_key = new_ingest_key()
        db.commit()
    return app.ingest_key


def norm_platform(value: str | None) -> str:
    v = (value or "").strip().lower()
    return v if v in PLATFORMS else ("unknown" if v else "")


def as_local_naive(ts: datetime) -> datetime:
    """Any offset as the server's naive local time, without moving a future time to now: for dates
    that are meant to be ahead, such as the end of a subscription."""
    return ts.astimezone().replace(tzinfo=None) if ts.tzinfo is not None else ts


def local_naive(ts: datetime | None) -> datetime:
    """Client timestamps (any offset) as the server's naive local time, like the rest of the schema."""
    now = datetime.now()
    if ts is None:
        return now
    if ts.tzinfo is not None:
        ts = ts.astimezone().replace(tzinfo=None)
    return min(ts, now)  # a device clock in the future must not reorder history


def workspace_zone(name: str | None) -> tzinfo | None:
    """The workspace's reporting time zone; None (the server's own) when it is not a valid zone."""
    try:
        return ZoneInfo(name) if name else None
    except (ZoneInfoNotFoundError, ValueError):
        return None


def zone_day(ts: datetime, zone: tzinfo | None) -> date:
    """The reporting day of a stored (naive, server-local) time in ``zone``."""
    return ts.astimezone(zone).date() if zone is not None else ts.date()


def zone_today(zone: tzinfo | None) -> date:
    return datetime.now(zone).date() if zone is not None else date.today()


def zone_day_start(day: date, zone: tzinfo | None) -> datetime:
    """Midnight of ``day`` in ``zone`` as a stored (naive, server-local) time, for range filters."""
    if zone is None:
        return datetime.combine(day, time.min)
    return datetime.combine(day, time.min, tzinfo=zone).astimezone().replace(tzinfo=None)


def get_or_create_user(db: Session, app: Application, external_id: str, when: datetime) -> AppUser:
    user = db.scalar(
        select(AppUser).where(AppUser.application_id == app.id, AppUser.external_id == external_id)
    )
    if user is not None:
        if when.date() != user.last_seen_at.date():
            record_active_day(db, user, when)
        if when > user.last_seen_at:
            user.last_seen_at = when
        return user
    user = AppUser(
        workspace_id=app.workspace_id,
        application_id=app.id,
        external_id=external_id,
        first_seen_at=when,
        last_seen_at=when,
        properties={},
    )
    try:
        with db.begin_nested():
            db.add(user)
    except IntegrityError:  # created by a concurrent request
        user = db.scalar(
            select(AppUser).where(AppUser.application_id == app.id, AppUser.external_id == external_id)
        )
    else:
        record_active_day(db, user, when)
        user.created_now = True  # not a column: lets the caller announce a new sign-up once
    return user


def record_active_day(db: Session, user: AppUser, when: datetime) -> None:
    """Remember that ``user`` was active on ``when``'s day (once per user and day)."""
    day = when.date()
    exists = db.scalar(select(AppUserDay.id).where(AppUserDay.app_user_id == user.id, AppUserDay.day == day))
    if exists is not None:
        return
    try:
        with db.begin_nested():
            db.add(
                AppUserDay(
                    workspace_id=user.workspace_id,
                    application_id=user.application_id,
                    app_user_id=user.id,
                    day=day,
                )
            )
    except IntegrityError:  # recorded by a concurrent request
        pass


_ADDR = re.compile(r"0x[0-9a-fA-F]+|\b\d+\b")


def crash_fingerprint(message: str, stack_trace: str) -> tuple[str, str]:
    """(fingerprint, title). Groups by the exception's first line and the top frames, ignoring
    addresses, line numbers and ids, so the same bug in different builds lands in one group."""
    title = (message.strip().splitlines() or ["Unknown error"])[0][:300]
    frames = [ln.strip() for ln in stack_trace.splitlines() if ln.strip()][:5]
    basis = _ADDR.sub("#", title.split(":")[0] + "\n" + "\n".join(frames))
    return hashlib.sha1(basis.encode()).hexdigest(), title


def record_crash(
    db: Session,
    app: Application,
    user: AppUser | None,
    message: str,
    stack_trace: str,
    platform: str,
    app_version: str,
    device: str,
    when: datetime,
) -> CrashGroup:
    fp, title = crash_fingerprint(message, stack_trace)
    group = db.scalar(
        select(CrashGroup).where(CrashGroup.application_id == app.id, CrashGroup.fingerprint == fp)
    )
    if group is None:
        group = CrashGroup(
            workspace_id=app.workspace_id,
            application_id=app.id,
            fingerprint=fp,
            title=title,
            platform=platform,
            occurrences=0,
            first_seen_at=when,
            last_seen_at=when,
        )
        db.add(group)
    group.occurrences += 1
    group.last_seen_at = max(group.last_seen_at, when)
    group.platform = platform or group.platform
    group.last_version = app_version or group.last_version
    # A new occurrence reopens a group that was marked resolved.
    group.resolved_at = None
    db.add(
        CrashEvent(
            group=group,
            app_user_id=user.id if user else None,
            message=message,
            stack_trace=stack_trace,
            platform=platform,
            app_version=app_version,
            device=device,
            occurred_at=when,
        )
    )
    return group


def purge_old_data(db: Session, now: datetime | None = None) -> int:
    """Delete SDK data older than the retention settings. Returns rows deleted."""
    from app.config import get_settings
    from app.models import AppEvent, LogEntry

    cfg = get_settings()
    now = now or datetime.now()
    n = db.execute(
        delete(LogEntry).where(LogEntry.occurred_at < now - timedelta(days=cfg.log_retention_days))
    ).rowcount
    n += db.execute(
        delete(AppEvent).where(AppEvent.occurred_at < now - timedelta(days=cfg.event_retention_days))
    ).rowcount
    crash_cutoff = now - timedelta(days=cfg.crash_retention_days)
    n += db.execute(delete(CrashEvent).where(CrashEvent.occurred_at < crash_cutoff)).rowcount
    n += db.execute(delete(CrashGroup).where(CrashGroup.last_seen_at < crash_cutoff)).rowcount
    db.commit()
    return n
