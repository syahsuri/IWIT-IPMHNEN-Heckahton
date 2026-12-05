"""Raw response archive + quote validation (handbook 4.4: the organizers run a quote test).

Every passive site check stores the exact bytes it received (body of the final response, at most
``site_check_service.MAX_BYTES``) and the response headers:

* ``data/raw/<sha256>.html`` (or ``.bin`` when the response is not text);
* ``data/raw/<sha256>.json``: ``{sha256, size, content_type, charset, first: {...}, fetches: [...]}``
  where every fetch is ``{url, final_url, fetched_at, http_status, headers}``.

Identical bodies are stored once (content addressed); every fetch is appended to the meta file.

Quotes in the dossier and claims must be copied from these files **exactly**: ``check_quote``
accepts only an exact substring of the decoded raw text, never of a cleaned-up or translated version.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from app.config import Settings
from app.models.common import now
from app.services.errors import BusinessRuleError, RecordNotFoundError, StorageError
from app.utils.atomic import atomic_write_bytes

MAX_FETCHES_KEPT = 50
MAX_QUOTE_CHARS = 2000
CONTEXT_CHARS = 120

_SHA_RE = re.compile(r"^[0-9a-f]{64}$")
_CHARSET_RE = re.compile(r"charset=([\w.-]+)", re.IGNORECASE)
_lock = threading.Lock()


@dataclass(slots=True)
class RawRef:
    sha256: str
    size: int
    path: str  # relative to the data directory


@dataclass(slots=True)
class QuoteCheck:
    ok: bool
    sha256: str
    quote: str
    offset: int | None = None  # character offset in the decoded raw text
    occurrences: int = 0
    context: str = ""
    message: str = ""


def _is_text(content_type: str, body: bytes) -> bool:
    lowered = content_type.lower()
    if any(t in lowered for t in ("html", "text", "json", "xml", "javascript")):
        return True
    return not content_type and body.lstrip()[:1] == b"<"


def _paths(settings: Settings, sha256: str) -> tuple[Path | None, Path]:
    meta = settings.raw_dir / f"{sha256}.json"
    for ext in (".html", ".bin"):
        body = settings.raw_dir / f"{sha256}{ext}"
        if body.exists():
            return body, meta
    return None, meta


def store(
    settings: Settings,
    *,
    url: str,
    final_url: str,
    http_status: int | None,
    headers: dict[str, str],
    body: bytes,
    fetched_at: datetime | None = None,
) -> RawRef:
    """Archive one response body (deduplicated by sha256) and record this fetch in its meta file."""
    sha256 = hashlib.sha256(body).hexdigest()
    headers = {str(k).lower(): str(v) for k, v in headers.items()}
    content_type = headers.get("content-type", "")
    ext = ".html" if _is_text(content_type, body) else ".bin"
    match = _CHARSET_RE.search(content_type)
    fetch = {
        "url": url,
        "final_url": final_url,
        "fetched_at": (fetched_at or now()).isoformat(),
        "http_status": http_status,
        "headers": dict(headers),
    }
    with _lock:
        try:
            settings.raw_dir.mkdir(parents=True, exist_ok=True)
            existing, meta_path = _paths(settings, sha256)
            if existing is None:
                atomic_write_bytes(settings.raw_dir / f"{sha256}{ext}", body)
                existing = settings.raw_dir / f"{sha256}{ext}"
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {
                    "sha256": sha256,
                    "size": len(body),
                    "content_type": content_type,
                    "charset": match.group(1).lower() if match else "",
                    "first": fetch,
                    "fetches": [],
                }
            meta["fetches"] = (meta.get("fetches", []) + [fetch])[-MAX_FETCHES_KEPT:]
            atomic_write_bytes(meta_path, json.dumps(meta, ensure_ascii=False, indent=1).encode("utf-8"))
        except OSError as exc:
            raise StorageError(f"Could not archive the raw response: {exc}") from exc
    return RawRef(sha256=sha256, size=len(body), path=str(existing.relative_to(settings.data_dir)).replace("\\", "/"))


def _check_sha(sha256: str) -> str:
    sha256 = (sha256 or "").lower()
    if not _SHA_RE.match(sha256):
        raise RecordNotFoundError("Unknown raw response id.")
    return sha256


def meta(settings: Settings, sha256: str) -> dict[str, Any]:
    sha256 = _check_sha(sha256)
    body, meta_path = _paths(settings, sha256)
    if body is None:
        raise RecordNotFoundError(f"No archived response {sha256}.")
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"sha256": sha256, "size": body.stat().st_size, "content_type": "", "charset": "", "first": None, "fetches": []}


def raw_bytes(settings: Settings, sha256: str) -> bytes:
    sha256 = _check_sha(sha256)
    body, _ = _paths(settings, sha256)
    if body is None:
        raise RecordNotFoundError(f"No archived response {sha256}.")
    data = body.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise StorageError(f"Archived response {sha256} was modified on disk (hash mismatch).")
    return data


def raw_text(settings: Settings, sha256: str) -> str:
    """The archived body decoded with its declared charset (UTF-8 otherwise), undecodable bytes replaced."""
    data = raw_bytes(settings, sha256)
    charset = meta(settings, sha256).get("charset") or "utf-8"
    try:
        return data.decode(charset, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def _context(text: str, offset: int, length: int) -> str:
    start = max(0, offset - CONTEXT_CHARS)
    end = min(len(text), offset + length + CONTEXT_CHARS)
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


def check_quote(settings: Settings, sha256: str, quote: str) -> QuoteCheck:
    """Accept ``quote`` only when it occurs verbatim in the archived raw text."""
    sha256 = _check_sha(sha256)
    if not quote or not quote.strip():
        raise BusinessRuleError("The quote is empty.", code="empty_quote")
    if len(quote) > MAX_QUOTE_CHARS:
        raise BusinessRuleError(f"Quotes are limited to {MAX_QUOTE_CHARS} characters.", code="quote_too_long")
    text = raw_text(settings, sha256)
    offset = text.find(quote)
    if offset < 0:
        hint = ""
        if text.lower().find(quote.lower()) >= 0:
            hint = " (it appears with different upper/lower case: copy it exactly)"
        elif " ".join(text.split()).find(" ".join(quote.split())) >= 0:
            hint = " (it appears with different spacing or line breaks: copy it exactly from the raw text)"
        return QuoteCheck(False, sha256, quote, message=f"Not found verbatim in the raw response{hint}.")
    return QuoteCheck(
        True, sha256, quote, offset=offset, occurrences=text.count(quote), context=_context(text, offset, len(quote)),
        message="Found verbatim in the raw response.",
    )


def search(settings: Settings, sha256: str, term: str, limit: int = 20) -> list[dict[str, Any]]:
    """Case-insensitive search of the raw text: snippets to copy quotes from (each snippet is verbatim raw)."""
    term = (term or "").strip()
    if len(term) < 2:
        raise BusinessRuleError("Search for at least 2 characters.", code="term_too_short")
    text = raw_text(settings, sha256)
    lowered, needle = text.lower(), term.lower()
    results: list[dict[str, Any]] = []
    start = 0
    while len(results) < limit:
        offset = lowered.find(needle, start)
        if offset < 0:
            break
        exact = text[offset : offset + len(term)]
        results.append({"offset": offset, "match": exact, "context": _context(text, offset, len(term))})
        start = offset + len(term)
    return results
