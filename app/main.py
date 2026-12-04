"""FastAPI application entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import database
from .api import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Bring the schema to the latest revision before serving traffic.

    Running the migration chain at startup keeps the offline SQLite path
    usable without extra steps; on PostgreSQL the deployment pipeline runs
    ``alembic upgrade head`` first and this call is a no-op.
    """
    database.init_db()
    database.upgrade_schema(database.engine)
    yield


app = FastAPI(
    title="Member Mini-program Me-Resources API",
    version="1.1.0",
    lifespan=lifespan,
)
app.include_router(router)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}