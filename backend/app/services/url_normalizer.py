"""Competition URL normalization and validation.

Implements the organizer's rules exactly, and nothing more:

1. Ignore the HTTP/HTTPS scheme.
2. Remove a leading ``www.`` label.
3. Lowercase the host name.
4. Drop the query string (everything after ``?``).
5. Drop the fragment (everything after ``#``).
6. Remove trailing slash(es).
7. Preserve the path as-is (no dot-segment resolution, no percent-decoding).
8. Keep the path case-sensitive.

Validation rejects: non-HTTP(S) schemes, explicit ports, credentials,
IP-address hosts, localhost, malformed host names and inputs longer than
``MAX_URL_LENGTH`` characters (measured after trimming surrounding whitespace).

The parser is hand-written instead of relying on ``urllib.parse`` so the path
is never re-encoded or otherwise altered.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass

MAX_URL_LENGTH = 300
ALLOWED_SCHEMES = frozenset({"http", "https"})

# "scheme://..." (hierarchical form)
_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.\-]*)://")
# "scheme:..." without "//" (e.g. mailto:, javascript:). A digit right after
# the colon means "host:port" rather than a scheme, e.g. "tokobudi.id:8080".
_OPAQUE_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.\-]*):(?!\d)")
_LABEL_RE = re.compile(r"^[a-z0-9_](?:[a-z0-9_\-]{0,61}[a-z0-9_])?$")
_TLD_RE = re.compile(r"^(?:[a-z]{2,63}|xn--[a-z0-9\-]{1,59})$")


class InvalidURLError(ValueError):
    """Raised when a URL violates the competition's URL rules."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class NormalizedURL:
    original: str
    normalized: str
    host: str
    path: str

    @property
    def domain(self) -> str:
        return self.host


@dataclass(frozen=True, slots=True)
class URLCheck:
    """Non-raising validation result (used by APIs and import previews)."""

    original: str
    valid: bool
    normalized: str | None = None
    domain: str | None = None
    error_code: str | None = None
    error_message: str | None = None


def normalize_url(raw: str) -> NormalizedURL:
    """Validate ``raw`` and return its normalized form.

    Raises :class:`InvalidURLError` with a machine-readable ``code``.
    """
    if raw is None:
        raise InvalidURLError("empty", "URL is required.")
    text = str(raw).strip()
    if not text:
        raise InvalidURLError("empty", "URL is required.")
    if len(text) > MAX_URL_LENGTH:
        raise InvalidURLError(
            "too_long",
            f"URL is {len(text)} characters; the maximum is {MAX_URL_LENGTH}.",
        )
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in text) or "\\" in text:
        raise InvalidURLError(
            "invalid_characters", "URL must not contain spaces, control characters or backslashes."
        )

    rest = _strip_scheme(text)

    # Query and fragment start at the first "?" or "#", whichever comes first.
    rest = re.split(r"[?#]", rest, maxsplit=1)[0]

    slash = rest.find("/")
    authority, path = (rest, "") if slash == -1 else (rest[:slash], rest[slash:])

    host = _validate_authority(authority)
    path = path.rstrip("/")
    return NormalizedURL(original=raw, normalized=host + path, host=host, path=path)


def validate_url(raw: str) -> URLCheck:
    """Like :func:`normalize_url` but returns a result object instead of raising."""
    try:
        result = normalize_url(raw)
    except InvalidURLError as exc:
        return URLCheck(original=raw, valid=False, error_code=exc.code, error_message=exc.message)
    return URLCheck(original=raw, valid=True, normalized=result.normalized, domain=result.host)


def _strip_scheme(text: str) -> str:
    match = _SCHEME_RE.match(text)
    if match:
        scheme = match.group(1).lower()
        if scheme not in ALLOWED_SCHEMES:
            raise InvalidURLError(
                "unsupported_scheme", f"Only HTTP and HTTPS URLs are allowed (got '{scheme}')."
            )
        return text[match.end():]
    if text.startswith("//"):
        return text[2:]
    match = _OPAQUE_SCHEME_RE.match(text)
    if match:
        scheme = match.group(1).lower()
        if scheme in ALLOWED_SCHEMES:
            raise InvalidURLError("invalid_url", f"Malformed URL: expected '{scheme}://' before the host.")
        raise InvalidURLError(
            "unsupported_scheme", f"Only HTTP and HTTPS URLs are allowed (got '{scheme}')."
        )
    return text


def _validate_authority(authority: str) -> str:
    if not authority:
        raise InvalidURLError("missing_host", "URL has no host name.")
    if "@" in authority:
        raise InvalidURLError(
            "credentials_not_allowed", "URLs containing a username or password are not allowed."
        )
    if authority.startswith("["):
        raise InvalidURLError("ip_address_not_allowed", "IP-address URLs are not allowed.")
    if ":" in authority:
        port = authority.rsplit(":", 1)[1]
        if port == "" or port.isdigit():
            raise InvalidURLError("port_not_allowed", "URLs with an explicit port are not allowed.")
        raise InvalidURLError("invalid_host", f"Invalid host name '{authority}'.")

    host = authority.lower()
    if host.startswith("www."):
        host = host[4:]

    if host == "localhost" or host.endswith(".localhost"):
        raise InvalidURLError("localhost_not_allowed", "localhost URLs are not allowed.")
    if _is_ip_like(host):
        raise InvalidURLError("ip_address_not_allowed", "IP-address URLs are not allowed.")
    if not host.isascii():
        raise InvalidURLError(
            "invalid_host",
            "Internationalized host names must be entered in punycode form (xn--...).",
        )
    labels = host.split(".")
    if len(labels) < 2:
        raise InvalidURLError("invalid_host", f"Host '{host}' must be a full domain name (e.g. example.id).")
    if any(not _LABEL_RE.match(label) for label in labels):
        raise InvalidURLError("invalid_host", f"Invalid host name '{host}'.")
    if not _TLD_RE.match(labels[-1]):
        raise InvalidURLError("invalid_host", f"Invalid top-level domain in '{host}'.")
    if len(host) > 253:
        raise InvalidURLError("invalid_host", "Host name is longer than 253 characters.")
    return host


def _is_ip_like(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    # Shorthand / numeric forms browsers also resolve as IPv4, e.g. "127.1".
    labels = host.split(".")
    return all(label.isdigit() for label in labels if label) and any(labels)
