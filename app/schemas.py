"""Pydantic schemas exposed by the mini-program \"my resources\" API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ResourceListItem(BaseModel):
    """Public list projection.

    Deliberately excludes any initiator identity. Only the aggregated
    `connect_count` is exposed for connection activity.
    """

    id: str
    title: str
    type: str
    category: str
    status: str
    reject_reason: str | None
    view_count: int
    connect_count: int
    published_at: datetime | None
    expire_at: datetime | None
    updated_at: datetime
    created_by_me: bool


class ResourcePage(BaseModel):
    items: list[ResourceListItem]
    next_cursor: str | None
    has_more: bool


class StatusSummary(BaseModel):
    draft: int
    pending_review: int
    published: int
    rejected: int
    offline: int
    expired: int


class OfflineRequest(BaseModel):
    reason: Literal["已完成对接", "信息过期", "其他"] = Field(
        description="下架原因枚举"
    )


class RenewRequest(BaseModel):
    days: Literal[30, 60, 90] = Field(description="续期天数，枚举 30 / 60 / 90")