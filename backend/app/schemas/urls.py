from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.candidates import CandidateSummary
from app.schemas.common import InputModel
from app.schemas.submissions import SubmissionSummary


class UrlRequest(InputModel):
    url: str = Field(max_length=2000)


class UrlBatchRequest(InputModel):
    urls: list[str] = Field(min_length=1, max_length=500)


class URLCheckOut(BaseModel):
    original: str
    valid: bool
    normalized: str | None = None
    domain: str | None = None
    error_code: str | None = None
    error_message: str | None = None


class UrlDuplicateCheck(URLCheckOut):
    is_internal_duplicate: bool = False
    candidate_matches: list[CandidateSummary] = []
    submission_matches: list[SubmissionSummary] = []
    scope: Literal["internal"] = "internal"
    note: str
