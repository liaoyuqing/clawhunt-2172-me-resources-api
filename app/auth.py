"""Authentication: shared service token plus a signed caller identity.

Two credentials are required on every request:

* X-Auth-Token - proves the caller may talk to this service at all; it is
  compared against APP_AUTH_TOKEN in constant time.
* X-User-Token - an HMAC-signed "uid|org_id|role|exp" issued by the gateway
  after it authenticated the user. The signature and expiry are verified on
  every request (see app/identity.py); plain-text identity headers are
  ignored, so a caller cannot claim another user id or the admin role.

The gateway/JWT swap point is decode_identity(); CurrentUser stays the same.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from .config import get_settings
from .identity import IdentityError, decode_identity


@dataclass(frozen=True)
class CurrentUser:
    user_id: str
    org_id: str
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def _unauthorized() -> HTTPException:
    """One generic 401 for every failure: no oracle about the reason."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    x_auth_token: Annotated[str | None, Header(alias="X-Auth-Token")] = None,
    x_user_token: Annotated[str | None, Header(alias="X-User-Token")] = None,
) -> CurrentUser:
    expected = get_settings().auth_token
    if not x_auth_token or not secrets.compare_digest(x_auth_token, expected):
        raise _unauthorized()
    if not x_user_token:
        raise _unauthorized()
    try:
        identity = decode_identity(x_user_token, auth_token=expected)
    except IdentityError:
        raise _unauthorized() from None
    return CurrentUser(
        user_id=identity.user_id,
        org_id=identity.org_id,
        role=identity.role,
    )


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
