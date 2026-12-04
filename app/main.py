"""FastAPI application entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import database
from .api import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Bring the schema to the latest revision before serving traffic.

    The deployment pipeline runs ``alembic upgrade head`` first; this call is
    then a no-op and the two sources of truth cannot drift.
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
