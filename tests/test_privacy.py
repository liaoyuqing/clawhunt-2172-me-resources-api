"""AC3: list items expose only connect_count, never initiator identity."""

from tests.conftest import (
    MEMBER_ID,
    auth_headers,
    make_resource,
)
from app.models import ResourceIntent

FORBIDDEN_KEYS = {
    "initiator",
    "initiator_name",
    "initiator_phone",
    "initiator_company",
    "contact",
    "contact_name",
    "contact_phone",
    "intents",
    "interested_parties",
}

ALLOWED_KEYS = {
    "id",
    "title",
    "type",
    "category",
    "status",
    "reject_reason",
    "view_count",
    "connect_count",
    "published_at",
    "expire_at",
    "updated_at",
    "created_by_me",
}


def test_list_item_has_only_connect_count(client, db_session):
    res = make_resource(
        db_session,
        title="pub",
        status="published",
        expire_delta_days=10,
        connect_count=3,
    )
    # Deliberately seed only TWO intent rows while the stored aggregate is 3,
    # so `connect_count` cannot be a length derived from the detail rows.
    db_session.add_all(
        [
            ResourceIntent(resource_id=res.id, initiator_name="张三", initiator_phone="13800000001", initiator_company="甲公司"),
            ResourceIntent(resource_id=res.id, initiator_name="SENTINEL_NAME_XQZ", initiator_phone="SENTINEL_PHONE_XQZ", initiator_company="乙公司"),
        ]
    )
    db_session.commit()

    # Detail rows = 2, aggregate column = 3: unequal by construction.
    assert db_session.query(ResourceIntent).filter_by(resource_id=res.id).count() == 2

    resp = client.get("/api/mini/me/resources", headers=auth_headers(MEMBER_ID))
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 1
    item = items[0]
    # connect_count reflects the aggregate column (3), NOT the detail-row count (2).
    assert item["connect_count"] == 3
    # No initiator identity fields of any spelling are exposed.
    assert not (FORBIDDEN_KEYS & set(item.keys()))
    # The projection is exactly the documented set of keys.
    assert set(item.keys()) == ALLOWED_KEYS
    # No initiator data leaks into serialised values either.
    serialised = resp.text
    for secret in (
        "张三",
        "SENTINEL_NAME_XQZ",
        "SENTINEL_PHONE_XQZ",
        "13800000001",
        "甲公司",
        "乙公司",
    ):
        assert secret not in serialised


def test_privacy_holds_across_status_filter(client, db_session):
    res = make_resource(db_session, title="pub", status="published", expire_delta_days=10)
    db_session.add(ResourceIntent(resource_id=res.id, initiator_name="王五", initiator_phone="13900000003"))
    db_session.commit()
    resp = client.get(
        "/api/mini/me/resources",
        params={"status": "published"},
        headers=auth_headers(MEMBER_ID),
    )
    assert resp.status_code == 200
    assert "13900000003" not in resp.text
    assert "王五" not in resp.text