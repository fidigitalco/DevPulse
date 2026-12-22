"""Mask store and push secrets in log lines before they are stored or shown.

Apps log what their purchase and push code does, and that easily includes a Google Play purchase
token, an App Store receipt or signed transaction, or a device push token. Those are credentials
(a purchase token can be used to query, acknowledge or refund the purchase), so a log keeps only
enough of them to tell two apart: the first and last few characters.

``mask_text`` handles free text (messages, contexts), ``mask_data`` the structured ``data`` of a
log entry. Both are idempotent, so already-masked entries pass through unchanged.
"""

from __future__ import annotations

import re
from typing import Any

MASK = "…"
KEEP_START, KEEP_END = 6, 4

# Field names (compared lower-case without "_", "-" and spaces) whose value is a secret.
SECRET_KEYS = frozenset(
    {
        "purchasetoken",
        "token",
        "linkedpurchasetoken",
        "receipt",
        "receiptdata",
        "transactionreceipt",
        "latestreceipt",
        "appstorereceipt",
        "signedtransaction",
        "signedtransactioninfo",
        "signedrenewalinfo",
        "signedpayload",
        "jwsrepresentation",
        "transactionid",
        "originaltransactionid",
        "webordelineitemid",
        "pushtoken",
        "devicetoken",
        "fcmtoken",
        "apnstoken",
        "apnsdevicetoken",
        "expopushtoken",
        "registrationtoken",
        "registrationid",
    }
)

_KEY_ALT = "|".join(
    [
        r"purchase[_\-\s]?token",
        r"linked[_\-\s]?purchase[_\-\s]?token",
        r"receipt[_\-\s]?data",
        r"(?:transaction|latest|app[_\-\s]?store)[_\-\s]?receipt",
        r"signed[_\-\s]?(?:transaction(?:[_\-\s]?info)?|renewal[_\-\s]?info|payload)",
        r"jws[_\-\s]?representation",
        r"(?:original[_\-\s]?)?transaction[_\-\s]?id",
        r"(?:push|device|fcm|apns|expo[_\-\s]?push|registration)[_\-\s]?token",
    ]
)
# `purchaseToken=abc`, `"purchase_token": "abc"`, `receipt-data: abc`, `fcm token abc` ...
_KEYED = re.compile(
    rf"""(?P<key>\b(?:{_KEY_ALT})\b["']?\s*(?:[:=]\s*|\s)["']?)(?P<val>[A-Za-z0-9+/=._:\-\[\]]{{8,}})""",
    re.IGNORECASE,
)
_PATTERNS = [
    # Google Play purchase token: 24 lower-case letters, a dot, then "AO-J1O…" (base64url).
    re.compile(r"\b[a-z]{24}\.AO-J1O[A-Za-z0-9_\-]{20,}"),
    # Any other long "AO-J1O…" Play token without the prefix.
    re.compile(r"\bAO-J1O[A-Za-z0-9_\-]{40,}"),
    # App Store signed transaction / renewal info / notification payload (JWS).
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
    # Base64 App Store receipt (PKCS#7, always starts with "MII").
    re.compile(r"\bMII[A-Za-z0-9+/]{60,}={0,2}"),
    # Firebase Cloud Messaging registration token.
    re.compile(r"\b[A-Za-z0-9_\-]{11,}:APA91b[A-Za-z0-9_\-]{40,}"),
    # Expo push token.
    re.compile(r"\bExpo(?:nent)?PushToken\[[^\]\s]{6,}\]"),
]


def mask_value(value: str) -> str:
    """``abcdef…wxyz`` — the first and last few characters of a secret."""
    if MASK in value:
        return value
    if len(value) <= KEEP_START + KEEP_END + 2:
        return MASK
    return f"{value[:KEEP_START]}{MASK}{value[-KEEP_END:]}"


def _keyed(m: re.Match) -> str:
    val = m.group("val")
    # Tokens and ids contain digits; "push token registered" is prose, not a secret.
    if not re.search(r"\d", val):
        return m.group(0)
    return m.group("key") + mask_value(val)


def mask_text(text: str) -> str:
    if not text:
        return text
    out = _KEYED.sub(_keyed, text)
    for pattern in _PATTERNS:
        out = pattern.sub(lambda m: mask_value(m.group(0)), out)
    return out


def _secret_key(key: Any) -> bool:
    return isinstance(key, str) and re.sub(r"[\s_\-]", "", key).lower() in SECRET_KEYS


def mask_data(value: Any) -> Any:
    """A copy of JSON-like data with secret fields and secret-looking strings masked."""
    if isinstance(value, dict):
        return {
            k: (
                mask_value(str(v))
                if _secret_key(k) and isinstance(v, str | int) and not isinstance(v, bool)
                else mask_data(v)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [mask_data(v) for v in value]
    if isinstance(value, str):
        return mask_text(value)
    return value
