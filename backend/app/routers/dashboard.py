from __future__ import annotations

from fastapi import APIRouter

from app.dependencies import StorageDep
from app.schemas.dashboard import Dashboard
from app.services.dashboard_service import build_dashboard

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=Dashboard)
def dashboard(storage: StorageDep):
    """Candidate pipeline counts, official results, points, timeline, categories and team performance."""
    return build_dashboard(storage)
