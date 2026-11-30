"""Shared FastAPI dependencies."""

from datetime import datetime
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


def get_expected_version(
    x_expected_updated_at: Annotated[
        datetime | None,
        Header(description="The record's updated_at as last seen by the client; a mismatch returns 409 edit_conflict."),
    ] = None,
) -> datetime | None:
    """Optimistic concurrency: prevents one teammate silently overwriting another's edit."""
    return x_expected_updated_at


StorageDep = Annotated[Storage, Depends(get_storage)]
ActorDep = Annotated[str, Depends(get_actor)]
ExpectedVersionDep = Annotated[datetime | None, Depends(get_expected_version)]
