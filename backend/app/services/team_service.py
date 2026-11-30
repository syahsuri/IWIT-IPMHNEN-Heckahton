"""Team members (max four) and per-person performance statistics."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from app.config import MAX_TEAM_MEMBERS
from app.models.candidate import Candidate
from app.models.enums import OfficialStatus
from app.models.submission import Submission
from app.models.team import TeamMember
from app.schemas.common import partial_changes
from app.schemas.team import MemberStats, PerformanceRow, TeamMemberCreate, TeamMemberOut, TeamMemberUpdate
from app.services.activity_service import log_activity
from app.services.csv_storage import Storage
from app.services.errors import ConflictError, RecordNotFoundError
from app.services.scoring_engine import ScoreSummary, compute_score

# Columns that store a person's display name; renamed together with the member.
NAME_REFERENCES = (("candidates", "researcher"), ("submissions", "submitted_by"), ("evidence", "researcher"))

_STATUS_FIELD = {
    OfficialStatus.VALID: "valid",
    OfficialStatus.PENDING: "pending",
    OfficialStatus.REJECTED: "rejected",
    OfficialStatus.DUPLICATE: "duplicate",
}


def _key(name: str) -> str:
    return name.strip().casefold()


def compute_stats(
    candidates: Sequence[Candidate], submissions: Sequence[Submission], score: ScoreSummary
) -> tuple[dict[str, MemberStats], dict[str, str]]:
    """Stats keyed by case-folded name, plus the first-seen display name for each key."""
    stats: dict[str, MemberStats] = defaultdict(MemberStats)
    names: dict[str, str] = {}
    counted = set(score.counted_submission_ids)
    for candidate in candidates:
        if candidate.researcher.strip():
            key = _key(candidate.researcher)
            names.setdefault(key, candidate.researcher.strip())
            stats[key].candidates += 1
    for submission in submissions:
        key = _key(submission.submitted_by)
        names.setdefault(key, submission.submitted_by.strip())
        row = stats[key]
        row.submissions += 1
        field = _STATUS_FIELD[submission.official_status]
        setattr(row, field, getattr(row, field) + 1)
        if submission.id in counted:
            row.points += 1
    return stats, names


def _members(storage: Storage) -> list[TeamMember]:
    return sorted(storage.team_members.view().models, key=lambda m: (m.created_at, m.id))  # type: ignore[arg-type]


def _get_member(storage: Storage, member_id: str) -> TeamMember:
    member = storage.team_members.get(member_id)
    if member is None:
        raise RecordNotFoundError(f"No team member with id '{member_id}'.")
    return member  # type: ignore[return-value]


def list_members(storage: Storage) -> list[TeamMemberOut]:
    submissions = storage.submissions.view().models
    stats, _ = compute_stats(storage.candidates.view().models, submissions, compute_score(submissions))  # type: ignore[arg-type]
    return [_out(member, stats) for member in _members(storage)]


def performance(
    storage: Storage, candidates: Sequence[Candidate], submissions: Sequence[Submission], score: ScoreSummary
) -> list[PerformanceRow]:
    """Members first (in creation order), then any other names found in the data."""
    stats, names = compute_stats(candidates, submissions, score)
    rows: list[PerformanceRow] = []
    member_keys: set[str] = set()
    for member in _members(storage):
        key = _key(member.name)
        member_keys.add(key)
        rows.append(PerformanceRow(name=member.name, is_member=True, member_id=member.id, stats=stats.get(key, MemberStats())))
    others = sorted((k for k in stats if k and k not in member_keys), key=lambda k: names[k].casefold())
    rows.extend(PerformanceRow(name=names[k], is_member=False, member_id=None, stats=stats[k]) for k in others)
    return rows


def create_member(storage: Storage, data: TeamMemberCreate, actor: str) -> TeamMemberOut:
    with storage.team_members.locked():
        members = _members(storage)
        if len(members) >= MAX_TEAM_MEMBERS:
            raise ConflictError(f"The team already has the maximum of {MAX_TEAM_MEMBERS} members.", code="team_limit")
        _ensure_unique_name(members, data.name)
        member: TeamMember = storage.team_members.create(data.model_dump())  # type: ignore[assignment]
    log_activity(storage, actor, "team.member_added", "team_member", member.id, member.name)
    return _out(member, {})


def update_member(storage: Storage, member_id: str, data: TeamMemberUpdate, actor: str) -> TeamMemberOut:
    current = _get_member(storage, member_id)
    changes = partial_changes(data, TeamMember)
    renamed = "name" in changes and changes["name"] != current.name
    with storage.team_members.locked():
        if renamed:
            _ensure_unique_name(_members(storage), changes["name"], exclude_id=member_id)
        member: TeamMember = storage.team_members.update(member_id, changes)  # type: ignore[assignment]
    details = "Changed: " + ", ".join(sorted(changes))
    if renamed:
        moved = sum(
            storage.stores[table].replace_values(column, current.name, member.name, reason="rename-member")
            for table, column in NAME_REFERENCES
        )
        details += f"; renamed '{current.name}' -> '{member.name}' in {moved} record(s)"
    log_activity(storage, actor, "team.member_updated", "team_member", member_id, details)
    return list_members_by_id(storage)[member_id]


def delete_member(storage: Storage, member_id: str, actor: str) -> None:
    member = _get_member(storage, member_id)
    storage.team_members.delete(member_id)
    log_activity(storage, actor, "team.member_removed", "team_member", member_id, member.name)


def list_members_by_id(storage: Storage) -> dict[str, TeamMemberOut]:
    return {m.id: m for m in list_members(storage)}


def _ensure_unique_name(members: Sequence[TeamMember], name: str, exclude_id: str | None = None) -> None:
    for member in members:
        if member.id != exclude_id and _key(member.name) == _key(name):
            raise ConflictError(f"A team member named '{member.name}' already exists.", code="duplicate_name")


def _out(member: TeamMember, stats: dict[str, MemberStats]) -> TeamMemberOut:
    return TeamMemberOut(**member.model_dump(), stats=stats.get(_key(member.name), MemberStats()))
