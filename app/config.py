"""Application settings loaded exclusively from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    auth_token: str


def get_settings() -> Settings:
    """Read configuration from the environment.

    The auth token has no built-in default: a missing value raises so the
    process exits instead of silently running with a guessable credential.
    """
    database_url = os.getenv("DATABASE_URL", "sqlite://")
    auth_token = os.getenv("APP_AUTH_TOKEN")
    if not auth_token:
        raise RuntimeError(
            "APP_AUTH_TOKEN environment variable is required; "
            "refusing to start without an explicitly configured token."
        )
    return Settings(database_url=database_url, auth_token=auth_token)