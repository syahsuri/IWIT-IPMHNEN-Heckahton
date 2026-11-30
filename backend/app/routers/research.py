from __future__ import annotations

from fastapi import APIRouter, Query, Response, status

from app.dependencies import ActorDep, StorageDep
from app.models.enums import SourceType
from app.models.research_source import ResearchSource
from app.schemas.research import ResearchSourceCreate, ResearchSourceUpdate
from app.services import research_service

router = APIRouter(prefix="/api/research", tags=["research"])


@router.get("/sources", response_model=list[ResearchSource])
def list_sources(
    storage: StorageDep,
    source_type: SourceType | None = None,
    active: bool | None = None,
    search: str | None = Query(None, max_length=200),
):
    return research_service.list_sources(storage, source_type, active, search)


@router.post("/sources", response_model=ResearchSource, status_code=status.HTTP_201_CREATED)
def add_source(body: ResearchSourceCreate, storage: StorageDep, actor: ActorDep):
    return research_service.create_source(storage, body, actor)


@router.patch("/sources/{source_id}", response_model=ResearchSource)
def update_source(source_id: str, body: ResearchSourceUpdate, storage: StorageDep, actor: ActorDep):
    return research_service.update_source(storage, source_id, body, actor)


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: str, storage: StorageDep, actor: ActorDep):
    research_service.delete_source(storage, source_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
