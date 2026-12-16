"""Demo data for the SDK-fed modules (users, events, crashes, logs, feedback, push campaigns).

Deterministic per application and day, flagged ``is_demo``, and regenerated together with the
other demo metrics so it always ends today.
"""

import random
import zlib
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    AppEvent,
    Application,
    AppUser,
    CrashEvent,
    CrashGroup,
    Feedback,
    LogEntry,
    PushCampaign,
    Workspace,
)
from app.services.audience import crash_fingerprint

FIRST = ["Aysel", "Murad", "Leyla", "Elvin", "Nigar", "Kamran", "Emma", "Liam", "Sofia", "Noah",
         "Mia", "Lucas", "Zeynep", "Emre", "Anna", "Ivan", "Sara", "Omar", "Yuki", "Chen"]  # fmt: skip
LAST = ["Aliyev", "Mammadova", "Hasanli", "Smith", "Garcia", "Muller", "Yilmaz", "Kowalski",
        "Rossi", "Petrov", "Tanaka", "Silva", "Kaya", "Novak"]  # fmt: skip
SOURCES = [("instagram", 22), ("tiktok", 18), ("store_search", 25), ("google_ads", 9), ("referral", 8),
           ("direct", 12), ("youtube", 6)]  # fmt: skip
CAMPAIGNS = {"google_ads": ["spring_sale", "brand"], "instagram": ["reels_launch"], "tiktok": ["creator_x"]}
COUNTRIES = [("AZ", 30), ("TR", 18), ("US", 14), ("DE", 8), ("RU", 8), ("GB", 6), ("BR", 5), ("IN", 5),
             ("FR", 3), ("JP", 3)]  # fmt: skip
PROVIDERS = [("google", 45), ("apple", 30), ("email", 25)]
DEVICES = {
    "ios": ["Apple iPhone 15 · iOS 18.2", "Apple iPhone 13 · iOS 17.6", "Apple iPhone XS · iOS 17.5"],
    "android": [
        "Samsung Galaxy S23 · Android 14",
        "Xiaomi Redmi Note 12 · Android 13",
        "Google Pixel 8 · Android 15",
    ],
    "web": ["Chrome 131 · macOS", "Safari 18 · macOS", "Edge 131 · Windows"],
}
VERSIONS = ["2.4.1", "2.4.0", "2.3.2", "2.2.0"]
CRASHES = [
    ("NullPointerException: Attempt to invoke virtual method on a null object reference",
     "at com.app.sync.SyncWorker.doWork(SyncWorker.kt:88)\nat androidx.work.Worker.startWork(Worker.java:92)",
     "android"),
    ("EXC_BAD_ACCESS: KERN_INVALID_ADDRESS at 0x0000000000000010",
     "0 App  ImageCache.decode(_:) + 412\n1 App  FeedViewController.cellForRow + 96", "ios"),
    ("IllegalStateException: Fragment not attached to a context",
     "at com.app.ui.SettingsFragment.onResult(SettingsFragment.kt:141)", "android"),
    ("TypeError: Cannot read properties of undefined (reading 'items')",
     "at renderList (app.js:1203:17)\nat onLoad (app.js:880:5)", "web"),
    ("Fatal error: Index out of range", "0 App  PaywallView.selectPlan(_:) + 88", "ios"),
]  # fmt: skip
LOGS = [
    ("info", "Sync finished", "sync"),
    ("info", "Purchase restored", "billing"),
    ("warning", "Slow response from /api/items (2.8 s)", "network"),
    ("warning", "Image cache over 80% of its limit", "cache"),
    ("error", "Payment sheet failed: network unavailable", "billing"),
    ("error", "Upload failed with status 500", "network"),
    ("debug", "Feature flag paywall_v2 = true", "config"),
]
FEEDBACK = [
    ("bug", "The app freezes when I open a large folder.", 2),
    ("idea", "Please add a dark mode schedule.", 4),
    ("praise", "Love how fast it is, great work!", 5),
    ("question", "How do I move my data to a new phone?", None),
    ("bug", "Notifications arrive twice since the last update.", 3),
    ("idea", "Widgets for the home screen would be amazing.", 5),
    ("other", "Price is a bit high for my country.", 3),
]
REASONS = ["not_using", "too_expensive", "missing_feature", "bugs", "other_app", "privacy", ""]


def _rng(*parts: object) -> random.Random:
    return random.Random(zlib.crc32(":".join(map(str, parts)).encode()))


def _pick(rng: random.Random, weighted: list[tuple[str, int]]) -> str:
    return rng.choices([k for k, _ in weighted], [w for _, w in weighted])[0]


def clear_demo_audience(db: Session, ws: Workspace) -> None:
    for model in (AppEvent, LogEntry, Feedback, PushCampaign, CrashGroup, AppUser):
        db.execute(delete(model).where(model.workspace_id == ws.id, model.is_demo.is_(True)))


def seed_demo_audience(db: Session, ws: Workspace, now: datetime | None = None) -> None:
    now = (now or datetime.now()).replace(microsecond=0)
    clear_demo_audience(db, ws)
    apps = db.scalars(
        select(Application).where(Application.workspace_id == ws.id, Application.demo_profile.is_not(None))
    ).all()
    for app in apps:
        _seed_app(db, ws, app, now)


def _seed_app(db: Session, ws: Workspace, app: Application, now: datetime) -> None:
    rng = _rng(app.id, now.date())
    size = int(app.demo_profile.get("audience", 0) or 60 + (zlib.crc32(app.name.encode()) % 90))
    platforms = app.platforms or ["ios"]
    users: list[AppUser] = []
    for i in range(size):
        first = rng.choice(FIRST)
        last = rng.choice(LAST)
        plat = rng.choice(platforms)
        source = _pick(rng, SOURCES)
        first_seen = now - timedelta(days=rng.betavariate(1.2, 2.5) * 120, minutes=rng.randint(0, 1440))
        idle = rng.expovariate(1 / 9)  # days since last use
        last_seen = max(first_seen, now - timedelta(days=idle, minutes=rng.randint(0, 600)))
        premium = rng.random() < 0.09
        trial = not premium and rng.random() < 0.03
        u = AppUser(
            workspace_id=ws.id,
            application_id=app.id,
            external_id=f"demo-{app.id}-{i}",
            email=f"{first}.{last}{i}@example.com".lower(),
            name=f"{first} {last}",
            platform=plat,
            auth_provider=_pick(rng, PROVIDERS) if plat != "android" or rng.random() < 0.6 else "google",
            app_version=rng.choices(VERSIONS, [50, 25, 15, 10])[0],
            device=rng.choice(DEVICES.get(plat, DEVICES["ios"])),
            country=_pick(rng, COUNTRIES),
            language=rng.choice(["az", "en", "tr", "ru"]),
            source=source,
            campaign=rng.choice(CAMPAIGNS[source]) if source in CAMPAIGNS and rng.random() < 0.7 else "",
            premium=premium or trial,
            ever_premium=bool(premium or trial),
            premium_source="trial"
            if trial
            else (rng.choices(["store", "grant"], [9, 1])[0] if premium else ""),
            premium_until=now + timedelta(days=rng.randint(1, 30)) if trial or premium else None,
            sessions=max(1, int((last_seen - first_seen).days * rng.uniform(0.3, 1.5))),
            first_seen_at=first_seen,
            last_seen_at=last_seen,
            properties={"plan_viewed": rng.random() < 0.4},
            is_demo=True,
        )
        if rng.random() < 0.05:
            u.deleted_at = last_seen
            u.delete_reason = rng.choice(REASONS)
            u.email, u.name, u.external_id = "", "", f"deleted:demo-{app.id}-{i}"
        users.append(u)
    db.add_all(users)
    db.flush()
    live = [u for u in users if u.deleted_at is None]

    events = []
    for u in live:
        if u.last_seen_at < now - timedelta(days=30):
            continue
        for d in range(min(30, (now - u.first_seen_at).days + 1)):
            day = now - timedelta(days=d)
            if day < u.first_seen_at or day > u.last_seen_at + timedelta(days=1) or rng.random() > 0.35:
                continue
            at = day.replace(hour=rng.randint(7, 23), minute=rng.randint(0, 59))
            events.append(_event(ws, app, u, "session_start", min(at, now)))
            if rng.random() < 0.25:
                events.append(
                    _event(ws, app, u, rng.choice(["item_saved", "share", "paywall_view"]), min(at, now))
                )
    for u in live:
        events.append(_event(ws, app, u, "first_open", u.first_seen_at))
        if u.auth_provider:
            events.append(_event(ws, app, u, "signup", u.first_seen_at + timedelta(minutes=2)))
    if events:
        db.execute(AppEvent.__table__.insert(), events)

    for message, stack, plat in CRASHES:
        if plat not in platforms:
            continue
        fp, title = crash_fingerprint(message, stack)
        n = rng.randint(3, 25)
        when = sorted(now - timedelta(hours=rng.uniform(1, 24 * 30)) for _ in range(n))
        g = CrashGroup(
            workspace_id=ws.id,
            application_id=app.id,
            fingerprint=fp,
            title=title,
            platform=plat,
            last_version=VERSIONS[0],
            occurrences=n,
            first_seen_at=when[0],
            last_seen_at=when[-1],
            resolved_at=when[-1] + timedelta(hours=3) if rng.random() < 0.25 else None,
            is_demo=True,
        )
        same_platform = [u for u in live if u.platform == plat] or live
        for t in when:
            u = rng.choice(same_platform)
            g.events.append(
                CrashEvent(
                    app_user_id=u.id,
                    message=message,
                    stack_trace=stack,
                    platform=plat,
                    app_version=rng.choice(VERSIONS[:2]),
                    device=u.device,
                    occurred_at=t,
                )
            )
        db.add(g)

    logs = []
    for _ in range(rng.randint(60, 120)):
        level, msg, ctx = rng.choice(LOGS)
        u = rng.choice(live) if live and rng.random() < 0.8 else None
        logs.append(
            {
                "workspace_id": ws.id,
                "application_id": app.id,
                "app_user_id": u.id if u else None,
                "level": level,
                "message": msg,
                "context": ctx,
                "data": {},
                "platform": u.platform if u else "",
                "app_version": u.app_version if u else "",
                "occurred_at": now - timedelta(minutes=rng.randint(1, 60 * 24 * 7)),
                "is_demo": True,
            }
        )
    db.execute(LogEntry.__table__.insert(), logs)

    for i in range(rng.randint(8, 16)):
        category, message, rating = rng.choice(FEEDBACK)
        u = rng.choice(live) if live else None
        db.add(
            Feedback(
                workspace_id=ws.id,
                application_id=app.id,
                app_user_id=u.id if u else None,
                email=u.email if u else "",
                category=category,
                message=message,
                rating=rating,
                status=rng.choices(["new", "in_progress", "resolved"], [5, 2, 3])[0] if i > 2 else "new",
                platform=u.platform if u else "",
                app_version=u.app_version if u else "",
                created_at=now - timedelta(hours=rng.uniform(1, 24 * 40)),
                is_demo=True,
            )
        )

    for title, body, target, days in (
        ("Your weekly summary is ready", "See what you got done this week.", "all", 3),
        ("Pro is 30% off this weekend", "Unlock unlimited folders and sync.", "free", 10),
        ("We miss you!", "Your saved items are waiting for you.", "inactive", 21),
    ):
        matched = len(live) if target == "all" else rng.randint(len(live) // 5, max(len(live) // 2, 1))
        db.add(
            PushCampaign(
                workspace_id=ws.id,
                application_id=app.id,
                title=title,
                body=body,
                target=target,
                recipients=matched,
                delivered=int(matched * rng.uniform(0.6, 0.85)),
                failed=int(matched * 0.03),
                status="demo",
                sent_by="Demo",
                created_at=now - timedelta(days=days, hours=rng.randint(0, 8)),
                is_demo=True,
            )
        )


def _event(ws, app, u: AppUser, name: str, at: datetime) -> dict:
    return {
        "workspace_id": ws.id,
        "application_id": app.id,
        "app_user_id": u.id,
        "name": name,
        "platform": u.platform,
        "properties": {},
        "occurred_at": at,
        "is_demo": True,
    }
