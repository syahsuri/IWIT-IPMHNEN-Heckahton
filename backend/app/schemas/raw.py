from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RawMetaOut(BaseModel):
    sha256: str
    size: int
    content_type: str = ""
    charset: str = ""
    first: dict[str, Any] | None = None
    fetches: list[dict[str, Any]] = []


class QuoteIn(BaseModel):
    """Not stripped: a quote must match the raw response byte for byte, spaces included."""

    model_config = ConfigDict(extra="forbid")
    quote: str = Field(min_length=1, max_length=2000)


class QuoteCheckOut(BaseModel):
    ok: bool
    sha256: str
    quote: str
    offset: int | None = None
    occurrences: int = 0
    context: str = ""
    message: str = ""


class RawSearchHit(BaseModel):
    offset: int
    match: str
    context: str
