"""FastAPI application entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import database
from .api import router
from .models import Base


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    Base.metadata.create_all(bind=database.engine)
    yield


app = FastAPI(
    title="Member Mini-program Me-Resources API",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(router)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}