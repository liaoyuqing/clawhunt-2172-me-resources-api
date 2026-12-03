"""AC2: member vs admin permission differences; out-of-scope returns 404."""

from tests.conftest import (
    ADMIN_ID,
    COLLEAGUE_ID,
    MEMBER_ID,
    auth_headers,
    make_resource,
)


def test_member_cannot_offline_colleague_resource_404(client, db_session):
    res = make_resource(db_session, title="colleague", status="published", owner=COLLEAGUE_ID, expire_delta_days=10)
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/offline",
        json={"reason": "其他"},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 404


def test_member_cannot_renew_colleague_resource_404(client, db_session):
    res = make_resource(db_session, title="colleague", status="published", owner=COLLEAGUE_ID, expire_delta_days=10)
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/renew",
        json={"days": 30},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 404


def test_member_cannot_delete_colleague_draft_404(client, db_session):
    res = make_resource(db_session, title="colleague-draft", status="draft", owner=COLLEAGUE_ID)
    resp = client.delete(f"/api/mini/me/resources/{res.id}", headers=auth_headers(MEMBER_ID))
    assert resp.status_code == 404


def test_admin_can_operate_colleague_resource(client, db_session):
    res = make_resource(db_session, title="colleague", status="published", owner=COLLEAGUE_ID, expire_delta_days=10)
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/offline",
        json={"reason": "已完成对接"},
        headers=auth_headers(ADMIN_ID, role="admin"),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "offline"


def test_member_own_resource_allowed(client, db_session):
    res = make_resource(db_session, title="own", status="published", owner=MEMBER_ID, expire_delta_days=10)
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/renew",
        json={"days": 90},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 200


def test_unauthenticated_rejected(client, db_session):
    res = make_resource(db_session, title="own", status="draft")
    resp = client.delete(f"/api/mini/me/resources/{res.id}")
    assert resp.status_code == 401