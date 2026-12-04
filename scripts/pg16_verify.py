"""Regenerate the PostgreSQL 16 evidence files under docs/checks/.

Usage (from the repository root):

    DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE python scripts/pg16_verify.py

The database (or the schema selected through the connection URL) must be
empty: the script applies ``alembic upgrade head``, dumps the resulting
tables through the SQLAlchemy inspector, then runs the whole pytest suite
with the same DATABASE_URL. Both raw outputs are written to docs/checks/
with the credential-bearing URL replaced by a redacted example URL, so the evidence
can be committed. The database itself is never dropped by this script.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "docs" / "checks"
MASK_URL = "postgresql+psycopg://USER:PASSWORD@PG16_HOST:PORT/DATABASE"
WORKDIR = str(ROOT.parent)

IPV4_PATTERN = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b(?::\d+)?")


def mask(text: str, url: str) -> str:
    """Remove the connection string, the checkout path and listener addresses."""
    masked = text.replace(url, MASK_URL)
    masked = masked.replace(WORKDIR, "<workdir>")
    masked = masked.replace(str(ROOT), "<repo>")
    return IPV4_PATTERN.sub("<pg16-host>", masked)


def server_version(url: str) -> str:
    from sqlalchemy import create_engine, text

    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            return connection.execute(text("SHOW server_version")).scalar_one()
    finally:
        engine.dispose()


def inspector_dump(url: str) -> str:
    from sqlalchemy import create_engine, inspect

    engine = create_engine(url)
    lines: list[str] = []
    try:
        inspector = inspect(engine)
        for table in sorted(inspector.get_table_names()):
            lines.append(f"TABLE {table}")
            for column in inspector.get_columns(table):
                lines.append(
                    "  COLUMN {name} {type} nullable={nullable} default={default}".format(
                        name=column["name"],
                        type=column["type"],
                        nullable=column["nullable"],
                        default=column.get("default"),
                    )
                )
            for index in inspector.get_indexes(table):
                lines.append(
                    "  INDEX {name} {cols} unique={unique}".format(
                        name=index["name"],
                        cols=index["column_names"],
                        unique=index["unique"],
                    )
                )
            for check in inspector.get_check_constraints(table):
                lines.append(
                    "  CHECK {name}: {sql}".format(
                        name=check.get("name"), sql=check.get("sqltext")
                    )
                )
    finally:
        engine.dispose()
    return "\n".join(lines)


def main() -> int:
    url = (os.environ.get("DATABASE_URL") or "").strip()
    if not url.startswith(("postgresql", "postgres")):
        print("DATABASE_URL must point to a PostgreSQL 16 database.", file=sys.stderr)
        return 2

    CHECKS.mkdir(parents=True, exist_ok=True)
    version = server_version(url)
    print(f"server_version = {version}", flush=True)

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"

    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    upgrade_text = (upgrade.stdout or "") + (upgrade.stderr or "")
    schema_text = inspector_dump(url)
    alembic_log = "\n".join(
        [
            "# Command (repository root, PostgreSQL 16)",
            f"$ DATABASE_URL={MASK_URL} python -m alembic upgrade head",
            f"# server_version: {version}",
            f"# exit code: {upgrade.returncode}",
            "# --- alembic output ---",
            upgrade_text.strip(),
            "# --- schema after upgrade (SQLAlchemy inspector) ---",
            schema_text,
            "",
        ]
    )
    (CHECKS / "alembic-upgrade.log").write_text(mask(alembic_log, url), encoding="utf-8")
    print("alembic upgrade exit code:", upgrade.returncode, flush=True)
    print(
        "tables:",
        [line for line in schema_text.splitlines() if line.startswith("TABLE ")],
        flush=True,
    )

    started = time.time()
    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "-v"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    elapsed = time.time() - started
    pytest_text = (tests.stdout or "") + (tests.stderr or "")
    pytest_log = "\n".join(
        [
            "# Command (repository root, PostgreSQL 16)",
            f"$ DATABASE_URL={MASK_URL} python -m pytest -v",
            f"# server_version: {version}",
            f"# elapsed={elapsed:.1f}s",
            "# --- pytest output ---",
            pytest_text.strip(),
            "",
        ]
    )
    pytest_body = mask(pytest_log, url)
    (CHECKS / "pytest-postgres.log").write_text(pytest_body, encoding="utf-8")

    # Historical filenames kept so old review links keep resolving; the body is
    # the current PostgreSQL 16 run, never a stale SQLite run.
    stale_note = (
        "# Historical filename kept for continuity; the body below is the "
        "current PostgreSQL 16 run, identical to docs/checks/pytest-postgres.log.\n"
    )
    for legacy in ("pytest.log", "pytest-pg16.log"):
        (CHECKS / legacy).write_text(stale_note + pytest_body, encoding="utf-8")

    identity = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_identity_token.py", "-v"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    identity_text = (identity.stdout or "") + (identity.stderr or "")
    identity_log = "\n".join(
        [
            "# Command (repository root, PostgreSQL 16)",
            f"$ DATABASE_URL={MASK_URL} python -m pytest tests/test_identity_token.py -v",
            f"# server_version: {version}",
            f"# exit code: {identity.returncode}",
            "# --- pytest output ---",
            identity_text.strip(),
            "",
        ]
    )
    (CHECKS / "identity-token.log").write_text(mask(identity_log, url), encoding="utf-8")
    print("identity tests exit code:", identity.returncode, flush=True)
    print("pytest exit code:", tests.returncode, f"elapsed={elapsed:.1f}s", flush=True)
    print((pytest_text.strip().splitlines() or [""])[-1], flush=True)
    return (
        0
        if upgrade.returncode == 0 and tests.returncode == 0 and identity.returncode == 0
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())