"""The table structure must be produced by the Alembic chain itself."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

ROOT = Path(__file__).resolve().parent.parent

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


def _config(url: str) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    return config


def test_upgrade_head_builds_the_documented_schema(tmp_path):
    db_file = tmp_path / "upgrade.sqlite3"
    url = f"sqlite:///{db_file.as_posix()}"
    command.upgrade(_config(url), "head")
    engine = create_engine(url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert {"resources", "resource_intents", "alembic_version"} <= tables

        columns = {c["name"] for c in inspector.get_columns("resources")}
        assert EXPECTED_RESOURCE_COLUMNS <= columns

        # Unified columns: tenant, site, creator and the soft-delete marker.
        for name in ("org_id", "site_id", "created_by", "created_at", "updated_at", "deleted_at"):
            assert name in columns

        indexes = {i["name"] for i in inspector.get_indexes("resources")}
        assert {"ix_resources_org_id", "ix_resources_created_by"} <= indexes

        # The status enum is a CHECK constraint, identical on both backends.
        checks = inspector.get_check_constraints("resources")
        sqltext = " ".join(str(c.get("sqltext") or "") for c in checks)
        for status in ("draft", "pending_review", "published", "rejected", "offline", "expired"):
            assert status in sqltext

        with engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
        assert revision == "0001"
    finally:
        engine.dispose()


def test_cli_upgrade_head_is_idempotent(tmp_path):
    db_file = tmp_path / "cli.sqlite3"
    url = f"sqlite:///{db_file.as_posix()}"
    env = {**os.environ, "DATABASE_URL": url}
    env.setdefault("APP_AUTH_TOKEN", "test-token-123")

    def run() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
        )

    first = run()
    assert first.returncode == 0, first.stderr
    assert "0001" in (first.stdout + first.stderr)

    second = run()
    assert second.returncode == 0, second.stderr
    assert "Running upgrade" not in second.stdout