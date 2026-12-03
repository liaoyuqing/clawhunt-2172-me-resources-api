"""AC1: list filtering by status and cursor pagination."""

from tests.conftest import MEMBER_ID, auth_headers, make_resource


def test_list_filters_by_status(client, db_session):
    make_resource(db_session, title="draft-a", status="draft")
    make_resource(db_session, title="pub-a", status="published", expire_delta_days=10)
    make_resource(db_session, title="exp-a", status="published", expire_delta_days=-1)

    resp = client.get(
        "/api/mini/me/resources",
        params={"status": "expired"},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["title"] == "exp-a"
    assert body["items"][0]["status"] == "expired"


def test_list_cursor_pagination_walks_all(client, db_session):
    for i in range(5):
        make_resource(db_session, title=f"r{i}", status="draft")
    seen = []
    cursor = None
    pages = 0
    while True:
        params = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        resp = client.get("/api/mini/me/resources", params=params, headers=auth_headers(MEMBER_ID))
        assert resp.status_code == 200
        body = resp.json()
        seen.extend(item["id"] for item in body["items"])
        pages += 1
        if not body["has_more"]:
            break
        cursor = body["next_cursor"]
    assert len(seen) == 5
    assert len(set(seen)) == 5  # no duplicates across pages
    assert pages == 3


def test_list_invalid_cursor_returns_400(client):
    resp = client.get(
        "/api/mini/me/resources",
        params={"cursor": "not-a-cursor"},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 400