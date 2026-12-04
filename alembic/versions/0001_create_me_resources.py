"""Create the member-space resource tables (order 2172 baseline).

Deliberately self-contained: the status tuple is repeated here instead of
being imported from the application package, because an applied revision is
history and must never change when the models evolve.

Revision ID: 0001
Revises:
Create Date: 2026-12-04

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATUSES = ("draft", "pending_review", "published", "rejected", "offline", "expired")


def status_enum() -> sa.Enum:
    """Portable enum: VARCHAR + CHECK on PostgreSQL and SQLite alike."""
    return sa.Enum(
        *STATUSES,
        name="resource_status",
        native_enum=False,
        create_constraint=True,
    )


def upgrade() -> None:
    op.create_table(
        "resources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=64), nullable=False),
        sa.Column("site_id", sa.String(length=64), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("status", status_enum(), nullable=False, server_default="draft"),
        sa.Column("reject_reason", sa.String(length=500), nullable=True),
        sa.Column("view_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("connect_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("expire_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_resources_org_id", "resources", ["org_id"])
    op.create_index("ix_resources_created_by", "resources", ["created_by"])

    op.create_table(
        "resource_intents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("resource_id", sa.String(length=36), nullable=False),
        sa.Column("initiator_name", sa.String(length=120), nullable=False),
        sa.Column("initiator_phone", sa.String(length=32), nullable=False),
        sa.Column("initiator_company", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_resource_intents_resource_id", "resource_intents", ["resource_id"])


def downgrade() -> None:
    op.drop_index("ix_resource_intents_resource_id", table_name="resource_intents")
    op.drop_table("resource_intents")
    op.drop_index("ix_resources_created_by", table_name="resources")
    op.drop_index("ix_resources_org_id", table_name="resources")
    op.drop_table("resources")