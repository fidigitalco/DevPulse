"""Telegram, Slack and Discord channels for the daily report and alerts (Pro)."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select

from app.api.deps import DB, OwnerMembership
from app.models import MessageChannel
from app.plans import require_feature
from app.schemas import ChannelIn, ChannelOut, ChannelUpdate
from app.services import channels as svc

router = APIRouter(prefix="/api/channels", tags=["channels"])
ProWS = require_feature("channels")
MAX_CHANNELS = 10


def _out(ch: MessageChannel) -> ChannelOut:
    return ChannelOut(
        id=ch.id,
        kind=ch.kind,
        label=ch.label,
        pending=ch.pending_code is not None,
        connect_url=svc.connect_url(ch),
        code=ch.pending_code,
        daily_report=ch.daily_report,
        alerts=ch.alerts,
        report_hour=ch.report_hour,
        last_report_on=ch.last_report_on,
        last_error=ch.last_error,
    )


def _get(db, ws, channel_id: int) -> MessageChannel:
    ch = db.get(MessageChannel, channel_id)
    if ch is None or ch.workspace_id != ws.id:
        raise HTTPException(404, "Channel not found")
    return ch


@router.get("", response_model=list[ChannelOut])
def list_channels(db: DB, ws: ProWS, _: OwnerMembership):
    """Owner only: a pending Telegram code lets whoever has it receive the reports."""
    rows = db.scalars(
        select(MessageChannel).where(MessageChannel.workspace_id == ws.id).order_by(MessageChannel.id)
    )
    return [_out(c) for c in rows]


@router.post("", response_model=ChannelOut, status_code=201)
def add_channel(db: DB, ws: ProWS, _: OwnerMembership, body: ChannelIn):
    count = db.scalar(
        select(func.count()).select_from(MessageChannel).where(MessageChannel.workspace_id == ws.id)
    )
    if count >= MAX_CHANNELS:
        raise HTTPException(409, f"A workspace can have {MAX_CHANNELS} channels.")
    try:
        ch, _link = svc.create_channel(db, ws, body.kind, body.secret)
    except svc.ChannelError as e:
        raise HTTPException(422, str(e)) from e
    return _out(ch)


@router.post("/{channel_id}/confirm", response_model=ChannelOut)
def confirm(db: DB, ws: ProWS, _: OwnerMembership, channel_id: int):
    """Telegram: check whether the code has arrived from a chat."""
    ch = _get(db, ws, channel_id)
    try:
        svc.confirm_telegram(db, ws, ch)
    except svc.ChannelError as e:
        raise HTTPException(422, str(e)) from e
    return _out(ch)


@router.post("/{channel_id}/test", response_model=ChannelOut)
def send_report_now(db: DB, ws: ProWS, _: OwnerMembership, channel_id: int):
    """Send yesterday's report now, also with demo data, to see what it looks like."""
    from datetime import timedelta

    ch = _get(db, ws, channel_id)
    if ch.pending_code:
        raise HTTPException(409, "Connect the chat first.")
    ok = svc.send_to(db, ch, svc.daily_report(db, ws, svc.workspace_now(ws).date() - timedelta(days=1)))
    db.commit()
    if not ok:
        raise HTTPException(502, ch.last_error)
    return _out(ch)


@router.patch("/{channel_id}", response_model=ChannelOut)
def update_channel(db: DB, ws: ProWS, _: OwnerMembership, channel_id: int, body: ChannelUpdate):
    ch = _get(db, ws, channel_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(ch, k, v)
    db.commit()
    return _out(ch)


@router.delete("/{channel_id}", status_code=204)
def delete_channel(db: DB, ws: ProWS, _: OwnerMembership, channel_id: int):
    db.delete(_get(db, ws, channel_id))
    db.commit()
