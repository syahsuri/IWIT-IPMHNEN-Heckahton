"""IWIT FastAPI application entry point.

Run from the ``backend`` directory:  ``uvicorn app.main:app --reload``
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api_errors import register_error_handlers
from app.config import APP_NAME, APP_VERSION, get_settings
from app.dependencies import get_storage
from app.routers import abuse, auto_discovery, candidates, cases, dashboard, discovery, effects, evidence, intel, raw, reports, research, signals, submission_log, submissions, system, team, urls


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_storage().initialize()
    yield


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    lifespan=lifespan,
    description=(
        "Internal research tracker. Internal assessments are kept separate from official "
        "competition decisions, which are recorded manually. Duplicate checks cover the team's "
        "own data only."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().cors_origins),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_error_handlers(app)

for module in (dashboard, candidates, intel, signals, cases, abuse, effects, submission_log, discovery, auto_discovery, evidence, submissions, team, research, urls, reports, raw, system):
    app.include_router(module.router)


@app.get("/api/health", tags=["system"])
def health() -> dict:
    storage = get_storage()
    return {
        "status": "ok",
        "version": APP_VERSION,
        "tables": {name: store.path.exists() for name, store in storage.stores.items()},
    }
