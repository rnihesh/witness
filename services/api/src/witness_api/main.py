"""FastAPI app. Run locally: uv run witness-api"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from witness_api import routes_a2a, routes_bitbucket, routes_config, routes_public, routes_support
from witness_api.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(title="Witness", lifespan=lifespan, docs_url=None, redoc_url=None)
app.include_router(routes_a2a.router)
app.include_router(routes_bitbucket.router)
app.include_router(routes_config.router)
app.include_router(routes_public.router)
app.include_router(routes_support.router)


@app.get("/healthz", status_code=204)
async def healthz() -> None:
    return None


def run() -> None:
    import uvicorn

    uvicorn.run("witness_api.main:app", host="0.0.0.0", port=8080, proxy_headers=True)
