"""Test fixtures: in-memory SQLite, dependency override, seed data."""

from __future__ import annotations

import os
from datetime import timedelta

# Configure the required token before importing the application.
os.environ.setdefault("APP_AUTH_TOKEN", "test-token-123")
os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import get_db
from app.models import Base, Resource, ResourceIntent, utcnow

TOKEN = "test-token-123"
ORG = "org-alpha"
OTHER_ORG = "org-beta"
ADMIN_ID = "user-admin"
MEMBER_ID = "user-member"
COLLEAGUE_ID = "user-colleague"


def auth_headers(user_id: str, role: str = "member", org: str = ORG) -> dict[str, str]:
    return {
        "X-Auth-Token": TOKEN,
        "X-User-Id": user_id,
        "X-Org-Id": org,
        "X-User-Role": role,
    }


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()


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