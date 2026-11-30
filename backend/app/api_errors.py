"""Map domain/storage exceptions to consistent JSON errors.

Every error body has ``detail`` (human-readable) and ``code`` (machine-readable);
validation errors add ``errors: [{field, message}]``.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.services.errors import (
    AppError,
    BackupNotFoundError,
    DuplicateIdError,
    RecordNotFoundError,
    RecordValidationError,
    StorageBusyError,
    StorageError,
)
from app.services.url_normalizer import InvalidURLError

_STORAGE_ERRORS: dict[type[StorageError], tuple[int, str]] = {
    RecordNotFoundError: (404, "not_found"),
    DuplicateIdError: (409, "duplicate_id"),
    BackupNotFoundError: (404, "backup_not_found"),
    StorageBusyError: (503, "storage_busy"),
    StorageError: (500, "storage_error"),
}


def _body(detail: str, code: str, **extra: Any) -> dict[str, Any]:
    return jsonable_encoder({"detail": detail, "code": code, **extra})


def _location(loc: tuple) -> str:
    return ".".join(str(part) for part in loc if part not in ("body", "query", "path", "header")) or "__root__"


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(_body(exc.message, exc.code, **exc.details), status_code=exc.status_code)

    @app.exception_handler(RecordValidationError)
    async def record_validation(_: Request, exc: RecordValidationError) -> JSONResponse:
        return JSONResponse(_body(str(exc), "validation_error", errors=exc.errors), status_code=422)

    async def storage_error(_: Request, exc: StorageError) -> JSONResponse:
        status, code = _STORAGE_ERRORS.get(type(exc), _STORAGE_ERRORS[StorageError])
        return JSONResponse(_body(str(exc), code), status_code=status)

    for error_type in _STORAGE_ERRORS:
        app.add_exception_handler(error_type, storage_error)

    @app.exception_handler(InvalidURLError)
    async def invalid_url(_: Request, exc: InvalidURLError) -> JSONResponse:
        return JSONResponse(
            _body(exc.message, "invalid_url", errors=[{"field": "url", "message": exc.message, "reason": exc.code}]),
            status_code=422,
        )

    @app.exception_handler(RequestValidationError)
    async def request_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"field": _location(tuple(err.get("loc", ()))), "message": str(err.get("msg", "")).removeprefix("Value error, ")}
            for err in exc.errors()
        ]
        summary = "; ".join(f"{e['field']}: {e['message']}" for e in errors[:3])
        return JSONResponse(_body(f"Invalid request - {summary}", "validation_error", errors=errors), status_code=422)
