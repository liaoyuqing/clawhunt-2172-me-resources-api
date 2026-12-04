"""Signed caller-identity credential.

The gateway authenticates the caller and mints a short-lived X-User-Token:

    base64url("uid|org_id|role|exp") + "." + base64url(HMAC-SHA256(key, payload))

key = HMAC-SHA256(APP_AUTH_TOKEN, b"me-resources/identity/v1"), so the same
secret that guards this service also signs the identity it forwards. The
service derives the key and verifies every request before any business side
effect. A token that is missing, malformed, signed with a different key,
modified in transit or expired is rejected with 401.

This is a deliberate stand-in for the platform identity service: replacing
decode_identity() with that service's JWT verifier keeps the same
CurrentUser contract. Until then no plain-text identity header is trusted,
so a caller cannot mint an admin role or another user's id.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
from dataclasses import dataclass

from .config import get_settings

_KEY_LABEL = b"me-resources/identity/v1"
_ALLOWED_ROLES = ("admin", "member")
_MAX_TOKEN_LENGTH = 4096
_MAX_FIELD_LENGTH = 128


class IdentityError(Exception):
    """Verification failed; the message never echoes token material."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class DecodedIdentity:
    user_id: str
    org_id: str
    role: str
    exp: int


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def signing_key(auth_token: str) -> bytes:
    """Derive the identity key from the service secret."""
    return hmac.new(auth_token.encode("utf-8"), _KEY_LABEL, hashlib.sha256).digest()


def _signature(payload: bytes, auth_token: str) -> bytes:
    return hmac.new(signing_key(auth_token), payload, hashlib.sha256).digest()


def encode_identity(
    user_id: str,
    org_id: str,
    role: str,
    *,
    ttl_seconds: int = 3600,
    now: int | None = None,
    auth_token: str | None = None,
) -> str:
    """Mint a token the way the gateway would (tests and local tooling)."""
    if role not in _ALLOWED_ROLES:
        raise ValueError("role must be one of: " + ", ".join(_ALLOWED_ROLES))
    if not user_id or not org_id:
        raise ValueError("user_id and org_id are required")
    issued_at = int(time.time()) if now is None else int(now)
    payload = f"{user_id}|{org_id}|{role}|{issued_at + int(ttl_seconds)}".encode("utf-8")
    secret = auth_token if auth_token is not None else get_settings().auth_token
    return f"{_b64encode(payload)}.{_b64encode(_signature(payload, secret))}"


def decode_identity(
    token: str,
    *,
    now: int | None = None,
    auth_token: str | None = None,
) -> DecodedIdentity:
    """Verify signature and expiry, then return the identity."""
    if not token or len(token) > _MAX_TOKEN_LENGTH:
        raise IdentityError("missing or oversized token")
    parts = token.split(".")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise IdentityError("malformed token")
    try:
        payload = _b64decode(parts[0])
        signature = _b64decode(parts[1])
    except (ValueError, TypeError) as exc:  # binascii.Error is a ValueError
        raise IdentityError("malformed token") from exc
    secret = auth_token if auth_token is not None else get_settings().auth_token
    expected = _signature(payload, secret)
    if not hmac.compare_digest(signature, expected):
        raise IdentityError("bad signature")
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise IdentityError("malformed payload") from exc
    fields = text.split("|")
    if len(fields) != 4:
        raise IdentityError("malformed payload")
    user_id, org_id, role, exp_text = fields
    if not user_id or not org_id or role not in _ALLOWED_ROLES:
        raise IdentityError("invalid claims")
    if len(user_id) > _MAX_FIELD_LENGTH or len(org_id) > _MAX_FIELD_LENGTH:
        raise IdentityError("invalid claims")
    try:
        exp = int(exp_text)
    except ValueError as exc:
        raise IdentityError("invalid expiry") from exc
    current = int(time.time()) if now is None else int(now)
    if exp <= current:
        raise IdentityError("expired")
    return DecodedIdentity(user_id=user_id, org_id=org_id, role=role, exp=exp)
