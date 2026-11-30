"""Shared request/response building blocks."""

from __future__ import annotations

import math
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict

from app.models.common import CSVModel
from app.services.url_normalizer import normalize_url

T = TypeVar("T")

SortOrder = Literal["asc", "desc"]


class InputModel(BaseModel):
    """Request body base: trims strings and rejects unknown (e.g. derived) fields."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int

    @classmethod
    def build(cls, items: list[Any], total: int, page: int, page_size: int) -> Page:
        return cls(items=items, total=total, page=page, page_size=page_size, pages=math.ceil(total / page_size))


def check_competition_url(value: str | None) -> str | None:
    """Field validator: reject URLs that break the competition rules."""
    if value is not None:
        normalize_url(value)
    return value


def partial_changes(update: BaseModel, model: type[CSVModel]) -> dict[str, Any]:
    """Explicitly-sent fields of a PATCH body, with ``null`` interpreted per field:

    * text fields -> cleared to ``""``
    * optional fields (date, quality, timestamps) -> cleared to ``None``
    * required / defaulted non-text fields -> ignored (cannot be cleared)
    """
    changes: dict[str, Any] = {}
    for name, value in update.model_dump(exclude_unset=True).items():
        if value is None:
            field = model.model_fields[name]
            if field.is_required():
                continue
            if field.annotation is str:
                value = ""
            elif field.default is not None:
                continue
        changes[name] = value
    return changes
