"""Shared FastAPI dependencies."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Header

from app.config import get_settings
from app.services.csv_storage import Storage


@lru_cache
def get_storage() -> Storage:
    return Storage(get_settings())


def get_actor(x_actor: Annotated[str | None, Header(description="Team member performing the action")] = None) -> str:
    """No authentication in the local version: the UI identifies the acting member via ``X-Actor``."""
    return (x_actor or "").strip()[:100]


StorageDep = Annotated[Storage, Depends(get_storage)]
ActorDep = Annotated[str, Depends(get_actor)]
