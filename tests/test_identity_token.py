"""Signed caller identity: acceptance and every rejection path.

The gateway mints X-User-Token as base64url(uid|org_id|role|exp) + "." +
base64url(HMAC-SHA256(APP_AUTH_TOKEN-derived key)). These tests prove that
only a token passing signature and expiry checks is honoured, that plain-text
identity headers are ignored, and that a rejected request has no side effect.
"""

from __future__ import annotations

import time
from datetime import timedelta

import pytest

from app.identity import decode_identity, encode_identity
from app.timeutils import utcnow
from tests.conftest import (
    ADMIN_ID,
    COLLEAGUE_ID,
    MEMBER_ID,
    ORG,
    TOKEN,
    auth_headers,
    make_resource,
    user_token,
)


def _b64(raw: bytes) -> str:
    import base64

    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    import base64

    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _tamper(token: str, index: int, value: str) -> str:
    """Rewrite one claim while keeping the original signature."""
    payload_b64, signature_b64 = token.split(".")
    claims = _b64d(payload_b64).decode("utf-8").split("|")
    claims[index] = value
    return _b64("|".join(claims).encode("utf-8")) + "." + signature_b64


def test_valid_signed_identity_is_accepted(client):
    resp = client.get("/api/mini/me/resources/summary", headers=auth_headers(MEMBER_ID))
    assert resp.status_code == 200


def test_admin_identity_from_signed_token_can_operate(client, db_session):
    res = make_resource(db_session, title="colleague", owner=COLLEAGUE_ID, status="published")
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/offline",
        json={"reason": "其他"},
        headers=auth_headers(ADMIN_ID, role="admin"),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "offline"


def test_tampered_user_id_is_rejected(client):
    forged = _tamper(user_token(MEMBER_ID), 0, COLLEAGUE_ID)
    resp = client.get(
        "/api/mini/me/resources",
        headers={"X-Auth-Token": TOKEN, "X-User-Token": forged},
    )
    assert resp.status_code == 401


def test_tampered_role_is_rejected(client, db_session):
    colleague = make_resource(db_session, title="colleague", owner=COLLEAGUE_ID, status="draft")
    forged = _tamper(user_token(MEMBER_ID), 2, "admin")
    resp = client.delete(
        f"/api/mini/me/resources/{colleague.id}",
        headers={"X-Auth-Token": TOKEN, "X-User-Token": forged},
    )
    assert resp.status_code == 401
    db_session.refresh(colleague)
    assert colleague.deleted_at is None


def test_expired_token_is_rejected(client):
    token = user_token(MEMBER_ID, ttl_seconds=-60)
    resp = client.get(
        "/api/mini/me/resources/summary",
        headers={"X-Auth-Token": TOKEN, "X-User-Token": token},
    )
    assert resp.status_code == 401


def test_missing_identity_token_is_rejected(client):
    resp = client.get("/api/mini/me/resources/summary", headers={"X-Auth-Token": TOKEN})
    assert resp.status_code == 401


def test_plaintext_identity_headers_are_ignored(client):
    resp = client.get(
        "/api/mini/me/resources/summary",
        headers={
            "X-Auth-Token": TOKEN,
            "X-User-Id": ADMIN_ID,
            "X-Org-Id": ORG,
            "X-User-Role": "admin",
        },
    )
    assert resp.status_code == 401


def test_token_from_another_key_is_rejected(client):
    token = encode_identity(MEMBER_ID, ORG, "admin", auth_token="another-secret")
    resp = client.get(
        "/api/mini/me/resources/summary",
        headers={"X-Auth-Token": TOKEN, "X-User-Token": token},
    )
    assert resp.status_code == 401


def test_rejected_identity_has_no_side_effect(client, db_session):
    res = make_resource(db_session, title="published", owner=COLLEAGUE_ID, status="published")
    forged = _tamper(user_token(MEMBER_ID), 0, COLLEAGUE_ID)
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/offline",
        json={"reason": "其他"},
        headers={"X-Auth-Token": TOKEN, "X-User-Token": forged},
    )
    assert resp.status_code == 401
    db_session.refresh(res)
    assert res.status == "published"


def test_expiry_boundary_is_exact():
    token = encode_identity(MEMBER_ID, ORG, "member", now=1_000, ttl_seconds=100, auth_token=TOKEN)
    assert decode_identity(token, now=1_099, auth_token=TOKEN).user_id == MEMBER_ID
    with pytest.raises(Exception) as excinfo:
        decode_identity(token, now=1_100, auth_token=TOKEN)
    assert "expired" in str(excinfo.value)


def test_gateway_issued_token_matches_documented_format():
    token = user_token(MEMBER_ID, now=int(time.time()))
    claims = _b64d(token.split(".")[0]).decode("utf-8").split("|")
    assert claims[0] == MEMBER_ID and claims[1] == ORG and claims[2] == "member"
    assert int(claims[3]) > int(time.time())