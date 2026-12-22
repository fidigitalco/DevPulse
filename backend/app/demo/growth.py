"""Demo ad campaigns and store reviews: fictional, deterministic, flagged ``is_demo``."""

import random
import zlib
from datetime import date, datetime, time, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import AdCampaign, AdSpend, Application, StoreReview, Workspace

HISTORY_DAYS = 120
CHANNELS = {"apple_ads": "Apple Ads", "google_ads": "Google Ads", "meta_ads": "Meta Ads"}
# (profile slug, provider, campaign, cents per day, cents per click, installs per click)
CAMPAIGNS = (
    ("save-and-do", "apple_ads", "Brand · Search", 2400, 62, 0.58),
    ("save-and-do", "apple_ads", "Category · To-do", 5200, 118, 0.44),
    ("save-and-do", "google_ads", "App campaign · Tier 1", 6100, 41, 0.21),
    ("vyntro", "meta_ads", "Reels · Creators", 8800, 54, 0.17),
    ("vyntro", "google_ads", "App campaign · Video editors", 4700, 36, 0.19),
)
REVIEWS = (
    ("save-and-do", "app_store_connect", 5, "Finally stuck with one", "Tried a dozen to-do apps. This is the only one I still open every morning.", "miles_k", "USA", 1, None),
    ("save-and-do", "app_store_connect", 2, "Widget stopped updating", "Since the last update the home screen widget shows yesterday's tasks.", "Jo_R", "GBR", 2, None),
    ("save-and-do", "google_play_console", 5, "", "Clean, fast and it syncs with my tablet without any setup.", "Priya N.", "en", 3, None),
    ("save-and-do", "google_play_console", 4, "", "Great app. Would love recurring tasks every second weekday.", "Tomasz W.", "en", 6, "Thanks! Custom repeats are coming in the next version."),
    ("save-and-do", "app_store_connect", 5, "Worth the subscription", "Shared lists alone are worth it for our family.", "hannahb", "AUS", 9, None),
    ("vyntro", "app_store_connect", 4, "Great templates", "Export is quick. I wish there were more free fonts.", "reelsbyleo", "USA", 2, None),
    ("vyntro", "google_play_console", 1, "", "Too many ads between exports, had to uninstall.", "Marco D.", "en", 4, None),
    ("vyntro", "google_play_console", 5, "", "Best editor I have used on a mid-range phone.", "Aigerim S.", "en", 7, None),
    ("vyntro", "app_store_connect", 3, "Crashes on long clips", "Fine for short videos, but clips over ten minutes crash on export.", "tk_films", "DEU", 11, "Fixed in 4.2.1, please update and let us know."),
    ("pocket-ledger", "google_play_console", 5, "", "Simple budget tracking that does not need my bank login.", "Elena P.", "en", 5, None),
)  # fmt: skip


def _rng(*parts: object) -> random.Random:
    return random.Random(zlib.crc32(":".join(map(str, parts)).encode()))


def refresh_demo_growth(db: Session, ws: Workspace, today: date, live: frozenset[str]) -> None:
    """Replace the demo campaigns and reviews. Providers in ``live`` have real data and get none."""
    for model in (AdCampaign, StoreReview):  # ad_spend rows go with their campaign
        db.execute(delete(model).where(model.workspace_id == ws.id, model.is_demo.is_(True)))
    apps = {
        a.demo_profile["slug"]: a.id
        for a in db.scalars(
            select(Application).where(
                Application.workspace_id == ws.id, Application.demo_profile.is_not(None)
            )
        )
    }
    for slug, provider, name, daily, cpc, rate in CAMPAIGNS:
        if slug not in apps or provider in live:
            continue
        campaign = AdCampaign(
            workspace_id=ws.id,
            application_id=apps[slug],
            provider=provider,
            channel=CHANNELS[provider],
            external_id=f"demo:{slug}:{name}"[:200],
            name=name,
            is_demo=True,
        )
        db.add(campaign)
        db.flush()
        rng = _rng(slug, name)
        rows = []
        for i in range(HISTORY_DAYS):
            spend = round(daily * (1 + 0.35 * i / HISTORY_DAYS) * rng.uniform(0.78, 1.18))
            clicks = round(spend / cpc * rng.uniform(0.9, 1.1))
            rows.append(
                dict(
                    workspace_id=ws.id,
                    campaign_id=campaign.id,
                    day=today - timedelta(days=HISTORY_DAYS - 1 - i),
                    spend_minor=spend,
                    currency="USD",
                    impressions=round(clicks * rng.uniform(22, 34)),
                    clicks=clicks,
                    installs=round(clicks * rate * rng.uniform(0.85, 1.15)),
                )
            )
        db.execute(AdSpend.__table__.insert(), rows)
    for i, (slug, provider, rating, title, body, author, place, days_ago, reply) in enumerate(REVIEWS):
        if slug not in apps or provider in live:
            continue
        at = datetime.combine(today - timedelta(days=days_ago), time(8 + i, 7 * i % 60))
        db.add(
            StoreReview(
                workspace_id=ws.id,
                application_id=apps[slug],
                provider=provider,
                store_ref="",
                external_id=f"demo:{i}",
                rating=rating,
                title=title,
                body=body,
                author=author,
                territory=place if provider == "app_store_connect" else "",
                language=place if provider == "google_play_console" else "",
                reviewed_at=at,
                reply=reply,
                replied_at=at + timedelta(days=1) if reply else None,
                is_demo=True,
            )
        )
    db.flush()
