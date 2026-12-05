from __future__ import annotations

from fastapi import APIRouter

from app.dependencies import StorageDep
from app.schemas.candidates import CandidateSummary
from app.schemas.submissions import SubmissionSummary
from app.schemas.urls import RelatedMatch, UrlBatchRequest, URLCheckOut, UrlDuplicateCheck, UrlRequest
from app.services.csv_storage import Storage
from app.services.duplicate_detector import INTERNAL_SCOPE_NOTE, find_matches
from app.services.submission_service import submission_order
from app.services.url_normalizer import InvalidURLError, base_domain, seed_domain, url_relation, validate_url

router = APIRouter(prefix="/api/urls", tags=["urls"])


@router.post("/normalize", response_model=URLCheckOut)
def normalize(body: UrlRequest):
    """Apply the competition normalization rules. Invalid URLs return ``valid: false``."""
    return URLCheckOut(**_check_fields(body.url))


@router.post("/check", response_model=UrlDuplicateCheck)
def check(body: UrlRequest, storage: StorageDep):
    """Normalize and look for the URL in the team's own candidates and submissions."""
    return _duplicate_check(storage, body.url, storage.candidates.view().models, storage.submissions.view().models)


@router.post("/check-batch", response_model=list[UrlDuplicateCheck])
def check_batch(body: UrlBatchRequest, storage: StorageDep):
    candidates = storage.candidates.view().models
    submissions = storage.submissions.view().models
    return [_duplicate_check(storage, url, candidates, submissions) for url in body.urls]


def _check_fields(url: str) -> dict:
    result = validate_url(url)
    seed = None
    if result.valid and result.normalized:
        try:
            seed = seed_domain(result.normalized)
        except InvalidURLError:
            seed = None
    return {
        "original": result.original,
        "valid": result.valid,
        "normalized": result.normalized,
        "domain": result.domain,
        "seed_domain": seed,
        "error_code": result.error_code,
        "error_message": result.error_message,
    }


def _duplicate_check(storage: Storage, url: str, candidates, submissions) -> UrlDuplicateCheck:
    fields = _check_fields(url)
    if not fields["valid"]:
        return UrlDuplicateCheck(**fields, note=INTERNAL_SCOPE_NOTE)
    candidate_matches = find_matches(candidates, fields["normalized"])
    submission_matches = find_matches(submissions, fields["normalized"], order=submission_order)
    return UrlDuplicateCheck(
        **fields,
        is_internal_duplicate=bool(candidate_matches or submission_matches),
        candidate_matches=[CandidateSummary.of(c) for c in candidate_matches],
        submission_matches=[SubmissionSummary.of(s) for s in submission_matches],
        related_matches=related_matches(fields["normalized"], candidates, submissions),
        note=INTERNAL_SCOPE_NOTE,
    )


def related_matches(normalized: str, candidates, submissions, limit: int = 20) -> list[RelatedMatch]:
    """Team records for a different path on the same host, or another subdomain of the same domain.

    The competition counts these as different links, but the organizers may judge
    a mere variant of an already-reported site as not valid - worth a second look.
    """
    base = base_domain(normalized.split("/", 1)[0])
    found: list[RelatedMatch] = []
    for kind, records in (("submission", submissions), ("candidate", candidates)):
        for record in records:
            if base_domain(record.normalized_url.split("/", 1)[0]) != base:
                continue
            relation = url_relation(normalized, record.normalized_url)
            if relation:
                status = record.official_status.value if kind == "submission" else record.internal_status.value
                found.append(RelatedMatch(relation=relation, kind=kind, id=record.id, normalized_url=record.normalized_url, status=status))
                if len(found) >= limit:
                    return found
    return found
