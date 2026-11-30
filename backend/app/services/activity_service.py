"""Audit trail in activity_logs.csv."""

from __future__ import annotations

import logging

from app.models.activity_log import ActivityLog
from app.schemas.common import Page
from app.services.csv_storage import Storage
from app.services.errors import StorageError

logger = logging.getLogger(__name__)


def log_activity(
    storage: Storage,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str = "",
    details: str = "",
) -> None:
    """Record an action. A logging failure never fails the operation that was already saved."""
    try:
        storage.activity_logs.create(
            {
                "actor": actor[:100],
                "action": action,
                "entity_type": entity_type,
                "entity_id": entity_id[:50],
                "details": details[:10000],
            }
        )
    except StorageError:
        logger.warning("Could not write activity log entry %s %s", action, entity_id, exc_info=True)


def list_activity(
    storage: Storage,
    page: int,
    page_size: int,
    entity_type: str | None = None,
    entity_id: str | None = None,
    actor: str | None = None,
) -> Page[ActivityLog]:
    entries: list[ActivityLog] = storage.activity_logs.view().models  # type: ignore[assignment]
    if entity_type:
        entries = [e for e in entries if e.entity_type == entity_type]
    if entity_id:
        entries = [e for e in entries if e.entity_id == entity_id]
    if actor:
        entries = [e for e in entries if e.actor.casefold() == actor.casefold()]
    entries.sort(key=lambda e: (e.timestamp, e.id), reverse=True)
    start = (page - 1) * page_size
    return Page[ActivityLog].build(entries[start : start + page_size], len(entries), page, page_size)
