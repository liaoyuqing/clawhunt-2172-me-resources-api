"""Reproduce the PostgreSQL 16 evidence run.

Usage (from the repository root):

    python scripts/pg16_verify.py

The script starts the bundled PostgreSQL 16 server, creates a scratch
database, applies ``alembic upgrade head``, dumps the resulting schema through
the SQLAlchemy inspector, then runs the whole pytest suite with
``DATABASE_URL`` pointing at that database. Both raw outputs are written to
``docs/checks/``. No external service, credential or network access is needed.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, urlunsplit

import pgserver
import psycopg

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "docs" / "checks"
DATA_DIR = Path(os.environ.get("PGSERVER_DATA_DIR", str(ROOT / ".pg16-data")))
DB_NAME = "clawhunt_2172"
MASK_URL = "postgresql+psycopg://<embedded-pg16>/" + DB_NAME

#: Any dotted-quad listener address, whatever the local port happens to be.
IPV4_PATTERN = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b(?::\d+)?")
MASK_HOST = "<local-host>"


def listener_host(base_uri: str) -> str | None:
    """Host the embedded server listens on, taken from the live URI."""
    parts = urlsplit(base_uri)
    if parts.hostname:
        return parts.hostname
    values = parse_qs(parts.query).get("host")
    return values[0] if values else None


def mask(text: str, url: str, host: str | None) -> str:
    """Remove the local listening address so evidence stays host-agnostic."""
    masked = text.replace(url, MASK_URL)
    if host:
        masked = re.sub(rf"(?<![\w.-]){re.escape(host)}(?::\d+)?", MASK_HOST, masked)
    return IPV4_PATTERN.sub(MASK_HOST, masked)


def scratch_url(base_uri: str) -> str:
    parts = urlsplit(base_uri)
    with_db = urlunsplit((parts.scheme, parts.netloc, "/" + DB_NAME, parts.query, ""))
    return with_db.replace("postgresql://", "postgresql+psycopg://", 1)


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


def _initdb_with_c_locale() -> None:
    """Initialise the data directory with the C locale.

    On a Windows host whose system locale is a legacy code page, initdb
    aborts with an encoding error before the server can start. Pinning the
    locale keeps the evidence run reproducible on any workstation.
    """
    bin_dir = Path(pgserver.__file__).resolve().parent / "pginstall" / "bin"
    initdb = bin_dir / ("initdb.exe" if os.name == "nt" else "initdb")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(initdb),
            "-D",
            str(DATA_DIR),
            "--auth=trust",
            "--auth-local=trust",
            "--encoding=utf8",
            "--locale=C",
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def start_server():
    try:
        return pgserver.get_server(str(DATA_DIR), cleanup_mode=None)
    except Exception:
        if (DATA_DIR / "PG_VERSION").exists():
            raise
        _initdb_with_c_locale()
        return pgserver.get_server(str(DATA_DIR), cleanup_mode=None)


def main() -> int:
    CHECKS.mkdir(parents=True, exist_ok=True)
    server = start_server()
    base_uri = server.get_uri()
    with psycopg.connect(base_uri, autocommit=True) as connection:
        server_version = connection.execute("SHOW server_version").fetchone()[0]
        # Always start from an empty database so the log shows the whole
        # migration chain being applied, not an already-stamped schema.
        connection.execute(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)')
        connection.execute(f'CREATE DATABASE "{DB_NAME}"')

    url = scratch_url(base_uri)
    host = listener_host(base_uri)
    env = dict(os.environ)
    env["DATABASE_URL"] = url
    env["PYTHONIOENCODING"] = "utf-8"

    print(f"server_version = {server_version}", flush=True)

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
            "# Command (repository root, embedded PostgreSQL 16)",
            f"$ DATABASE_URL={MASK_URL} python -m alembic upgrade head",
            f"# server_version: {server_version}",
            f"# exit code: {upgrade.returncode}",
            "# --- alembic output ---",
            upgrade_text.strip(),
            "# --- schema after upgrade (SQLAlchemy inspector) ---",
            schema_text,
            "",
        ]
    )
    (CHECKS / "alembic-upgrade.log").write_text(
        mask(alembic_log, url, host), encoding="utf-8"
    )
    print("alembic upgrade exit code:", upgrade.returncode, flush=True)
    print("tables:", [line for line in schema_text.splitlines() if line.startswith("TABLE ")], flush=True)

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
            "# Command (repository root, embedded PostgreSQL 16)",
            f"$ DATABASE_URL={MASK_URL} python -m pytest -v",
            f"# elapsed={elapsed:.1f}s",
            "# --- pytest output ---",
            pytest_text.strip(),
            "",
        ]
    )
    (CHECKS / "pytest-pg16.log").write_text(
        mask(pytest_log, url, host), encoding="utf-8"
    )
    print("pytest exit code:", tests.returncode, f"elapsed={elapsed:.1f}s", flush=True)
    print((pytest_text.strip().splitlines() or [""])[-1], flush=True)
    return 0 if upgrade.returncode == 0 and tests.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())