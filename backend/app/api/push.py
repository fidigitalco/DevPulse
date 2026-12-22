from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import DB, CurrentUser
from app.models import Application, AppUser, PushCampaign
from app.plans import require_feature
from app.services import push as push_service

router = APIRouter(prefix="/api/push", tags=["push"])

Target = Literal["all", "premium", "free", "trial", "expiring", "never_pro", "inactive", "user"]


class CampaignIn(BaseModel):
    application_id: int
    title: Annotated[str, Field(min_length=1, max_length=120)]
    body: Annotated[str, Field(min_length=1, max_length=500)]
    target: Target = "all"
    user_id: int | None = None


def _app(db, ws, app_id: int) -> Application:
    app = db.get(Application, app_id)
    if app is None or app.workspace_id != ws.id:
        raise HTTPException(404, "Application not found")
    return app


def _out(c: PushCampaign, names: dict[int, str]) -> dict:
    return {
        "id": c.id,
        "application_id": c.application_id,
        "application": names.get(c.application_id, ""),
        "title": c.title,
        "body": c.body,
        "target": c.target,
        "recipients": c.recipients,
        "delivered": c.delivered,
        "failed": c.failed,
        "status": c.status,
        "error": c.error,
        "sent_by": c.sent_by,
        "created_at": c.created_at,
        "is_demo": c.is_demo,
    }


@router.get("/campaigns")
def campaigns(db: DB, ws: require_feature("push"), app_id: int | None = None):
    stmt = select(PushCampaign).where(PushCampaign.workspace_id == ws.id)
    if app_id is not None:
        stmt = stmt.where(PushCampaign.application_id == app_id)
    names = dict(
        db.execute(select(Application.id, Application.name).where(Application.workspace_id == ws.id)).all()
    )
    return [_out(c, names) for c in db.scalars(stmt.order_by(PushCampaign.created_at.desc()).limit(200))]


@router.get("/audience")
def audience_size(
    db: DB,
    ws: require_feature("push"),
    application_id: int,
    target: Annotated[Target, Query()] = "all",
    user_id: int | None = None,
):
    app = _app(db, ws, application_id)
    users, devices = push_service.audience(db, app, target, user_id)
    return {"users": users, "devices": len(devices), "push_configured": bool(app.push_credential)}


@router.post("/campaigns", status_code=202)
def send(db: DB, ws: require_feature("push"), user: CurrentUser, body: CampaignIn, tasks: BackgroundTasks):
    app = _app(db, ws, body.application_id)
    if app.is_demo:
        raise HTTPException(409, "Demo applications have no real devices to notify.")
    if not app.push_credential:
        raise HTTPException(409, "Add the app's Firebase service account first (Applications → SDK).")
    if body.target == "user":
        target_user = db.get(AppUser, body.user_id) if body.user_id else None
        if target_user is None or target_user.application_id != app.id:
            raise HTTPException(422, "Choose a user of this application.")
    users, devices = push_service.audience(db, app, body.target, body.user_id)
    if not devices:
        raise HTTPException(422, "No device in this audience has registered for push notifications.")
    c = PushCampaign(
        workspace_id=ws.id,
        application_id=app.id,
        title=body.title,
        body=body.body,
        target=body.target,
        target_user_id=body.user_id if body.target == "user" else None,
        recipients=users,
        status="sending",
        sent_by=user.name,
        created_at=datetime.now(),
    )
    db.add(c)
    db.commit()
    tasks.add_task(push_service.send_campaign, c.id)
    return _out(c, {app.id: app.name})
