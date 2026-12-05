"""A "Kasus": one seed domain the team prepares for one official submission (handbook 2.1)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CaseStatus = Literal["draft", "ready", "submitted", "updated"]
CategoryClaim = Literal["judol", "penipuan", "ilegal_lain", "tidak_yakin"]
MemberRole = Literal["seed", "mirror", "member"]


class CaseMember(BaseModel):
    model_config = ConfigDict(extra="ignore")

    domain: str = Field(max_length=253)  # eTLD+1 (or private-suffix unit), deduplicated
    candidate_id: str | None = None
    role: MemberRole = "member"
    verified: bool = False  # a person checked it is live and belongs to the cluster
    note: str = Field(default="", max_length=1000)


class CaseClaim(BaseModel):
    model_config = ConfigDict(extra="ignore")

    item_code: str = Field(max_length=40)
    evidence_ref: str = Field(default="", max_length=500)  # screenshot:<sha> | raw:<sha>@<offset> | signal:<kind> | text
    quote: str = Field(default="", max_length=2000)  # verbatim from the raw archive (quote test)
    raw_sha256: str = Field(default="", max_length=64)
    ref_id: str = Field(default="", max_length=200)  # ticket / aduan number, copied exactly (ACT_TICKET / ACT_ADUAN)
    evidence_page: int | None = None  # set by the dossier generator from the real layout (T1.9)
    note: str = Field(default="", max_length=1000)


class CaseScreenshot(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sha256: str
    file: str  # relative to the data directory
    filename: str = ""
    content_type: str = ""
    size: int = 0
    domain: str = ""
    url_shown: str = Field(default="", max_length=2000)  # the URL visible in the browser bar
    taken_at: datetime | None = None  # the time visible on the screenshot
    uploaded_at: datetime
    uploaded_by: str = ""
    caption: str = Field(default="", max_length=500)


class Case(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    seed_domain: str
    category_claim: CategoryClaim = "tidak_yakin"
    found_at: datetime | None = None
    summary: str = Field(default="", max_length=4000)
    members: list[CaseMember] = []
    claims: list[CaseClaim] = []
    screenshots: list[CaseScreenshot] = []
    status: CaseStatus = "draft"
    notes: str = Field(default="", max_length=10000)
    created_at: datetime
    created_by: str = ""
    updated_at: datetime
    updated_by: str = ""
    version: int = 1
