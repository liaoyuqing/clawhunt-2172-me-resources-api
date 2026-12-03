"""Business logic for the member \"my resources\" endpoints."""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import CurrentUser
from .models import Resource, ResourceIntent, utcnow
from .schemas import ResourceListItem
from .timeutils import effective_status, is_effectively_expired

ALL_STATUSES = ("draft", "pending_review", "published", "rejected", "offline", "expired")


class NotFound(Exception):
    """Raised when a resource does not exist, is deleted, or is out of scope.

    Out-of-scope access and missing resources share this exception on purpose
    so an unauthorised caller cannot tell the two cases apart (both return 404)."""


class InvalidTransition(Exception):
    """Raised when the current state does not allow the requested operation."""


def _encode_cursor(resource: Resource) -> str:
    raw = f"{resource.updated_at.isoformat()}|{resource.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        ts, rid = raw.split("|", 1)
        return datetime.fromisoformat(ts), rid
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise ValueError("invalid cursor") from exc


def _load_owned(db: Session, user: CurrentUser, resource_id: str) -> Resource:
    """Load a resource visible to the caller and enforce operation rights.

    Admins may operate every resource in their organisation. Members may only
    operate resources they created. Any mismatch is reported as NotFound so the
    endpoint returns 404 rather than leaking existence via 403."""
    resource = db.get(Resource, resource_id)
    if resource is None or resource.deleted_at is not None:
        raise NotFound
    if resource.org_id != user.org_id:
        raise NotFound
    if not user.is_admin and resource.created_by != user.user_id:
        raise NotFound
    return resource


def _visible_resources(db: Session, user: CurrentUser) -> list[Resource]:
    stmt = select(Resource).where(
        Resource.org_id == user.org_id,
        Resource.deleted_at.is_(None),
    )
    return list(db.scalars(stmt).all())


def get_summary(db: Session, user: CurrentUser) -> dict[str, int]:
    counts = {status: 0 for status in ALL_STATUSES}
    now = utcnow()
    for resource in _visible_resources(db, user):
        counts[effective_status(resource, now)] += 1
    return counts


def to_item(resource: Resource, user: CurrentUser, now: datetime) -> ResourceListItem:
    return ResourceListItem(
        id=resource.id,
        title=resource.title,
        type=resource.type,
        category=resource.category,
        status=effective_status(resource, now),
        reject_reason=resource.reject_reason,
        view_count=resource.view_count,
        connect_count=resource.connect_count,
        published_at=resource.published_at,
        expire_at=resource.expire_at,
        updated_at=resource.updated_at,
        created_by_me=(resource.created_by == user.user_id),
    )


def list_resources(
    db: Session,
    user: CurrentUser,
    status: str | None = None,
    cursor: str | None = None,
    limit: int = 20,
) -> tuple[list[ResourceListItem], str | None, bool]:
    if status is not None and status not in ALL_STATUSES:
        raise ValueError("invalid status filter")
    now = utcnow()
    resources = _visible_resources(db, user)
    if status is not None:
        resources = [r for r in resources if effective_status(r, now) == status]
    resources.sort(key=lambda r: (r.updated_at, r.id), reverse=True)
    if cursor:
        c_ts, c_id = _decode_cursor(cursor)
        resources = [
            r for r in resources
            if (r.updated_at, r.id) < (c_ts, c_id)
        ]
    page = resources[: limit + 1]
    has_more = len(page) > limit
    page = page[:limit]
    next_cursor = _encode_cursor(page[-1]) if has_more and page else None
    items = [to_item(r, user, now) for r in page]
    return items, next_cursor, has_more


def offline_resource(db: Session, user: CurrentUser, resource_id: str, reason: str) -> Resource:
    resource = _load_owned(db, user, resource_id)
    if effective_status(resource) != "published":
        raise InvalidTransition("only published resources can be taken offline")
    resource.status = "offline"
    resource.reject_reason = f"下架原因:{reason}"
    resource.updated_at = utcnow()
    db.commit()
    db.refresh(resource)
    return resource


def renew_resource(db: Session, user: CurrentUser, resource_id: str, days: int) -> Resource:
    resource = _load_owned(db, user, resource_id)
    status = effective_status(resource)
    now = utcnow()
    if status == "published":
        # Extend from the current expiry if it is still in the future.
        base_time = resource.expire_at if resource.expire_at and resource.expire_at > now else now
        resource.expire_at = base_time + timedelta(days=days)
        resource.updated_at = now
    elif status == "expired":
        # Expired resources re-enter review before going live again.
        resource.status = "pending_review"
        resource.expire_at = now + timedelta(days=days)
        resource.updated_at = now
    else:
        raise InvalidTransition("only published or expired resources can be renewed")
    db.commit()
    db.refresh(resource)
    return resource


def delete_draft(db: Session, user: CurrentUser, resource_id: str) -> None:
    resource = _load_owned(db, user, resource_id)
    if effective_status(resource) != "draft":
        raise InvalidTransition("only draft resources can be deleted")
    resource.deleted_at = utcnow()
    resource.updated_at = utcnow()
    db.commit()