"""ORM models for the member-space resource domain."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

#: Canonical lifecycle states of a resource. The same tuple backs the database
#: constraint (see alembic/versions/0001_create_me_resources.py) and the API
#: filter enum, so the allowed values cannot drift between layers.
RESOURCE_STATUSES = (
    "draft",
    "pending_review",
    "published",
    "rejected",
    "offline",
    "expired",
)


def status_enum() -> Enum:
    """Portable enum column type.

    ``native_enum=False`` renders a VARCHAR plus a CHECK constraint on every
    dialect, so PostgreSQL 16 and SQLite enforce exactly the same value set.
    """
    return Enum(
        *RESOURCE_STATUSES,
        name="resource_status",
        native_enum=False,
        create_constraint=True,
    )


def utcnow() -> datetime:
    """Naive UTC timestamp, stored consistently across both backends."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Resource(Base):
    __tablename__ = "resources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(status_enum(), nullable=False, default="draft")
    reject_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Aggregated count only; individual initiator records live in ResourceIntent.
    connect_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expire_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ResourceIntent(Base):
    """Inbound connection intents. Contains initiator identity that must never
    be exposed through the "my resources" list endpoint."""

    __tablename__ = "resource_intents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    resource_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    initiator_name: Mapped[str] = mapped_column(String(120), nullable=False)
    initiator_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    initiator_company: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)