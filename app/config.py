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

    Both values are required: there is no built-in default, so a process that
    is started without an explicit configuration exits instead of silently
    falling back to a guessable credential or an unintended local database.
    """
    database_url = os.getenv("DATABASE_URL")
    auth_token = os.getenv("APP_AUTH_TOKEN")
    missing = [
        name
        for name, value in (("DATABASE_URL", database_url), ("APP_AUTH_TOKEN", auth_token))
        if not value
    ]
    if missing:
        raise RuntimeError(
            "Missing required environment variable(s): "
            + ", ".join(missing)
            + "; see .env.example. Refusing to start with implicit defaults."
        )
    return Settings(database_url=database_url, auth_token=auth_token)