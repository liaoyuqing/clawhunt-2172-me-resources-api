"""AC1: delete only drafts (soft delete); other states return 409."""

from tests.conftest import MEMBER_ID, auth_headers, make_resource


def test_delete_draft_soft_deletes(client, db_session):
    res = make_resource(db_session, title="d", status="draft")
    resp = client.delete(f"/api/mini/me/resources/{res.id}", headers=auth_headers(MEMBER_ID))
    assert resp.status_code == 204
    db_session.refresh(res)
    assert res.deleted_at is not None
    # Soft-deleted rows disappear from the list.
    list_resp = client.get("/api/mini/me/resources", headers=auth_headers(MEMBER_ID))
    assert all(item["id"] != res.id for item in list_resp.json()["items"])


def test_delete_non_draft_conflict(client, db_session):
    res = make_resource(db_session, title="pub", status="published", expire_delta_days=10)
    resp = client.delete(f"/api/mini/me/resources/{res.id}", headers=auth_headers(MEMBER_ID))
    assert resp.status_code == 409