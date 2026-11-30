"""Storage-layer exceptions. Routers map these to HTTP status codes."""

from __future__ import annotations

from typing import Any


class StorageError(Exception):
    """Base class for storage failures (maps to HTTP 500 unless more specific)."""


class StorageBusyError(StorageError):
    """A table file is locked by another writer (HTTP 503)."""


class RecordNotFoundError(StorageError):
    """No record with the requested id (HTTP 404)."""


class DuplicateIdError(StorageError):
    """A record with the same id already exists (HTTP 409)."""


class BackupNotFoundError(StorageError):
    """Unknown, invalid or out-of-bounds backup id (HTTP 404)."""


class RecordValidationError(StorageError):
    """One or more records failed schema validation (HTTP 422).

    ``errors`` is a list of ``{"index": int | None, "field": str, "message": str}``.
    """

    def __init__(self, message: str, errors: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.errors = errors
