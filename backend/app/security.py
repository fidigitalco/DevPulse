"""Encryption for integration credentials.

Credentials are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) before they are written to
the database and are only decrypted inside the sync service. The API never returns them.

The key comes from ``DEVPULSE_SECRET_KEY`` (recommended in production). If it is not set, a key
is generated on first use and written to ``SECRET_KEY_FILE`` with 0600 permissions. Losing the key
means stored credentials can no longer be decrypted; integrations then have to be reconnected.
"""

import json
import os
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


class CredentialDecryptError(RuntimeError):
    pass


@lru_cache
def _fernet() -> Fernet:
    key = _secret_key()
    try:
        return Fernet(key.encode())
    except ValueError as e:
        raise RuntimeError(
            "DEVPULSE_SECRET_KEY must be a Fernet key (32 url-safe base64-encoded bytes). "
            "Generate one with: python -c "
            '"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
        ) from e


@lru_cache
def _secret_key() -> str:
    cfg = get_settings()
    key = cfg.devpulse_secret_key.strip()
    if not key:
        path = Path(cfg.secret_key_file)
        if path.is_file():
            key = path.read_text().strip()
        else:
            key = Fernet.generate_key().decode()
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(key)
    return key


def encrypt_credentials(values: dict[str, str]) -> str:
    return _fernet().encrypt(json.dumps(values).encode()).decode()


def decrypt_credentials(token: str) -> dict[str, str]:
    try:
        return json.loads(_fernet().decrypt(token.encode()))
    except InvalidToken as e:
        raise CredentialDecryptError(
            "Stored credentials cannot be decrypted (the encryption key changed). Reconnect the integration."
        ) from e


def keyed_hash(value: str) -> str:
    """A stable, non-reversible fingerprint of ``value`` (an IP address), keyed with the secret key
    so it cannot be looked up in a table of hashed addresses."""
    import hashlib
    import hmac

    key = hashlib.sha256(b"devpulse-keyed-hash:" + _secret_key().encode()).digest()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()
