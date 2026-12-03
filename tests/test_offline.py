"""AC1: take a published resource offline."""

from tests.conftest import MEMBER_ID, auth_headers, make_resource


def test_offline_published_succeeds(client, db_session):
    res = make_resource(db_session, title="pub", status="published", expire_delta_days=10)
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/offline",
        json={"reason": "信息过期"},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "offline"
    db_session.refresh(res)
    assert res.status == "offline"


def test_offline_rejects_invalid_reason(client, db_session):
    res = make_resource(db_session, title="pub", status="published", expire_delta_days=10)
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/offline",
        json={"reason": "不存在的理由"},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 422


def test_offline_non_published_conflict(client, db_session):
    res = make_resource(db_session, title="draft", status="draft")
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/offline",
        json={"reason": "其他"},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 409