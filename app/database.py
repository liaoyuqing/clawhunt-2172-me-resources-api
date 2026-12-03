"""Engine/session wiring for SQLAlchemy 2.0."""

from __future__ import annotations

from typing import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .config import get_settings

engine: Engine | None = None
SessionLocal: sessionmaker[Session] | None = None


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
    return create_engine(url)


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