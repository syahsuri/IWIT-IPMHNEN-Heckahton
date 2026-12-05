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


# Fallback when the Public Suffix List snapshot is missing: second-level suffixes under which the
# registrable domain has three labels (``toko.co.id``).
_MULTI_LABEL_SUFFIXES = frozenset(
    {
        "co.id", "or.id", "ac.id", "go.id", "web.id", "my.id", "biz.id", "sch.id", "net.id",
        "mil.id", "desa.id", "ponpes.id", "id.id",
        "co.uk", "org.uk", "ac.uk", "com.au", "net.au", "com.br", "com.my", "com.sg", "com.ph",
        "co.in", "com.vn", "co.jp", "com.cn", "com.hk", "co.kr", "co.za", "com.mx", "com.ar",
        "com.tr", "com.tw", "co.th", "com.kh", "com.pk", "com.bd", "com.ng",
    }
)
# Hosting platforms where every subdomain is a separate site run by a different
# owner (``slotgacor.blogspot.com``): the subdomain is the "registrable" part.
# Applied on top of the PSL's private section (some of these are not listed there).
_SHARED_HOSTING_SUFFIXES = frozenset(
    {
        "blogspot.com", "wordpress.com", "github.io", "gitlab.io", "netlify.app", "vercel.app",
        "pages.dev", "workers.dev", "web.app", "firebaseapp.com", "weebly.com", "wixsite.com",
        "glitch.me", "herokuapp.com", "onrender.com", "carrd.co", "webflow.io", "framer.website",
        "notion.site", "mystrikingly.com", "square.site", "jimdosite.com", "site123.me",
        "000webhostapp.com", "tumblr.com", "medium.com", "substack.com", "linktr.ee",
    }
)


def base_domain(host: str) -> str:
    """Registrable domain (eTLD+1) of a normalized host, from the bundled Public Suffix List.

    ``blog.tokobudi.id`` -> ``tokobudi.id``; ``a.toko.co.id`` -> ``toko.co.id``;
    ``a.b.blogspot.com`` -> ``b.blogspot.com`` (private suffix: each subdomain is its own site).
    """
    from app.services import psl  # local import: psl is optional at import time

    host = host.lower().strip(".")
    labels = host.split(".")
    if len(labels) > 2 and ".".join(labels[-2:]) in _SHARED_HOSTING_SUFFIXES:
        return ".".join(labels[-3:])
    if psl.available():
        return psl.registrable_domain(host)
    if len(labels) > 2 and ".".join(labels[-2:]) in _MULTI_LABEL_SUFFIXES:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


_AUTHORITY_RE = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.\-]*://)?([^/?#\\]*)")


def seed_domain(raw: str) -> str:
    """Seed domain of a submission (handbook 2.1): lowercase eTLD+1, no ``www``, path, port or scheme.

    Accepts a URL or a bare host, also an internationalized one (``mañana.com`` -> ``xn--maana-pta.com``).
    Raises :class:`InvalidURLError` for IP addresses, localhost, credentials or malformed hosts.
    """
    text = (raw or "").strip()
    if not text:
        raise InvalidURLError("empty", "Empty domain.")
    match = _AUTHORITY_RE.match(text)
    authority = match.group(1) if match else ""
    if "@" in authority:
        raise InvalidURLError("credentials", "Credentials are not part of a domain.")
    authority = re.sub(r":\d*$", "", authority).strip().strip(".").lower()
    try:
        host = ".".join(
            label if label.isascii() else label.encode("idna").decode("ascii") for label in authority.split(".")
        )
    except UnicodeError as exc:
        raise InvalidURLError("invalid_host", f"Not a valid internationalized domain: {authority}") from exc
    check = validate_url(host)
    if not check.valid or not check.normalized:
        raise InvalidURLError(check.error_code or "invalid_host", check.error_message or f"Not a valid domain: {raw}")
    return base_domain(check.normalized.split("/", 1)[0])


def same_seed(a: str, b: str) -> bool:
    """True when two hosts/URLs share a seed domain (their subdomains count as one, anti-farming)."""
    try:
        return seed_domain(a) == seed_domain(b)
    except InvalidURLError:
        return False


def url_relation(a: str, b: str) -> str | None:
    """How two *different* normalized URLs relate, or ``None`` when unrelated.

    ``"path_variant"``: same host, different path (``situs.id/a`` vs ``situs.id/b``).
    ``"subdomain_variant"``: different host under the same registrable domain.
    """
    if a == b:
        return None
    host_a, host_b = a.split("/", 1)[0], b.split("/", 1)[0]
    if host_a == host_b:
        return "path_variant"
    if base_domain(host_a) == base_domain(host_b):
        return "subdomain_variant"
    return None
