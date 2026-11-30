"""Registry of CSV-backed tables: file name, schema and id prefix for each."""

from __future__ import annotations

from dataclasses import dataclass

from app.models.activity_log import ActivityLog
from app.models.candidate import Candidate
from app.models.common import CSVModel
from app.models.evidence import Evidence
from app.models.research_source import ResearchSource
from app.models.submission import Submission
from app.models.team import TeamMember


@dataclass(frozen=True)
class TableSpec:
    name: str
    filename: str
    model: type[CSVModel]
    id_prefix: str
    id_width: int = 6

    @property
    def columns(self) -> list[str]:
        return self.model.csv_columns()


CANDIDATES = TableSpec("candidates", "candidates.csv", Candidate, "CAN")
SUBMISSIONS = TableSpec("submissions", "submissions.csv", Submission, "SUB")
TEAM_MEMBERS = TableSpec("team_members", "team_members.csv", TeamMember, "MEM")
EVIDENCE = TableSpec("evidence", "evidence.csv", Evidence, "EVD")
RESEARCH_SOURCES = TableSpec("research_sources", "research_sources.csv", ResearchSource, "SRC")
ACTIVITY_LOGS = TableSpec("activity_logs", "activity_logs.csv", ActivityLog, "LOG")

ALL_TABLES: tuple[TableSpec, ...] = (
    CANDIDATES,
    SUBMISSIONS,
    TEAM_MEMBERS,
    EVIDENCE,
    RESEARCH_SOURCES,
    ACTIVITY_LOGS,
)
