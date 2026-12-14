"""Password hashing and signed bearer tokens (stdlib only)."""

import base64
import hashlib
import hmac
import json
import secrets
import time

from app.core.config import settings

_SECRET_FILE = settings.data_dir / ".secret"


def _load_secret() -> bytes:
    """LA_SECRET_KEY when set (required on Vercel: every instance must sign with the same key).
    Locally, a random key is generated once and kept in data/.secret."""
    if settings.secret_key:
        return settings.secret_key.encode()
    if not _SECRET_FILE.exists():
        _SECRET_FILE.touch(mode=0o600)  # owner-only before the key is written
        _SECRET_FILE.write_text(secrets.token_hex(32))
    _SECRET_FILE.chmod(0o600)  # also tighten files created by earlier versions
    return _SECRET_FILE.read_text().strip().encode()


SECRET = _load_secret()


# ---------- passwords ----------
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$", 1)
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return hmac.compare_digest(candidate, digest)


# ---------- signing ----------
def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def sign(value: str) -> str:
    return _b64(hmac.new(SECRET, value.encode(), hashlib.sha256).digest())


def create_access_token(email: str) -> str:
    payload = _b64(json.dumps({"sub": email, "exp": int(time.time()) + settings.token_ttl_hours * 3600}).encode())
    return f"{payload}.{sign(payload)}"


def read_access_token(token: str) -> str | None:
    try:
        payload, signature = token.split(".", 1)
    except ValueError:
        return None
    if not hmac.compare_digest(sign(payload).encode(), signature.encode()):  # bytes: any header text is comparable
        return None
    data = json.loads(_unb64(payload))
    if data.get("exp", 0) < time.time():
        return None
    return data.get("sub")


def new_public_token() -> str:
    """Unguessable token used in anonymous survey links."""
    return secrets.token_urlsafe(16)
