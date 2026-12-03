"""AC1: two renewal paths (published extends, expired re-enters review)."""

from tests.conftest import MEMBER_ID, auth_headers, make_resource


def test_renew_published_extends_expiry(client, db_session):
    res = make_resource(db_session, title="pub", status="published", expire_delta_days=10)
    before = res.expire_at
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/renew",
        json={"days": 30},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "published"
    db_session.refresh(res)
    assert (res.expire_at - before).days == 30


def test_renew_expired_returns_to_pending_review(client, db_session):
    res = make_resource(db_session, title="exp", status="published", expire_delta_days=-2)
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/renew",
        json={"days": 60},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "pending_review"
    db_session.refresh(res)
    assert res.status == "pending_review"


def test_renew_invalid_days_rejected(client, db_session):
    res = make_resource(db_session, title="pub", status="published", expire_delta_days=10)
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/renew",
        json={"days": 45},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 422


def test_renew_draft_conflict(client, db_session):
    res = make_resource(db_session, title="d", status="draft")
    resp = client.post(
        f"/api/mini/me/resources/{res.id}/renew",
        json={"days": 30},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 409