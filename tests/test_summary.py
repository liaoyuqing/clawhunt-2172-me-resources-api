"""AC1: summary counts per status (expired derived from expire_at)."""

from tests.conftest import ADMIN_ID, MEMBER_ID, ORG, auth_headers, make_resource


def test_summary_counts_every_status(client, db_session):
    make_resource(db_session, title="d1", status="draft")
    make_resource(db_session, title="p1", status="pending_review")
    make_resource(db_session, title="pub1", status="published", expire_delta_days=10)
    make_resource(db_session, title="rej1", status="rejected")
    make_resource(db_session, title="off1", status="offline")
    # published but expire_at in the past -> derived expired
    make_resource(db_session, title="exp1", status="published", expire_delta_days=-1)

    resp = client.get("/api/mini/me/resources/summary", headers=auth_headers(MEMBER_ID))
    assert resp.status_code == 200
    body = resp.json()
    assert body == {
        "draft": 1,
        "pending_review": 1,
        "published": 1,
        "rejected": 1,
        "offline": 1,
        "expired": 1,
    }


def test_summary_deleted_resources_excluded(client, db_session):
    make_resource(db_session, title="kept", status="draft")
    make_resource(db_session, title="gone", status="draft", deleted=True)
    resp = client.get("/api/mini/me/resources/summary", headers=auth_headers(MEMBER_ID))
    assert resp.status_code == 200
    assert resp.json()["draft"] == 1


def test_summary_scoped_to_org(client, db_session):
    make_resource(db_session, title="mine", status="published", expire_delta_days=5)
    make_resource(db_session, title="foreign", status="published", org="org-zeta", expire_delta_days=5)
    resp = client.get("/api/mini/me/resources/summary", headers=auth_headers(ADMIN_ID, role="admin"))
    assert resp.status_code == 200
    assert resp.json()["published"] == 1