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
    seed_domain: str | None = None  # eTLD+1 used as the submission's seed (handbook 2.1)
    error_code: str | None = None
    error_message: str | None = None


class RelatedMatch(BaseModel):
    """A different URL on the same host (path variant) or registrable domain (subdomain variant)."""

    relation: Literal["path_variant", "subdomain_variant"]
    kind: Literal["candidate", "submission"]
    id: str
    normalized_url: str
    status: str


class UrlDuplicateCheck(URLCheckOut):
    is_internal_duplicate: bool = False
    candidate_matches: list[CandidateSummary] = []
    submission_matches: list[SubmissionSummary] = []
    related_matches: list[RelatedMatch] = []
    scope: Literal["internal"] = "internal"
    note: str
