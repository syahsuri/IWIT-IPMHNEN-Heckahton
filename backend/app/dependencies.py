"""Shared FastAPI dependencies."""

from functools import lru_cache

from app.config import get_settings
from app.services.csv_storage import Storage


@lru_cache
def get_storage() -> Storage:
    return Storage(get_settings())
