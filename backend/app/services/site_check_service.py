"""Passive, one-shot website check.

Opens a candidate's front page **once**, the way a browser would: one GET,
following at most a few redirects, reading at most ``MAX_BYTES``. Nothing else:
no crawling, no path guessing, no port scanning, no form submission, no login.

Safety:

* Every hop (including redirects) must resolve to a public IP address, so the
  check can never be pointed at the team's own network (SSRF guard).
* Only ``http``/``https`` on default ports, never credentials.
* Response size and time are capped.

The result classifies the site (live, redirected to another domain, behind a
bot challenge, blocked by an ISP/Komdigi block page, parked, down) and keeps a
text snapshot that the AI assistant and the evidence record can use.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import asdict, dataclass, field
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

from app.config import APP_VERSION, Settings
from app.models.common import now
from app.models.enums import SiteStatus
from app.services.url_normalizer import base_domain, validate_url

MAX_BYTES = 1_500_000
MAX_REDIRECTS = 5
EXCERPT_CHARS = 4000
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    f"Chrome/131.0 Safari/537.36 IWIT/{APP_VERSION}"
)

# Block pages served by Indonesian ISPs / Komdigi (TrustPositif) for blocked sites.
BLOCK_HOST_MARKERS = (
    "internetpositif",
    "trustpositif",
    "internet-positif",
    "lamanlabuh",
    "aduankonten",
    "internetbaik",
    "blockpage",
    "uzone.id/blocked",
    "mercusuar",
)
BLOCK_TEXT_MARKERS = (
    "internet positif",
    "internetpositif",
    "trustpositif",
    "trust positif",
    "situs ini diblokir",
    "situs yang anda kunjungi diblokir",
    "konten negatif",
    "diblokir oleh",
    "lamanlabuh",
    "aduankonten",
    "akses ke situs ini ditutup",
    "this site is blocked",
    "website ini diblokir",
)
PARKED_MARKERS = (
    "domain is for sale",
    "this domain may be for sale",
    "buy this domain",
    "domain for sale",
    "this domain is parked",
    "parked free",
    "parkingcrew",
    "sedoparking",
    "sedo.com",
    "dan.com",
    "afternic",
    "hugedomains",
    "domain parking",
    "domain ini dijual",
    "is available for purchase",
    "parked domain",
    "this web page is parked",
    "domain is managed by",
    "domain has expired",
    "domain expired",
    "domain name has expired",
    "this domain is expired",
    "expired domain",
    "renew this domain",
    "renewal of this domain",
    "domain telah kedaluwarsa",
    "domain sudah kadaluarsa",
    "masa aktif domain",
    "срок регистрации домена",
    "срок действия домена",
    "домен припаркован",
    "future home of something quite cool",
    "bodis.com",
    "above.com",
    "parklogic",
    "domain registered at",
    "registered with namecheap",
)
CHALLENGE_MARKERS = (
    "just a moment...",
    "attention required! | cloudflare",
    "checking your browser",
    "ddos-guard",
    "cf-browser-verification",
    "enable javascript and cookies to continue",
)

# Indicative keywords per category (lower case, matched on word boundaries).
# Only a hint for triage: the AI and the human reviewer make the judgement.
CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Judi Online": (
        "slot", "gacor", "togel", "toto", "casino", "kasino", "maxwin", "scatter", "rtp", "jackpot",
        "bandar", "taruhan", "sbobet", "sportsbook", "poker", "baccarat", "roulette", "pragmatic",
        "judi", "deposit pulsa", "bonus new member", "link alternatif", "situs slot", "slot online",
        "freebet", "parlay", "mix parlay", "live casino", "agen bola", "zeus", "mahjong ways",
    ),
    "Pinjol Ilegal": (
        "pinjol", "pinjaman online", "pinjaman cepat", "dana cepat", "langsung cair", "tanpa jaminan",
        "tanpa bi checking", "pinjaman tanpa ktp", "cair dalam", "limit pinjaman", "bunga rendah",
        "tenor", "ajukan pinjaman",
    ),
    "Phishing/Penipuan": (
        "verifikasi akun", "klaim hadiah", "undian", "pemenang", "kode otp", "masukkan pin",
        "blokir rekening", "akun anda diblokir", "update data", "kata sandi", "login", "hadiah",
        "bansos", "bpjs", "kurir", "paket anda", "tarif transfer",
    ),
    "Investasi Bodong": (
        "investasi", "profit harian", "robot trading", "binary option", "passive income",
        "return investasi", "keuntungan pasti", "mining", "deposit minimal", "member get member",
        "arisan online",
    ),
    "Pornografi": ("bokep", "porn", "xxx", "jav", "ngentot", "colmek", "video dewasa", "sex"),
}
# A category counts only with at least this many distinct indicators: one "login" is not phishing.
MIN_DISTINCT_HITS = 2

_KEYWORD_RES = {
    category: [(word, re.compile(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])")) for word in words]
    for category, words in CATEGORY_KEYWORDS.items()
}

# Host names and URLs inside the page text ("Welcome to slot-gacor.example") must not count as
# content signals: crt.sh keywords and hostname echoes would otherwise confirm themselves.
_HOSTNAME_RE = re.compile(
    r"(?<![a-z0-9-])(?:https?://)?(?:[a-z0-9-]{1,63}\.){1,10}[a-z]{2,24}(?![a-z0-9-])(?:/[^\s]{0,300})?",
    re.IGNORECASE,
)

_JS_REDIRECT_RE = re.compile(
    r"""(?:window\.|document\.|top\.|self\.)?location(?:\.href)?\s*=\s*["']([^"']{4,500})["']""",
    re.IGNORECASE,
)
_META_REFRESH_URL_RE = re.compile(r"url\s*=\s*['\"]?([^'\";]+)", re.IGNORECASE)


class UnsafeTargetError(Exception):
    """The host resolves to a private/reserved address (or does not resolve)."""


@dataclass(slots=True)
class SiteSnapshot:
    requested_url: str
    status: SiteStatus
    checked_at: datetime
    final_url: str = ""
    http_status: int | None = None
    title: str = ""
    description: str = ""
    text_excerpt: str = ""
    redirect_chain: list[str] = field(default_factory=list)
    js_redirect: str = ""
    outbound_domains: list[str] = field(default_factory=list)
    keyword_hits: dict[str, list[str]] = field(default_factory=dict)
    body_hits: dict[str, list[str]] = field(default_factory=dict)  # page body only, host names removed, all words
    likely_category: str = ""
    content_type: str = ""
    bytes_read: int = 0
    raw_sha256: str = ""  # archived raw body (data/raw/<sha256>.*); quotes must come from it
    note: str = ""
    error: str = ""

    def to_json(self) -> dict:
        data = asdict(self)
        data["status"] = self.status.value
        data["checked_at"] = self.checked_at.isoformat()
        return data

    @classmethod
    def from_json(cls, data: dict) -> SiteSnapshot:
        values = dict(data)
        values["status"] = SiteStatus(values["status"])
        values["checked_at"] = datetime.fromisoformat(values["checked_at"])
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in values.items() if k in known})

    def as_text(self) -> str:
        """Plain-text capture used as the evidence file."""
        lines = [
            "IWIT passive site check (one GET request; nothing submitted)",
            f"Checked at:     {self.checked_at.isoformat()}",
            f"Requested URL:  {self.requested_url}",
            f"Final URL:      {self.final_url or '-'}",
            f"Result:         {self.status.value}" + (f" ({self.note})" if self.note else ""),
            f"HTTP status:    {self.http_status if self.http_status is not None else '-'}",
            f"Content type:   {self.content_type or '-'}",
            f"Title:          {self.title or '-'}",
            f"Description:    {self.description or '-'}",
        ]
        if self.redirect_chain:
            lines.append("Redirect chain: " + " -> ".join(self.redirect_chain))
        if self.js_redirect:
            lines.append(f"Script redirect target (not followed): {self.js_redirect}")
        if self.raw_sha256:
            lines.append(f"Raw response:   sha256 {self.raw_sha256} ({self.bytes_read} bytes, archived in data/raw/)")
        if self.keyword_hits:
            lines.append("Keyword hits:")
            lines.extend(f"  {cat}: {', '.join(words)}" for cat, words in self.keyword_hits.items())
        if self.outbound_domains:
            lines.append("Linked domains: " + ", ".join(self.outbound_domains))
        if self.error:
            lines.append(f"Error: {self.error}")
        lines += ["", "--- Visible text (excerpt) ---", self.text_excerpt or "(none)"]
        return "\n".join(lines) + "\n"


# --------------------------------------------------------------- HTML parsing

class _PageParser(HTMLParser):
    _SKIP = {"script", "style", "noscript", "svg", "template", "head"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.og_title = ""
        self._title: list[str] = []
        self.description = ""
        self.refresh = ""
        self.links: list[str] = []
        self._text: list[str] = []
        self._skip_depth = 0
        self._in_title = False
        self._scripts: list[str] = []
        self._in_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = (values.get("name") or values.get("property") or "").lower()
            if name in ("description", "og:description") and not self.description:
                self.description = values.get("content", "").strip()
            elif name == "og:title" and not self.og_title:
                self.og_title = values.get("content", "").strip()
            if values.get("http-equiv", "").lower() == "refresh":
                match = _META_REFRESH_URL_RE.search(values.get("content", ""))
                if match:
                    self.refresh = match.group(1).strip()
        elif tag == "a" and values.get("href"):
            self.links.append(values["href"])
        if tag == "script":
            self._in_script = True
        if tag in self._SKIP and tag != "head":
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        if tag == "script":
            self._in_script = False
        if tag in self._SKIP and tag != "head" and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title.append(data)
            return
        if self._in_script:
            self._scripts.append(data[:20000])
            return
        if self._skip_depth:
            return
        text = data.strip()
        if text:
            self._text.append(text)

    @property
    def title(self) -> str:
        title = re.sub(r"\s+", " ", "".join(self._title)).strip()
        return title or self.og_title

    @property
    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self._text)).strip()

    @property
    def script_text(self) -> str:
        return "\n".join(self._scripts)


def keyword_hits(text: str, min_distinct: int = MIN_DISTINCT_HITS) -> dict[str, list[str]]:
    """Distinct indicator words per category; categories with fewer than ``min_distinct`` are dropped."""
    lowered = text.lower()
    hits: dict[str, list[str]] = {}
    for category, patterns in _KEYWORD_RES.items():
        found = [word for word, pattern in patterns if pattern.search(lowered)]
        if found and len(found) >= min_distinct:
            hits[category] = found
    return hits


def strip_hostnames(text: str) -> str:
    return _HOSTNAME_RE.sub(" ", text)


def signal_words(snapshot: SiteSnapshot, category: str = "Judi Online") -> list[str]:
    """Indicator words of ``category`` found in the page body (not the title, not host names).

    Unknown or empty categories fall back to gambling, the competition's main target.
    """
    key = category if category in CATEGORY_KEYWORDS else "Judi Online"
    return list(snapshot.body_hits.get(key, []))


def likely_category(hits: dict[str, list[str]]) -> str:
    """Category with the most distinct hits, when the signal is not trivial."""
    if not hits:
        return ""
    category, words = max(hits.items(), key=lambda item: len(item[1]))
    return category if len(words) >= 3 else ""


# ------------------------------------------------------------------- network

def _resolve(host: str) -> list[str]:
    """IP addresses for ``host`` (module-level so tests can replace it)."""
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return sorted({info[4][0] for info in infos})


def ensure_public_host(host: str) -> None:
    try:
        addresses = _resolve(host)
    except (socket.gaierror, UnicodeError, OSError) as exc:
        raise UnsafeTargetError(f"Host '{host}' does not resolve (DNS: {exc}).") from exc
    if not addresses:
        raise UnsafeTargetError(f"Host '{host}' does not resolve.")
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
        if not ip.is_global or ip.is_multicast:
            raise UnsafeTargetError(f"Host '{host}' resolves to a non-public address ({address}); not checked.")


def http_client(settings: Settings) -> httpx.Client:
    """HTTP client for site checks (module-level so tests can inject a mock transport)."""
    return httpx.Client(
        follow_redirects=False,
        timeout=httpx.Timeout(settings.site_check_timeout_seconds, connect=min(10.0, settings.site_check_timeout_seconds)),
        verify=False,  # read-only visit; many suspect sites have broken certificates
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
            "Accept-Language": "id-ID,id;q=0.9,en;q=0.6",
        },
    )


def _safe_hop(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeTargetError(f"Redirect to unsupported scheme '{parts.scheme}' not followed.")
    if parts.username or parts.password:
        raise UnsafeTargetError("Redirect with credentials not followed.")
    if parts.port not in (None, 80, 443):
        raise UnsafeTargetError(f"Redirect to port {parts.port} not followed.")
    host = (parts.hostname or "").lower()
    if not host:
        raise UnsafeTargetError("Redirect without host not followed.")
    ensure_public_host(host)
    return host


def _read_limited(response: httpx.Response) -> bytes:
    chunks: list[bytes] = []
    size = 0
    for chunk in response.iter_bytes():
        chunks.append(chunk)
        size += len(chunk)
        if size >= MAX_BYTES:
            break
    return b"".join(chunks)[:MAX_BYTES]


def _decode(body: bytes, response: httpx.Response) -> str:
    encoding = response.charset_encoding
    if not encoding:
        match = re.search(rb"""<meta[^>]+charset=["']?([A-Za-z0-9_\-]+)""", body[:4096], re.IGNORECASE)
        encoding = match.group(1).decode("ascii", "ignore") if match else "utf-8"
    try:
        return body.decode(encoding, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def check_site(normalized_url: str, settings: Settings, client: httpx.Client | None = None) -> SiteSnapshot:
    """Check one normalized competition URL (``host[/path]``). Never raises for network problems."""
    checked = validate_url(normalized_url)
    if not checked.valid or not checked.normalized:
        return SiteSnapshot(normalized_url, SiteStatus.ERROR, now(), error=checked.error_message or "Invalid URL.")
    target = checked.normalized
    own_client = client is None
    client = client or http_client(settings)
    try:
        errors: list[str] = []
        for scheme in ("https", "http"):
            start = f"{scheme}://{target}"
            try:
                snapshot, body, headers = _fetch(start, target, client)
            except UnsafeTargetError as exc:
                return SiteSnapshot(start, SiteStatus.DOWN, now(), error=str(exc), note="not resolved / not public")
            except (httpx.TransportError, httpx.InvalidURL) as exc:
                errors.append(f"{scheme}: {type(exc).__name__}: {exc}".strip())
                continue
            _archive(settings, snapshot, body, headers)
            return snapshot
        return SiteSnapshot(f"https://{target}", SiteStatus.DOWN, now(), error="; ".join(errors)[:1000], note="no response")
    finally:
        if own_client:
            client.close()


def _archive(settings: Settings, snapshot: SiteSnapshot, body: bytes, headers: dict[str, str]) -> None:
    """Keep the exact bytes received (T1.4). A failing disk never fails the check itself."""
    from app.services import raw_archive  # local import: raw_archive imports settings helpers only

    if not body:
        return
    try:
        ref = raw_archive.store(
            settings, url=snapshot.requested_url, final_url=snapshot.final_url, http_status=snapshot.http_status,
            headers=headers, body=body, fetched_at=snapshot.checked_at,
        )
    except Exception:  # noqa: BLE001 - archive is best effort
        return
    snapshot.raw_sha256 = ref.sha256


def _fetch(start: str, target: str, client: httpx.Client) -> tuple[SiteSnapshot, bytes, dict[str, str]]:
    """Final snapshot plus the raw body and headers of the last response."""
    url = start
    chain: list[str] = []
    meta_followed = False
    while True:
        _safe_hop(url)
        chain.append(url)
        request = client.build_request("GET", url)
        response = client.send(request, stream=True)
        try:
            location = response.headers.get("location")
            if response.is_redirect and location:
                if len(chain) > MAX_REDIRECTS:
                    return _snapshot(start, target, chain, response, b"", note="too many redirects")[0], b"", dict(response.headers)
                url = urljoin(url, location.strip())
                continue
            body = _read_limited(response)
        finally:
            response.close()
        snapshot, refresh = _snapshot(start, target, chain, response, body)
        # A <meta refresh> is how many suspect sites hand off to their current
        # mirror; follow it once, like a browser would.
        if refresh and not meta_followed and len(chain) <= MAX_REDIRECTS:
            meta_followed = True
            url = urljoin(url, refresh)
            if urlsplit(url).scheme in ("http", "https") and url not in chain:
                continue
        return snapshot, body, dict(response.headers)


def _snapshot(
    start: str, target: str, chain: list[str], response: httpx.Response, body: bytes, note: str = ""
) -> tuple[SiteSnapshot, str]:
    """Build the result for the final response; also returns a meta-refresh target to follow (or "")."""
    final_url = chain[-1]
    content_type = response.headers.get("content-type", "")
    snap = SiteSnapshot(
        requested_url=start,
        status=SiteStatus.LIVE,
        checked_at=now(),
        final_url=final_url,
        http_status=response.status_code,
        redirect_chain=chain if len(chain) > 1 else [],
        content_type=content_type[:100],
        bytes_read=len(body),
        note=note,
    )
    text = ""
    parser = _PageParser()
    if body and ("html" in content_type.lower() or body.lstrip()[:1] == b"<" or not content_type):
        try:
            parser.feed(_decode(body, response))
            parser.close()
        except Exception:  # malformed markup: keep what was parsed
            pass
        snap.title = parser.title[:300]
        snap.description = parser.description[:500]
        text = parser.text
        js = _JS_REDIRECT_RE.search(parser.script_text)
        if js:
            snap.js_redirect = urljoin(final_url, js.group(1))[:500]
        snap.outbound_domains = _outbound_domains(parser.links, final_url)
    elif body:
        text = _decode(body[:20000], response)
    snap.text_excerpt = re.sub(r"\s+", " ", text)[:EXCERPT_CHARS]

    haystack = " ".join([snap.title, snap.description, text[:50000]]).lower()
    snap.keyword_hits = keyword_hits(haystack)
    # Every word (also single ones): the quality gate applies its own threshold and shows what it saw.
    snap.body_hits = keyword_hits(strip_hostnames(" ".join([snap.description, text[:50000]])), min_distinct=1)
    snap.likely_category = likely_category(snap.keyword_hits)

    final_host = (urlsplit(final_url).hostname or "").lower().removeprefix("www.")
    target_host = target.split("/", 1)[0]
    status = response.status_code
    lowered_url = final_url.lower()
    if any(marker in lowered_url for marker in BLOCK_HOST_MARKERS) or any(m in haystack for m in BLOCK_TEXT_MARKERS):
        snap.status = SiteStatus.BLOCKED
        snap.note = snap.note or "ISP / Komdigi block page"
    elif any(m in haystack for m in CHALLENGE_MARKERS) or (status in (403, 503) and "cloudflare" in response.headers.get("server", "").lower()):
        snap.status = SiteStatus.PROTECTED
        snap.note = snap.note or "bot challenge - open manually to see the content"
    elif any(m in haystack for m in PARKED_MARKERS):
        snap.status = SiteStatus.PARKED
        snap.note = snap.note or "parked / for-sale page"
    elif status >= 500:
        snap.status = SiteStatus.DOWN
        snap.note = snap.note or f"server error {status}"
    elif status >= 400:
        snap.status = SiteStatus.ERROR
        snap.note = snap.note or f"HTTP {status}"
    elif final_host and base_domain(final_host) != base_domain(target_host):
        snap.status = SiteStatus.REDIRECTED
        snap.note = snap.note or f"moved to {final_host}"
    refresh = parser.refresh if snap.status is SiteStatus.LIVE else ""
    return snap, refresh


def _outbound_domains(links: list[str], base_url: str, limit: int = 40) -> list[str]:
    own = base_domain((urlsplit(base_url).hostname or "").lower().removeprefix("www."))
    found: dict[str, None] = {}
    for href in links:
        href = href.strip()
        if not href.lower().startswith(("http://", "https://", "//")):
            continue
        host = (urlsplit(urljoin(base_url, href)).hostname or "").lower().removeprefix("www.")
        if not host or base_domain(host) == own:
            continue
        if validate_url(host).valid:
            found.setdefault(host, None)
        if len(found) >= limit:
            break
    return list(found)
