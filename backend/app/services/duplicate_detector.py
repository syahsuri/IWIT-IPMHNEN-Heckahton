"""Internal duplicate detection by normalized URL.

Scope is strictly the team's own data. The competition's global claim registry
is not accessible, so nothing here says whether a URL is available globally.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from app.models.candidate import Candidate

R = TypeVar("R")

INTERNAL_SCOPE_NOTE = (
    "Internal check only: compares against this team's own records. "
    "Whether a URL was already claimed by another team is known only from the official competition platform."
)


@dataclass(frozen=True, slots=True)
class DuplicateInfo:
    is_duplicate: bool
    group_size: int
    first_record_id: str | None
    is_first: bool


@dataclass(frozen=True, slots=True)
class DuplicateGroup:
    normalized_url: str
    records: list[Candidate]

    @property
    def first_record_id(self) -> str:
        return self.records[0].id


def creation_order(record: Any) -> tuple:
    return (record.created_at, record.id)


def find_matches(
    records: Iterable[R],
    normalized_url: str,
    exclude_id: str | None = None,
    order: Callable[[R], Any] = creation_order,
) -> list[R]:
    """Records whose normalized URL equals ``normalized_url``, earliest first."""
    matches = [r for r in records if r.normalized_url == normalized_url and r.id != exclude_id]  # type: ignore[attr-defined]
    return sorted(matches, key=order)


def _groups(candidates: Sequence[Candidate]) -> dict[str, list[Candidate]]:
    groups: dict[str, list[Candidate]] = {}
    for candidate in candidates:
        groups.setdefault(candidate.normalized_url, []).append(candidate)
    for members in groups.values():
        members.sort(key=creation_order)
    return groups


def duplicate_groups(candidates: Sequence[Candidate]) -> list[DuplicateGroup]:
    groups = [DuplicateGroup(url, members) for url, members in _groups(candidates).items() if len(members) > 1]
    return sorted(groups, key=lambda g: creation_order(g.records[0]))


def duplicate_annotations(candidates: Sequence[Candidate]) -> dict[str, DuplicateInfo]:
    result: dict[str, DuplicateInfo] = {}
    for members in _groups(candidates).values():
        size = len(members)
        first = members[0].id
        for member in members:
            result[member.id] = DuplicateInfo(
                is_duplicate=size > 1,
                group_size=size,
                first_record_id=first if size > 1 else None,
                is_first=member.id == first,
            )
    return result


SINGLE = DuplicateInfo(is_duplicate=False, group_size=1, first_record_id=None, is_first=True)
