"""Pro plan billing through Stripe Checkout, the customer portal and webhooks.

Optional: without BILLING_STRIPE_* settings the plan is managed with ``python -m app.cli plan``.
The webhook is the source of truth; the checkout redirect only brings the user back.
"""

import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import or_, select

from app.api.deps import DB, WS, OwnerMembership
from app.config import get_settings
from app.integrations import make_http_client
from app.models import Workspace
from app.plans import PLAN_FEATURES, effective_plan, features

router = APIRouter(prefix="/api/billing", tags=["billing"])

STRIPE = "https://api.stripe.com/v1"
TOLERANCE = 300
PRO_STATUSES = {"active", "trialing", "past_due"}


def plan_out(ws: Workspace) -> dict:
    cfg = get_settings()
    return {
        "plan": ws.plan,
        "effective_plan": effective_plan(ws),
        "plan_until": ws.plan_until,
        "features": features(ws),
        "pro_features": sorted(PLAN_FEATURES["pro"] - PLAN_FEATURES["free"]),
        "billing_configured": cfg.billing_configured,
        "managed_by_server": cfg.default_plan == "pro",
        "has_subscription": bool(ws.stripe_subscription_id),
        "free_app_limit": cfg.free_app_limit,
        "free_history_days": cfg.free_history_days,
    }


@router.get("")
def billing(ws: WS):
    return plan_out(ws)


def _stripe(method: str, path: str, data: dict | None = None) -> dict:
    cfg = get_settings()
    with make_http_client() as http:
        resp = http.request(
            method,
            f"{STRIPE}{path}",
            data=data,
            headers={"Authorization": f"Bearer {cfg.billing_stripe_secret_key}"},
        )
    if resp.status_code >= 400:
        try:
            msg = resp.json()["error"]["message"]
        except (ValueError, KeyError):
            msg = resp.text[:200]
        raise HTTPException(502, f"Stripe: {msg}")
    return resp.json()


# Stripe's prices, kept for a few minutes: (read at, price ids, prices).
_price_cache: tuple[float, tuple[str, str], list[dict]] | None = None
PRICE_TTL = 600


@router.get("/prices")
def prices(_: WS):
    """What Pro costs. With Stripe connected the amounts come from Stripe, so the page always
    shows what will be charged; before that, the PRO_PRICE_* settings are shown."""
    global _price_cache
    cfg = get_settings()
    if not cfg.billing_configured:
        configured = (("month", cfg.pro_price_monthly), ("year", cfg.pro_price_yearly))
        return [
            {"interval": i, "amount": a, "currency": cfg.pro_price_currency.upper()}
            for i, a in configured
            if a > 0
        ]
    ids = (cfg.billing_stripe_price_id, cfg.billing_stripe_price_id_yearly)
    if _price_cache and _price_cache[1] == ids and time.monotonic() - _price_cache[0] < PRICE_TTL:
        return _price_cache[2]
    out = []
    for interval, price_id in zip(("month", "year"), ids, strict=True):
        if price_id:
            p = _stripe("GET", f"/prices/{price_id}")
            out.append({"interval": interval, "amount": p["unit_amount"], "currency": p["currency"].upper()})
    _price_cache = (time.monotonic(), ids, out)
    return out


class CheckoutIn(BaseModel):
    interval: Literal["month", "year"] = "month"


def _base_url(request: Request) -> str:
    return (get_settings().public_url or str(request.base_url)).rstrip("/")


@router.post("/checkout")
def checkout(request: Request, db: DB, owner: OwnerMembership, body: CheckoutIn | None = None):
    cfg = get_settings()
    if not cfg.billing_configured:
        raise HTTPException(409, "Billing is not configured on this server.")
    price_id = cfg.billing_stripe_price_id
    if body and body.interval == "year":
        price_id = cfg.billing_stripe_price_id_yearly
        if not price_id:
            raise HTTPException(409, "Yearly billing is not configured on this server.")
    ws = owner.workspace
    # A second checkout would start a second subscription and charge twice.
    if ws.stripe_subscription_id and effective_plan(ws) == "pro":
        raise HTTPException(409, "This workspace already has an active subscription.")
    if not ws.stripe_customer_id:
        customer = _stripe("POST", "/customers", {"name": ws.name, "metadata[workspace_id]": str(ws.id)})
        ws.stripe_customer_id = customer["id"]
        db.commit()
    base = _base_url(request)
    session = _stripe(
        "POST",
        "/checkout/sessions",
        {
            "mode": "subscription",
            "customer": ws.stripe_customer_id,
            "client_reference_id": str(ws.id),
            "line_items[0][price]": price_id,
            "line_items[0][quantity]": "1",
            "subscription_data[metadata][workspace_id]": str(ws.id),
            "success_url": f"{base}/billing?billing=success",
            "cancel_url": f"{base}/billing?billing=cancelled",
        },
    )
    return {"url": session["url"]}


@router.post("/portal")
def portal(request: Request, owner: OwnerMembership):
    ws = owner.workspace
    if not get_settings().billing_configured or not ws.stripe_customer_id:
        raise HTTPException(409, "There is no subscription to manage.")
    session = _stripe(
        "POST",
        "/billing_portal/sessions",
        {"customer": ws.stripe_customer_id, "return_url": f"{_base_url(request)}/billing"},
    )
    return {"url": session["url"]}


def _ts(v) -> str | None:
    return datetime.fromtimestamp(v).isoformat() if v else None


def _sub_period_end(sub: dict) -> int | None:
    end = sub.get("current_period_end")
    if end is None:
        items = (sub.get("items") or {}).get("data") or []
        end = max((i.get("current_period_end") or 0 for i in items), default=0) or None
    return end


def _subscription_out(sub: dict) -> dict:
    items = (sub.get("items") or {}).get("data") or []
    price = (items[0].get("price") if items else None) or {}
    recurring = price.get("recurring") or {}
    return {
        "status": sub.get("status"),
        "current_period_end": _ts(_sub_period_end(sub)),
        "cancel_at_period_end": bool(sub.get("cancel_at_period_end")),
        "cancel_at": _ts(sub.get("cancel_at")),
        "trial_end": _ts(sub.get("trial_end")),
        "amount_minor": price.get("unit_amount"),
        "currency": (price.get("currency") or "").upper() or None,
        "interval": recurring.get("interval"),
        "interval_count": recurring.get("interval_count") or 1,
    }


def _invoice_out(inv: dict) -> dict:
    return {
        "id": inv.get("id"),
        "number": inv.get("number"),
        "created": _ts(inv.get("created")),
        "amount_minor": inv.get("amount_paid") if inv.get("status") == "paid" else inv.get("amount_due"),
        "currency": (inv.get("currency") or "").upper(),
        "status": inv.get("status"),
        "url": inv.get("hosted_invoice_url"),
        "pdf": inv.get("invoice_pdf"),
    }


@router.get("/subscription")
def subscription(ws: WS):
    """The live Stripe subscription (renewal date, price, cancellation) and its payment history."""
    if not get_settings().billing_configured or not ws.stripe_subscription_id:
        return {"subscription": None, "invoices": []}
    sub = _stripe("GET", f"/subscriptions/{ws.stripe_subscription_id}")
    invoices: list[dict] = []
    if ws.stripe_customer_id:
        body = _stripe("GET", f"/invoices?customer={ws.stripe_customer_id}&limit=24")
        invoices = [_invoice_out(i) for i in body.get("data") or [] if i.get("status") != "draft"]
    return {"subscription": _subscription_out(sub), "invoices": invoices}


def _set_cancel(db, owner, cancel: bool) -> dict:
    ws = owner.workspace
    if not get_settings().billing_configured or not ws.stripe_subscription_id:
        raise HTTPException(409, "There is no subscription to manage.")
    sub = _stripe(
        "POST",
        f"/subscriptions/{ws.stripe_subscription_id}",
        {"cancel_at_period_end": "true" if cancel else "false"},
    )
    _apply_subscription(db, sub)
    db.commit()
    return {"subscription": _subscription_out(sub)}


@router.post("/cancel")
def cancel(db: DB, owner: OwnerMembership):
    """Cancel at the end of the paid period: Pro stays until then."""
    return _set_cancel(db, owner, True)


@router.post("/resume")
def resume(db: DB, owner: OwnerMembership):
    """Undo a cancellation that has not taken effect yet."""
    return _set_cancel(db, owner, False)


def verify_signature(payload: bytes, header: str, secret: str, now: float | None = None) -> bool:
    parts: dict[str, list[str]] = {}
    for item in header.split(","):
        k, _, v = item.partition("=")
        parts.setdefault(k.strip(), []).append(v.strip())
    try:
        ts = int(parts["t"][0])
    except (KeyError, ValueError):
        return False
    if abs((now or time.time()) - ts) > TOLERANCE:
        return False
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, sig) for sig in parts.get("v1", []))


def _period_end(sub: dict) -> datetime | None:
    end = sub.get("current_period_end")
    if end is None:  # newer API versions keep it on the subscription items
        items = (sub.get("items") or {}).get("data") or []
        end = max((i.get("current_period_end") or 0 for i in items), default=None) or None
    # A day of grace so access does not lapse between the renewal and its webhook.
    return datetime.fromtimestamp(end) + timedelta(days=1) if end else None


def _apply_subscription(db, sub: dict) -> None:
    ws_id = (sub.get("metadata") or {}).get("workspace_id")
    ws = db.scalar(
        select(Workspace).where(
            or_(
                Workspace.stripe_subscription_id == sub["id"],
                Workspace.stripe_customer_id == sub.get("customer"),
                Workspace.id == (int(ws_id) if ws_id and ws_id.isdigit() else -1),
            )
        )
    )
    if ws is None:
        return
    ws.stripe_subscription_id = sub["id"]
    ws.stripe_customer_id = sub.get("customer") or ws.stripe_customer_id
    if sub.get("status") in PRO_STATUSES:
        ws.plan = "pro"
        ws.plan_until = _period_end(sub)
    else:
        ws.plan = "free"
        ws.plan_until = None


@router.post("/webhook", include_in_schema=False)
async def webhook(request: Request, db: DB):
    secret = get_settings().billing_stripe_webhook_secret
    payload = await request.body()
    if not secret or not verify_signature(payload, request.headers.get("stripe-signature", ""), secret):
        raise HTTPException(400, "Invalid signature")
    event = json.loads(payload)
    obj = event.get("data", {}).get("object", {})
    kind = event.get("type", "")
    if kind == "checkout.session.completed" and obj.get("subscription"):
        ref = obj.get("client_reference_id")
        ws = db.get(Workspace, int(ref)) if ref and str(ref).isdigit() else None
        if ws is not None:
            ws.stripe_customer_id = obj.get("customer") or ws.stripe_customer_id
            ws.stripe_subscription_id = obj["subscription"]
            ws.plan = "pro"
            ws.plan_until = None  # the subscription events set the period end
    elif kind.startswith("customer.subscription."):
        _apply_subscription(db, obj)
    db.commit()
    return {"received": True}
