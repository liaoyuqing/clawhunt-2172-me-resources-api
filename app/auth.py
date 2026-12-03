"""Header-based authentication and tenant/permission context.

A single shared token (read from the environment) guards the endpoints. The
upstream auth module is expected to supply the caller id, org and role; here
they arrive as headers so this service can be exercised offline. This is a
stand-in for token/session lookup, not a production identity provider."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from .config import get_settings


@dataclass(frozen=True)
class CurrentUser:
    user_id: str
    org_id: str
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def get_current_user(
    x_auth_token: Annotated[str | None, Header(alias="X-Auth-Token")] = None,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    x_org_id: Annotated[str | None, Header(alias="X-Org-Id")] = None,
    x_user_role: Annotated[str | None, Header(alias="X-User-Role")] = None,
) -> CurrentUser:
    expected = get_settings().auth_token
    if not x_auth_token or not secrets.compare_digest(x_auth_token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    if not x_user_id or not x_org_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing identity headers",
        )
    role = "admin" if (x_user_role or "").lower() == "admin" else "member"
    return CurrentUser(user_id=x_user_id, org_id=x_org_id, role=role)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]