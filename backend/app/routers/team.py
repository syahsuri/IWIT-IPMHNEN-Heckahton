from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.dependencies import ActorDep, StorageDep
from app.schemas.team import TeamMemberCreate, TeamMemberOut, TeamMemberUpdate
from app.services import team_service

router = APIRouter(prefix="/api/team", tags=["team"])


@router.get("", response_model=list[TeamMemberOut])
def list_members(storage: StorageDep):
    return team_service.list_members(storage)


@router.post("", response_model=TeamMemberOut, status_code=status.HTTP_201_CREATED)
def add_member(body: TeamMemberCreate, storage: StorageDep, actor: ActorDep):
    return team_service.create_member(storage, body, actor)


@router.patch("/{member_id}", response_model=TeamMemberOut)
def update_member(member_id: str, body: TeamMemberUpdate, storage: StorageDep, actor: ActorDep):
    """Renaming a member also renames them on their candidates, submissions and evidence."""
    return team_service.update_member(storage, member_id, body, actor)


@router.delete("/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(member_id: str, storage: StorageDep, actor: ActorDep):
    team_service.delete_member(storage, member_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
