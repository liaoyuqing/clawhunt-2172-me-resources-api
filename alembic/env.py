"""Alembic runtime environment.

The migration chain is the only source of truth for the table structure, so
this module binds ``target_metadata`` to the application models. The database
URL always comes from the environment; nothing is hard-coded here.
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.models import Base  # noqa: E402  (import after sys.path is set)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Bind the ORM metadata so autogenerate compares against the real models.
target_metadata = Base.metadata


def get_url() -> str:
    # An explicit -x/configuration value (set by the application startup hook or
    # by the test fixtures) wins over the ambient environment variable.
    configured = config.get_main_option("sqlalchemy.url")
    if configured:
        return configured
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL must be set to run migrations; see .env.example."
        )
    return url


def run_migrations_offline() -> None:
    """Emit SQL without connecting (``alembic upgrade head --sql``)."""
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run against a live database connection.

    When the caller (application startup or the test fixtures) already holds a
    connection, Alembic reuses it; the migration then commits with the
    caller's transaction instead of opening a second connection.
    """
    connection = config.attributes.get("connection")
    if connection is not None:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = get_url()
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
