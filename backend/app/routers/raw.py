"""Archived raw responses of site checks and the exact-quote check (handbook 4.4 quote test)."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.dependencies import StorageDep
from app.schemas.raw import QuoteCheckOut, QuoteIn, RawMetaOut, RawSearchHit
from app.services import raw_archive

router = APIRouter(prefix="/api/raw", tags=["raw"])


@router.get("/{sha256}", response_model=RawMetaOut)
def raw_meta(sha256: str, storage: StorageDep):
    """Meta data of an archived response: size, content type and every fetch (URL, time, status, headers)."""
    return raw_archive.meta(storage.settings, sha256)


@router.get("/{sha256}/body")
def raw_body(sha256: str, storage: StorageDep):
    """The archived bytes, always served as plain text (never rendered: it is a suspect site's page)."""
    data = raw_archive.raw_bytes(storage.settings, sha256)
    return Response(
        content=data,
        media_type="text/plain; charset=utf-8",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Content-Disposition": f'inline; filename="{sha256}.txt"',
        },
    )


@router.post("/{sha256}/quote", response_model=QuoteCheckOut)
def check_quote(sha256: str, body: QuoteIn, storage: StorageDep):
    """Accept a quote only when it appears verbatim in the archived response."""
    return asdict(raw_archive.check_quote(storage.settings, sha256, body.quote))


@router.get("/{sha256}/search", response_model=list[RawSearchHit])
def search(sha256: str, storage: StorageDep, q: str = Query(min_length=2, max_length=200), limit: int = 20):
    """Find a word in the raw text; every snippet returned is verbatim and can be used as a quote."""
    return raw_archive.search(storage.settings, sha256, q, max(1, min(limit, 100)))
