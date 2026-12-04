"""Test fixtures for both supported database paths.

The schema always comes from ``alembic upgrade head`` — no fixture calls
``Base.metadata.create_all`` any more, so a test can never pass against a
table structure that the migration chain does not produce.

* PostgreSQL 16 (primary): set ``DATABASE_URL`` (or ``TEST_DATABASE_URL``) to a
  ``postgresql+psycopg://`` URL. The chain runs once per session and every
  test starts from truncated tables.
* SQLite in-memory (optional offline fast path): used when no PostgreSQL URL
  is configured; a fresh shared connection is migrated per test.
"""

from __future__ import annotations

import functools
import os
from datetime import timedelta

# Configure the required variables before importing the application.
os.environ.setdefault("APP_AUTH_TOKEN", "test-token-123")
os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import get_db, upgrade_schema
from app.models import Resource, ResourceIntent, utcnow

# Read the token back so an outer harness may inject its own value.
TOKEN = os.environ["APP_AUTH_TOKEN"]
ORG = "org-alpha"
OTHER_ORG = "org-beta"
ADMIN_ID = "user-admin"
MEMBER_ID = "user-member"
COLLEAGUE_ID = "user-colleague"

DATABASE_URL = (
    os.environ.get("TEST_DATABASE_URL")
    or os.environ.get("DATABASE_URL")
    or "sqlite://"
)
IS_POSTGRES = DATABASE_URL.startswith(("postgresql", "postgres"))


@functools.lru_cache(maxsize=1)
def postgres_engine() -> Engine:
    """Session-scoped PostgreSQL engine with the migration chain applied."""
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
    upgrade_schema(engine)
    return engine


def pytest_report_header(config) -> str:
    """Record which backend and which server build the suite actually ran on."""
    if not IS_POSTGRES:
        return (
            "database: sqlite in-memory (optional offline path); "
            "schema: alembic upgrade head"
        )
    engine = postgres_engine()
    impl = f"{type(engine.dialect).__module__}.{type(engine.dialect).__name__}"
    with engine.connect() as connection:
        server_version = connection.execute(text("SHOW server_version")).scalar_one()
        db_name = connection.execute(text("SELECT current_database()")).scalar_one()
    return (
        f"database: {impl} (PostgresqlImpl); server_version={server_version}; "
        f"database={db_name}; schema: alembic upgrade head"
    )


def auth_headers(user_id: str, role: str = "member", org: str = ORG) -> dict[str, str]:
    return {
        "X-Auth-Token": TOKEN,
        "X-User-Id": user_id,
        "X-Org-Id": org,
        "X-User-Role": role,
    }


def _new_session(engine: Engine):
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return factory()


@pytest.fixture()
def db_session():
    if IS_POSTGRES:
        engine = postgres_engine()
        with engine.begin() as connection:
            connection.execute(
                text(
                    "TRUNCATE TABLE resource_intents, resources "
                    "RESTART IDENTITY CASCADE"
                )
            )
        session = _new_session(engine)
        try:
            yield session
        finally:
            session.close()
        return

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    upgrade_schema(engine)
    session = _new_session(engine)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def override() -> object:
        yield db_session

    main.app.dependency_overrides[get_db] = override
    test_client = TestClient(main.app)
    try:
        yield test_client
    finally:
        main.app.dependency_overrides.clear()


def make_resource(
    session,
    *,
    title: str,
    status: str = "draft",
    owner: str = MEMBER_ID,
    org: str = ORG,
    type_: str = "office",
    category: str = "space",
    connect_count: int = 0,
    expire_delta_days: int | None = None,
    published: bool = True,
    deleted: bool = False,
) -> Resource:
    now = utcnow()
    expire_at = None
    if expire_delta_days is not None:
        expire_at = now + timedelta(days=expire_delta_days)
    resource = Resource(
        title=title,
        type=type_,
        category=category,
        status=status,
        org_id=org,
        created_by=owner,
        connect_count=connect_count,
        view_count=7,
        published_at=now if published else None,
        expire_at=expire_at,
        updated_at=now,
        deleted_at=now if deleted else None,
    )
    session.add(resource)
    session.commit()
    session.refresh(resource)
    return resource