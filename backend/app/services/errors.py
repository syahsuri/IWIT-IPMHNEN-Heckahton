"""Storage-layer exceptions. Routers map these to HTTP status codes."""

from __future__ import annotations

from datetime import datetime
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


class AppError(Exception):
    """Business-rule failure with an HTTP status, a machine code and optional details."""

    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None, **details: Any) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.details = details


class ConflictError(AppError):
    """The request conflicts with existing data (HTTP 409)."""

    status_code = 409
    code = "conflict"


def ensure_unchanged(current_updated_at: datetime, expected: datetime | None, current: Any) -> None:
    """Raise 409 edit_conflict when the record changed after the client loaded it."""
    if expected is None:
        return
    if expected.tzinfo is None:
        expected = expected.replace(tzinfo=current_updated_at.tzinfo)
    if expected != current_updated_at:
        raise ConflictError(
            "This record was changed by someone else after you opened it. Reload to see their changes, then edit again.",
            code="edit_conflict",
            current=current,
        )


class BusinessRuleError(AppError):
    """The request is well-formed but violates a workflow rule (HTTP 422)."""

    status_code = 422
    code = "rule_violation"


class RecordValidationError(StorageError):
    """One or more records failed schema validation (HTTP 422).

    ``errors`` is a list of ``{"index": int | None, "field": str, "message": str}``.
    """

    def __init__(self, message: str, errors: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.errors = errors
