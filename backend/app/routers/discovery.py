"""Lawful candidate discovery: text extraction, certificate logs, search queries."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict

from fastapi import APIRouter

from app.dependencies import ActorDep, StorageDep
from app.schemas.discovery import (
    AddCandidatesOut,
    AddCandidatesRequest,
    ClassifyRequest,
    CTSearchRequest,
    DiscoveryResultOut,
    DiscoveryRowOut,
    ExtractRequest,
    QueriesOut,
    QueryRequest,
    SkippedOut,
)
from app.services import ai_service, discovery_service

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


def _result(rows, found: int) -> DiscoveryResultOut:
    return DiscoveryResultOut(
        rows=[DiscoveryRowOut(**asdict(r)) for r in rows],
        counts=dict(Counter(r.status for r in rows)),
        found=found,
    )


@router.post("/extract", response_model=DiscoveryResultOut)
def extract(body: ExtractRequest, storage: StorageDep):
    """Pull URLs/domains out of pasted text and classify them against the team's records."""
    urls = discovery_service.extract_urls(body.text)
    return _result(discovery_service.classify(storage, urls, body.keep_path), len(urls))


@router.post("/classify", response_model=DiscoveryResultOut)
def classify(body: ClassifyRequest, storage: StorageDep):
    """Classify a list of URLs (e.g. domains linked from a checked site)."""
    return _result(discovery_service.classify(storage, body.urls, body.keep_path), len(body.urls))


@router.post("/ct-search", response_model=DiscoveryResultOut)
def ct_search(body: CTSearchRequest, storage: StorageDep):
    """Domains with recently issued certificates matching a keyword (public crt.sh logs)."""
    hosts, seen_at = discovery_service.ct_search(storage.settings, body.keyword, body.days)
    return _result(discovery_service.classify(storage, hosts, seen_at=seen_at), len(hosts))


@router.post("/queries", response_model=QueriesOut)
def queries(body: QueryRequest, storage: StorageDep):
    """Search-engine queries that tend to surface suspect sites (AI-generated, or built-in templates)."""
    if body.use_ai and storage.settings.ai_configured:
        items = ai_service.generate_queries(storage.settings, body.category, body.keywords, body.count)
        return QueriesOut(source="ai", queries=items)
    notice = "" if not body.use_ai else "AI is not configured; showing built-in query templates."
    return QueriesOut(source="templates", queries=ai_service.template_queries(body.category, body.keywords, body.count), notice=notice)


@router.post("/candidates", response_model=AddCandidatesOut, status_code=201)
def add_candidates(body: AddCandidatesRequest, storage: StorageDep, actor: ActorDep):
    """Record the chosen URLs as candidates (already-recorded URLs are skipped)."""
    created, skipped = discovery_service.add_candidates(
        storage,
        body.urls,
        actor,
        category=body.category,
        discovery_source=body.discovery_source,
        researcher=body.researcher,
        priority=body.priority,
        discovery_date=body.discovery_date,
    )
    return AddCandidatesOut(created=created, skipped=[SkippedOut(**s) for s in skipped])
