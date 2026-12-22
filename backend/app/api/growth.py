"""Ad spend (campaigns, manual entries, CSV import) and store reviews. Both are part of Pro."""

from datetime import date, datetime
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.api.deps import DB, OwnerMembership
from app.currency import is_supported
from app.integrations import REGISTRY, ProviderError
from app.models import AdCampaign, Application, Integration, StoreReview
from app.periods import MAX_RANGE_DAYS
from app.plans import require_feature
from app.repositories.metrics import MANUAL, active_providers
from app.schemas import (
    CampaignOut,
    CampaignUpdate,
    ManualSpendIn,
    ReviewOut,
    ReviewReplyIn,
    ReviewsOut,
    SpendImportIn,
    SpendImportOut,
)
from app.security import CredentialDecryptError
from app.services import sync as live
from app.services.spend_import import ImportFailed, add_manual_spend, import_csv

router = APIRouter(prefix="/api", tags=["growth"])
SpendWS = require_feature("ad_spend")
ReviewWS = require_feature("reviews")


def _check_app(db, ws, app_id: int | None) -> None:
    if app_id is not None:
        app = db.get(Application, app_id)
        if app is None or app.workspace_id != ws.id:
            raise HTTPException(404, "Application not found")


# ------------------------------------------------------------------- ad spend
def _campaign(db, ws, campaign_id: int) -> AdCampaign:
    c = db.get(AdCampaign, campaign_id)
    if c is None or c.workspace_id != ws.id:
        raise HTTPException(404, "Campaign not found")
    return c


@router.patch("/ad-spend/campaigns/{campaign_id}", response_model=CampaignOut)
def assign_campaign(db: DB, ws: SpendWS, campaign_id: int, body: CampaignUpdate):
    """Say which application a campaign promotes. The choice survives later syncs."""
    c = _campaign(db, ws, campaign_id)
    _check_app(db, ws, body.application_id)
    c.application_id, c.assigned_by_user = body.application_id, True
    db.commit()
    return c


@router.delete("/ad-spend/campaigns/{campaign_id}", status_code=204)
def delete_campaign(db: DB, ws: SpendWS, campaign_id: int):
    """Remove a campaign that was entered or imported, with its spend."""
    c = _campaign(db, ws, campaign_id)
    if c.provider != MANUAL:
        raise HTTPException(409, "Campaigns read from an ad platform come back with the next sync.")
    db.delete(c)
    db.commit()


@router.post("/ad-spend/manual", response_model=CampaignOut, status_code=201)
def add_spend(db: DB, ws: SpendWS, body: ManualSpendIn):
    _check_app(db, ws, body.application_id)
    if not body.channel:
        raise HTTPException(422, "Name the channel, for example TikTok.")
    if body.end < body.start:
        raise HTTPException(422, "Start date must be on or before end date.")
    if body.end > date.today():
        raise HTTPException(422, "Spend cannot be entered for future days.")
    if (body.end - body.start).days + 1 > MAX_RANGE_DAYS:
        raise HTTPException(422, f"The range cannot exceed {MAX_RANGE_DAYS} days.")
    if not is_supported(db, body.currency.upper()):
        raise HTTPException(422, f"No exchange rates are available for {body.currency.upper()} yet.")
    c = add_manual_spend(db, ws.id, body)
    db.commit()
    return c


@router.post("/ad-spend/import", response_model=SpendImportOut)
def import_spend(db: DB, ws: SpendWS, body: SpendImportIn):
    _check_app(db, ws, body.application_id)
    supported: dict[str, bool] = {}

    def known(code: str) -> bool:
        if code not in supported:
            supported[code] = is_supported(db, code)
        return supported[code]

    try:
        r = import_csv(
            db, ws.id, body.csv, body.channel.strip(), body.application_id, body.currency.upper(), known
        )
    except ImportFailed as e:
        db.rollback()
        raise HTTPException(422, str(e)) from e
    db.commit()
    return SpendImportOut(rows=r.rows, campaigns=r.campaigns, skipped=r.skipped, errors=r.errors)


# -------------------------------------------------------------------- reviews
@router.get("/reviews", response_model=ReviewsOut)
def list_reviews(
    db: DB,
    ws: ReviewWS,
    app_id: int | None = None,
    rating: Annotated[int | None, Query(ge=1, le=5)] = None,
    store: Literal["app_store_connect", "google_play_console"] | None = None,
    unanswered: bool = False,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    _check_app(db, ws, app_id)
    m = StoreReview
    base = [m.workspace_id == ws.id, m.provider.in_(active_providers(db, ws.id))]
    if app_id is not None:
        base.append(m.application_id == app_id)
    if store is not None:
        base.append(m.provider == store)
    counts = dict(db.execute(select(m.rating, func.count()).where(*base).group_by(m.rating)).all())
    n = sum(counts.values())
    open_ = db.scalar(select(func.count()).select_from(m).where(*base, m.reply.is_(None)))
    where = list(base)
    if rating is not None:
        where.append(m.rating == rating)
    if unanswered:
        where.append(m.reply.is_(None))
    items = db.scalars(
        select(m).where(*where).order_by(m.reviewed_at.desc(), m.id.desc()).offset(offset).limit(limit)
    ).all()
    return ReviewsOut(
        total=db.scalar(select(func.count()).select_from(m).where(*where)),
        average=sum(r * c for r, c in counts.items()) / n if n else None,
        counts={str(r): counts.get(r, 0) for r in range(1, 6)},
        unanswered=open_,
        items=[ReviewOut.model_validate(r) for r in items],
    )


@router.post("/reviews/{review_id}/reply", response_model=ReviewOut)
def reply(db: DB, ws: ReviewWS, _: OwnerMembership, review_id: int, body: ReviewReplyIn):
    """Publish an answer in the store, or replace the earlier one. Owner only: it is public."""
    r = db.get(StoreReview, review_id)
    if r is None or r.workspace_id != ws.id:
        raise HTTPException(404, "Review not found")
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Write an answer first.")
    if r.provider == "google_play_console" and len(text) > 350:
        raise HTTPException(422, "Google Play answers can have 350 characters.")
    if r.is_demo:
        raise HTTPException(409, "This is a demo review; there is nobody to answer.")
    integration = db.scalar(
        select(Integration).where(Integration.workspace_id == ws.id, Integration.provider == r.provider)
    )
    if integration is None or integration.credential is None:
        raise HTTPException(409, "Connect the store first.")
    adapter = REGISTRY[r.provider]
    try:
        with live.make_http_client() as http:
            creds = live.load_credentials(integration)
            adapter.reply_to_review(creds, http, r.store_ref, r.external_id, text)
    except (ProviderError, CredentialDecryptError) as e:
        raise HTTPException(502, str(e)) from e
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Could not reach {adapter.display_name}: {type(e).__name__}") from e
    r.reply, r.replied_at = text, datetime.now()
    db.commit()
    return ReviewOut.model_validate(r)
