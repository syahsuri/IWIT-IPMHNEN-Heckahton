from __future__ import annotations

from pydantic import Field

from app.models.common import PublicURL
from app.models.enums import SourceType
from app.schemas.common import InputModel


class ResearchSourceCreate(InputModel):
    name: str = Field(min_length=1, max_length=200)
    url: PublicURL = Field(default="", max_length=2000)
    source_type: SourceType = SourceType.OTHER
    description: str = Field(default="", max_length=2000)
    notes: str = Field(default="", max_length=10000)
    active: bool = True


class ResearchSourceUpdate(InputModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    url: PublicURL | None = Field(default=None, max_length=2000)
    source_type: SourceType | None = None
    description: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=10000)
    active: bool | None = None
