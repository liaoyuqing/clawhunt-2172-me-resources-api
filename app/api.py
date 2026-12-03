"""FastAPI routes for the member \"my resources\" API."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from . import service
from .auth import CurrentUserDep
from .database import get_db
from .schemas import (
    OfflineRequest,
    RenewRequest,
    ResourceListItem,
    ResourcePage,
    StatusSummary,
)

router = APIRouter(prefix="/api/mini/me/resources", tags=["me-resources"])

DbDep = Annotated[Session, Depends(get_db)]


@router.get("/summary", response_model=StatusSummary)
def get_summary(user: CurrentUserDep, db: DbDep) -> StatusSummary:
    return StatusSummary(**service.get_summary(db, user))


@router.get("", response_model=ResourcePage)
def list_resources(
    user: CurrentUserDep,
    db: DbDep,
    status_filter: Annotated[
        Literal["draft", "pending_review", "published", "rejected", "offline", "expired"] | None,
        Query(alias="status"),
    ] = None,
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ResourcePage:
    try:
        items, next_cursor, has_more = service.list_resources(
            db, user, status=status_filter, cursor=cursor, limit=limit
        )
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid cursor")
    return ResourcePage(items=items, next_cursor=next_cursor, has_more=has_more)


@router.post("/{resource_id}/offline", response_model=ResourceListItem)
def offline(
    resource_id: str, payload: OfflineRequest, user: CurrentUserDep, db: DbDep
) -> ResourceListItem:
    try:
        resource = service.offline_resource(db, user, resource_id, payload.reason)
    except service.NotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="resource not found")
    except service.InvalidTransition:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="invalid state transition")
    from .timeutils import utcnow  # local import keeps module import graph flat
    return service.to_item(resource, user, utcnow())


@router.post("/{resource_id}/renew", response_model=ResourceListItem)
def renew(
    resource_id: str, payload: RenewRequest, user: CurrentUserDep, db: DbDep
) -> ResourceListItem:
    try:
        resource = service.renew_resource(db, user, resource_id, payload.days)
    except service.NotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="resource not found")
    except service.InvalidTransition:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="invalid state transition")
    from .timeutils import utcnow
    return service.to_item(resource, user, utcnow())


@router.delete("/{resource_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_resource(resource_id: str, user: CurrentUserDep, db: DbDep) -> None:
    try:
        service.delete_draft(db, user, resource_id)
    except service.NotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="resource not found")
    except service.InvalidTransition:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="only draft can be deleted")