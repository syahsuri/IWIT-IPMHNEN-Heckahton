"""Registry of lawful public information sources."""

from __future__ import annotations

from app.models.enums import SourceType
from app.models.research_source import ResearchSource
from app.schemas.common import partial_changes
from app.schemas.research import ResearchSourceCreate, ResearchSourceUpdate
from app.services.activity_service import log_activity
from app.services.csv_storage import Storage
from app.services.errors import RecordNotFoundError


def list_sources(
    storage: Storage,
    source_type: SourceType | None = None,
    active: bool | None = None,
    search: str | None = None,
) -> list[ResearchSource]:
    sources: list[ResearchSource] = storage.research_sources.view().models  # type: ignore[assignment]
    if source_type:
        sources = [s for s in sources if s.source_type is source_type]
    if active is not None:
        sources = [s for s in sources if s.active is active]
    needle = (search or "").strip().casefold()
    if needle:
        sources = [
            s for s in sources if needle in f"{s.name} {s.url} {s.description} {s.notes}".casefold()
        ]
    return sorted(sources, key=lambda s: (s.name.casefold(), s.id))


def _get(storage: Storage, source_id: str) -> ResearchSource:
    source = storage.research_sources.get(source_id)
    if source is None:
        raise RecordNotFoundError(f"No research source with id '{source_id}'.")
    return source  # type: ignore[return-value]


def create_source(storage: Storage, data: ResearchSourceCreate, actor: str) -> ResearchSource:
    source: ResearchSource = storage.research_sources.create(data.model_dump())  # type: ignore[assignment]
    log_activity(storage, actor, "source.created", "research_source", source.id, source.name)
    return source


def update_source(storage: Storage, source_id: str, data: ResearchSourceUpdate, actor: str) -> ResearchSource:
    _get(storage, source_id)
    changes = partial_changes(data, ResearchSource)
    source: ResearchSource = storage.research_sources.update(source_id, changes)  # type: ignore[assignment]
    log_activity(storage, actor, "source.updated", "research_source", source_id, "Changed: " + ", ".join(sorted(changes)))
    return source


def delete_source(storage: Storage, source_id: str, actor: str) -> None:
    source = _get(storage, source_id)
    storage.research_sources.delete(source_id)
    log_activity(storage, actor, "source.deleted", "research_source", source_id, source.name)
