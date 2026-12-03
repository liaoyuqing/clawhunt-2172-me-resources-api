"""Effective-status helpers.

The resource-connection module is the long-term owner of the `expired` state.
Until it feeds status updates back, this module derives `expired` at query
time from `expire_at < now` for still-published resources."""

from __future__ import annotations

from .models import Resource, utcnow


def is_effectively_expired(resource: Resource, now=None) -> bool:
    now = now or utcnow()
    return (
        resource.status == "published"
        and resource.expire_at is not None
        and resource.expire_at < now
    )


def effective_status(resource: Resource, now=None) -> str:
    if is_effectively_expired(resource, now):
        return "expired"
    return resource.status