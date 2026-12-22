"""Sign in with Google and Apple (OpenID Connect, authorization code flow).

The ID token is read from the provider's token endpoint over TLS, never from the browser, so its issuer,
audience, expiry and nonce are checked but not its signature (OpenID Connect Core, 3.1.3.7).
"""

import base64
import hashlib
import json
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
import jwt

from app.config import get_settings
from app.integrations import make_http_client

CALLBACK = "/api/auth/oauth/{provider}/callback"
GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
APPLE = "https://appleid.apple.com"
ISSUERS = {"google": {"https://accounts.google.com", "accounts.google.com"}, "apple": {APPLE}}


class OAuthError(RuntimeError):
    """The provider's answer cannot be used. The message is for the log and holds no secrets."""


@dataclass(frozen=True)
class Identity:
    provider: str
    subject: str
    email: str  # lower case; empty when the provider did not share one
    email_verified: bool
    name: str


def enabled(provider: str) -> bool:
    cfg = get_settings()
    return {"google": cfg.google_login_configured, "apple": cfg.apple_login_configured}.get(provider, False)


def redirect_uri(provider: str) -> str:
    # Only ever PUBLIC_URL: the request's Host header can be forged.
    return get_settings().public_url.rstrip("/") + CALLBACK.format(provider=provider)


def authorize_url(provider: str, state: str, nonce: str, verifier: str) -> str:
    cfg = get_settings()
    params = {
        "redirect_uri": redirect_uri(provider),
        "response_type": "code",
        "state": state,
        "nonce": nonce,
    }
    if provider == "google":
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        params |= {
            "client_id": cfg.google_oauth_client_id,
            "scope": "openid email profile",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
        return f"{GOOGLE_AUTH}?{urlencode(params)}"
    # Apple only shares the name and e-mail address when it posts the answer.
    params |= {"client_id": cfg.apple_client_id, "scope": "name email", "response_mode": "form_post"}
    return f"{APPLE}/auth/authorize?{urlencode(params)}"


def _apple_client_secret() -> str:
    cfg = get_settings()
    now = int(time.time())
    claims = {
        "iss": cfg.apple_team_id,
        "sub": cfg.apple_client_id,
        "aud": APPLE,
        "iat": now,
        "exp": now + 300,
    }
    key = cfg.apple_private_key.replace("\\n", "\n")  # one line in a .env file
    try:
        return jwt.encode(claims, key, algorithm="ES256", headers={"kid": cfg.apple_key_id})
    except (ValueError, TypeError, jwt.PyJWTError) as e:
        raise OAuthError(f"APPLE_PRIVATE_KEY cannot be used ({type(e).__name__})") from None


def fetch_identity(provider: str, code: str, nonce: str, verifier: str, apple_user: str = "") -> Identity:
    """Exchange the code for an ID token and read who signed in."""
    cfg = get_settings()
    body = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri(provider)}
    if provider == "google":
        url, client_id = GOOGLE_TOKEN, cfg.google_oauth_client_id
        body |= {"client_secret": cfg.google_oauth_client_secret, "code_verifier": verifier}
    else:
        url, client_id = f"{APPLE}/auth/token", cfg.apple_client_id
        body |= {"client_secret": _apple_client_secret()}
    try:
        with make_http_client() as http:
            resp = http.post(url, data={**body, "client_id": client_id})
        data = resp.json()
    except httpx.HTTPError as e:
        raise OAuthError(f"token endpoint: {type(e).__name__}") from None
    except ValueError:
        raise OAuthError(f"token endpoint: HTTP {resp.status_code}") from None
    if resp.status_code >= 400 or not isinstance(data, dict) or not data.get("id_token"):
        error = data.get("error") if isinstance(data, dict) else None
        raise OAuthError(f"token endpoint: HTTP {resp.status_code} {str(error or '')[:60]}")
    return _read_id_token(provider, data["id_token"], client_id, nonce, apple_user)


def _read_id_token(provider: str, token: str, client_id: str, nonce: str, apple_user: str) -> Identity:
    try:
        claims = jwt.decode(
            token,
            audience=client_id,
            leeway=60,
            options={
                "verify_signature": False,
                "verify_exp": True,
                "verify_aud": True,
                "require": ["iss", "aud", "exp", "sub"],
            },
        )
    except jwt.PyJWTError as e:
        raise OAuthError(f"ID token: {type(e).__name__}") from None
    if claims["iss"] not in ISSUERS[provider]:
        raise OAuthError("ID token: wrong issuer")
    if claims.get("nonce") != nonce:
        raise OAuthError("ID token: wrong nonce")
    name = str(claims.get("name") or "")
    if provider == "apple":
        name = _apple_name(apple_user)
    return Identity(
        provider=provider,
        subject=str(claims["sub"]),
        email=str(claims.get("email") or "").strip().lower(),
        email_verified=claims.get("email_verified") in (True, "true"),  # Apple may send a string
        name=" ".join(name.split())[:120],
    )


def _apple_name(raw: str) -> str:
    """Apple sends the name once, on the first sign-in, as JSON beside the code. Only used for display."""
    try:
        name = json.loads(raw)["name"]
        return f"{name.get('firstName') or ''} {name.get('lastName') or ''}"
    except (ValueError, KeyError, TypeError, AttributeError):
        return ""
