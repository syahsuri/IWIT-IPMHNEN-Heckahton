"""IWIT FastAPI application entry point.

Run from the ``backend`` directory:  ``uvicorn app.main:app --reload``
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import APP_NAME, APP_VERSION, get_settings
from app.dependencies import get_storage


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_storage().initialize()
    yield


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().cors_origins),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["system"])
def health() -> dict:
    storage = get_storage()
    return {
        "status": "ok",
        "version": APP_VERSION,
        "tables": {name: store.path.exists() for name, store in storage.stores.items()},
    }
