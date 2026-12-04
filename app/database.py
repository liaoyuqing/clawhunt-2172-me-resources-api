"""Engine/session wiring plus the Alembic entry point."""

from __future__ import annotations

from pathlib import Path
from typing import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .config import get_settings

engine: Engine | None = None
SessionLocal: sessionmaker[Session] | None = None

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def build_engine(url: str | None = None) -> Engine:
    url = url or get_settings().database_url
    if url.startswith("sqlite"):
        # A single shared connection keeps an in-memory database alive.
        if url in ("sqlite://", "sqlite:///:memory:"):
            return create_engine(
                url,
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True)


def upgrade_schema(target_engine: Engine) -> None:
    """Apply the Alembic migration chain to ``target_engine``.

    The table structure has exactly one source of truth: the revisions under
    ``alembic/versions``. Neither the application nor the tests call
    ``Base.metadata.create_all``. The connection is handed to Alembic through
    ``config.attributes`` so an in-memory SQLite database keeps its single
    shared connection while PostgreSQL simply reuses a pooled one.
    """
    from alembic import command
    from alembic.config import Config

    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    # The real connection is handed over through config.attributes below, so
    # Alembic never needs to dial this URL itself. Render it with the password
    # hidden so a log line or a traceback can never echo the credential.
    config.set_main_option(
        "sqlalchemy.url", target_engine.url.render_as_string(hide_password=True)
    )
    with target_engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def init_db(custom_engine: Engine | None = None) -> None:
    global engine, SessionLocal
    engine = custom_engine or build_engine()
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    if SessionLocal is None:
        raise RuntimeError("Database is not initialised")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
