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

def test_created_by_me_semantics(client, db_session):
    # created_by_me marks whether the resource was created by the CURRENT caller.
    res = make_resource(db_session, title="colleague", status="draft", owner=COLLEAGUE_ID)

    # An admin viewing a colleague-created resource sees created_by_me = False.
    admin_resp = client.get("/api/mini/me/resources", headers=auth_headers(ADMIN_ID, role="admin"))
    assert admin_resp.status_code == 200
    admin_item = next(i for i in admin_resp.json()["items"] if i["id"] == res.id)
    assert admin_item["created_by_me"] is False

    # The colleague who created it sees created_by_me = True.
    owner_resp = client.get("/api/mini/me/resources", headers=auth_headers(COLLEAGUE_ID))
    assert owner_resp.status_code == 200
    owner_item = next(i for i in owner_resp.json()["items"] if i["id"] == res.id)
    assert owner_item["created_by_me"] is True


def test_wrong_token_401(client, db_session):
    res = make_resource(db_session, title="own", status="draft")
    # A wrong X-Auth-Token must not be accepted even with valid identity headers.
    resp = client.get(
        "/api/mini/me/resources",
        headers={
            "X-Auth-Token": "definitely-wrong-token",
            "X-User-Id": MEMBER_ID,
            "X-Org-Id": "org-alpha",
        },
    )
    assert resp.status_code == 401
