"""The table structure must be produced by the Alembic chain itself."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, inspect, make_url, text

from app.database import upgrade_schema

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = (
    os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
)

EXPECTED_RESOURCE_COLUMNS = {
    "id",
    "org_id",
    "site_id",
    "title",
    "type",
    "category",
    "status",
    "reject_reason",
    "view_count",
    "connect_count",
    "published_at",
    "expire_at",
    "created_by",
    "created_at",
    "updated_at",
    "deleted_at",
}


def _schema_name(prefix: str) -> str:
    return f"me2172_{prefix}_{uuid4().hex[:8]}"


def _admin_engine():
    """Engine on the server default search_path, used to create/drop schemas."""
    url = make_url(BASE_URL).difference_update_query(["options"])
    return create_engine(url)


def _create_schema(schema: str) -> None:
    engine = _admin_engine()
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    finally:
        engine.dispose()


def _drop_schema(schema: str) -> None:
    engine = _admin_engine()
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    finally:
        engine.dispose()


def _schema_url(schema: str) -> str:
    """Same server as DATABASE_URL, isolated in a throwaway schema."""
    url = make_url(BASE_URL).difference_update_query(["options"])
    return url.update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(
        hide_password=False
    )


def test_upgrade_head_builds_the_documented_schema():
    """A fresh PostgreSQL schema gets the full structure from `upgrade head`."""
    schema = _schema_name("mig")
    _create_schema(schema)
    engine = create_engine(_schema_url(schema))
    try:
        upgrade_schema(engine)
        assert engine.dialect.name == "postgresql"

        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert {"resources", "resource_intents", "alembic_version"} <= tables

        columns = {column["name"] for column in inspector.get_columns("resources")}
        assert EXPECTED_RESOURCE_COLUMNS <= columns

        # Unified columns: tenant, site, creator and the soft-delete marker.
        for name in (
            "org_id",
            "site_id",
            "created_by",
            "created_at",
            "updated_at",
            "deleted_at",
        ):
            assert name in columns

        indexes = {index["name"] for index in inspector.get_indexes("resources")}
        assert {"ix_resources_org_id", "ix_resources_created_by"} <= indexes

        # The status enum is rendered as a CHECK constraint on PostgreSQL.
        checks = inspector.get_check_constraints("resources")
        sqltext = " ".join(str(check.get("sqltext") or "") for check in checks)
        for status in (
            "draft",
            "pending_review",
            "published",
            "rejected",
            "offline",
            "expired",
        ):
            assert status in sqltext

        with engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
        assert revision == "0001"
    finally:
        engine.dispose()
        _drop_schema(schema)


def test_cli_upgrade_head_is_idempotent():
    """The documented CLI command can run twice against the same schema."""
    schema = _schema_name("cli")
    _create_schema(schema)
    env = {**os.environ, "DATABASE_URL": _schema_url(schema)}
    env.setdefault("APP_AUTH_TOKEN", "dummy-token")

    def run() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
        )

    try:
        first = run()
        assert first.returncode == 0, first.stderr
        assert "0001" in (first.stdout + first.stderr)

        second = run()
        assert second.returncode == 0, second.stderr
        assert "Running upgrade" not in second.stdout
    finally:
        _drop_schema(schema)
