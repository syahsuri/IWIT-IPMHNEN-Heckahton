"""Passive signal extraction (T1.5): what a page and public services reveal about a site.

Two parts:

* **Page extractors** (pure, offline): run on the archived raw response of the latest site check
  (``raw_archive``) and its headers. Every value keeps its exact source: the raw sha256, the
  character offset and the verbatim ``quote`` (always an exact substring of the raw text, so it
  passes the organizers' quote test).
* **Public lookups** (network, read-only): the favicon the page references (or ``/favicon.ico``,
  a standard public asset) for the Shodan-style mmh3 hash, DNS over HTTPS, RDAP and certificate
  names from crt.sh. Nothing else is requested from the site: no path guessing, no probing.

Results are hints for people: the score estimator (T1.8) decides what can be claimed, and SEMI items
(payments, legal inconsistencies) always need a human to confirm.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import threading
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from app.config import Settings
from app.models.common import now
from app.services import raw_archive, site_check_service
from app.services.discovery_service import COMMON_PLATFORMS, SHORTENERS
from app.services.errors import BusinessRuleError, StorageError
from app.services.mmh3_pure import favicon_hash
from app.services.url_normalizer import base_domain
from app.utils.atomic import atomic_write_bytes

MAX_PER_KIND = 30
MAX_QUOTE = 300
FAVICON_MAX_BYTES = 300_000
FAVICON_MAX_REDIRECTS = 3

_file_lock = threading.Lock()


@dataclass(slots=True)
class Signal:
    kind: str  # e.g. ga4, gtm, adsense, meta_pixel, bank, ewallet, qris_nmid, va, license, app, ...
    value: str
    quote: str = ""  # verbatim substring of the raw response ("" for header / lookup signals)
    offset: int | None = None
    source: str = ""  # raw:<sha256> | header:<name> | dns | rdap | crt.sh | favicon
    note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


# ------------------------------------------------------------------ patterns

_TRACKERS: list[tuple[str, re.Pattern[str]]] = [
    ("ga4", re.compile(r"\bG-[A-Z0-9]{6,12}\b")),
    ("ua", re.compile(r"\bUA-\d{4,10}-\d{1,4}\b")),
    ("gtm", re.compile(r"\bGTM-[A-Z0-9]{4,9}\b")),
    ("adsense", re.compile(r"\bca-pub-\d{10,20}\b")),
    ("meta_pixel", re.compile(r"""fbq\(\s*['"]init['"]\s*,\s*['"](\d{8,20})['"]""")),
    ("tiktok_pixel", re.compile(r"""ttq\.load\(\s*['"]([A-Z0-9]{10,30})['"]""")),
    ("yandex_metrika", re.compile(r"""\bym\(\s*(\d{6,10})\s*,\s*['"]init['"]""")),
    ("histats", re.compile(r"""Histats\.start['"]?\s*,\s*['"]\d+,(\d{5,9}),""")),
    ("statcounter", re.compile(r"""sc_project\s*=\s*(\d{5,10})""")),
]
_AFFILIATE_RE = re.compile(r"""[?&](ref|reff|aff|affid|affiliate|referral|refcode|kode|kodereferral|btag)=([A-Za-z0-9_\-]{2,40})""", re.IGNORECASE)
_SPONSORED_RE = re.compile(r"""<a\b[^>]*\brel=["'][^"']*\bsponsored\b[^"']*["'][^>]*>""", re.IGNORECASE)
_ADS: list[tuple[str, re.Pattern[str]]] = [
    ("google_adsense", re.compile(r"adsbygoogle|pagead2\.googlesyndication\.com", re.IGNORECASE)),
    ("google_ads", re.compile(r"googleadservices\.com|doubleclick\.net|gtag\(\s*['\"]config['\"]\s*,\s*['\"]AW-\d+", re.IGNORECASE)),
    ("meta_ads", re.compile(r"connect\.facebook\.net/[^\"']*/fbevents\.js", re.IGNORECASE)),
    ("popads", re.compile(r"popads\.net|popcash\.net", re.IGNORECASE)),
    ("propellerads", re.compile(r"propellerads|propu\.sh", re.IGNORECASE)),
    ("adsterra", re.compile(r"adsterra|highperformanceformat\.com", re.IGNORECASE)),
    ("exoclick", re.compile(r"exoclick\.com|exosrv\.com", re.IGNORECASE)),
    ("juicyads", re.compile(r"juicyads\.com", re.IGNORECASE)),
]
_LEGAL: list[tuple[str, re.Pattern[str]]] = [
    ("PAGCOR", re.compile(r"\bPAGCOR\b", re.IGNORECASE)),
    ("Curacao", re.compile(r"Cura[cç]ao(?:\s+e-?Gaming)?|Gaming\s+Curacao|Antillephone", re.IGNORECASE)),
    ("MGA", re.compile(r"Malta\s+Gaming\s+Authority|\bMGA/[A-Z0-9/]+", re.IGNORECASE)),
    ("UKGC", re.compile(r"UK\s+Gambling\s+Commission", re.IGNORECASE)),
    ("Isle of Man", re.compile(r"Isle\s+of\s+Man\s+Gambling", re.IGNORECASE)),
    ("First Cagayan", re.compile(r"First\s+Cagayan", re.IGNORECASE)),
    ("BMM Testlabs", re.compile(r"BMM\s*Test\s*labs", re.IGNORECASE)),
    ("iTech Labs", re.compile(r"iTech\s*Labs", re.IGNORECASE)),
    ("GLI", re.compile(r"Gaming\s+Laboratories\s+International|\bGLI\b")),
    ("Certified RNG", re.compile(r"Certified\s+RNG|RNG\s+Certified", re.IGNORECASE)),
    ("18+", re.compile(r"(?<![\w+])18\s?\+(?![\w])|\b18\s+tahun\s+ke\s+atas\b|\bdewasa\s+18\b", re.IGNORECASE)),
    ("licence claim", re.compile(r"licen[cs]ed\s+(?:and\s+regulated\s+)?by|berlisensi\s+resmi|lisensi\s+resmi|resmi\s+berlisensi", re.IGNORECASE)),
]
_CONTACT_HREF_RE = re.compile(r"""href=["']([^"']{1,300})["']""", re.IGNORECASE)
_CONTACT_KINDS: list[tuple[str, re.Pattern[str]]] = [
    ("whatsapp", re.compile(r"(?:wa\.me|api\.whatsapp\.com/send\?phone=|whatsapp\.com/send/?\?phone=)/?(\+?\d{8,15})", re.IGNORECASE)),
    ("telegram", re.compile(r"(?:t\.me|telegram\.me)/([A-Za-z0-9_]{4,40})", re.IGNORECASE)),
    ("livechat", re.compile(r"(lc\.chat/[\w/]+|livechatinc\.com|tawk\.to/[\w/]+|direct\.lc\.chat/\d+)", re.IGNORECASE)),
    ("terms", re.compile(r"(?:^|/)(?:terms|tos|syarat|ketentuan|syarat-ketentuan|rules|peraturan)(?:[-_/.?#]|$)", re.IGNORECASE)),
    ("privacy", re.compile(r"(?:^|/)(?:privacy|kebijakan-privasi|privasi)(?:[-_/.?#]|$)", re.IGNORECASE)),
    ("contact_page", re.compile(r"(?:^|/)(?:contact|kontak|hubungi(?:-kami)?)(?:[-_/.?#]|$)", re.IGNORECASE)),
]
_GAP = r"(?:\s|&nbsp;|<[^>]{0,200}>|[:\-|.,/()]){0,40}?"
BANKS = (
    "BCA", "BRI", "BNI", "MANDIRI", "CIMB NIAGA", "CIMB", "DANAMON", "PERMATA", "BSI", "BTN", "OCBC NISP", "OCBC",
    "PANIN", "MAYBANK", "BANK JAGO", "JAGO", "SEABANK", "BJB", "BANK MEGA", "SINARMAS", "BANK JATIM", "BTPN", "JENIUS",
    "BANK NEO", "ALLO BANK", "MUAMALAT", "BPD",
)
EWALLETS = ("DANA", "OVO", "GOPAY", "GO-PAY", "SHOPEEPAY", "LINKAJA", "LINK AJA", "SAKUKU", "ISAKU", "DOKU", "JENIUS PAY")
_OWNER = (
    r"(?:" + _GAP + r"(?:a\.?\s?n\.?|atas\s+nama|nama)\s*:?\s*(?:<[^>]{0,200}>\s*)*"
    r"((?-i:[A-Z][A-Za-z.']{1,20}(?: [A-Z][A-Za-z.']{0,20}){0,4})))?"
)
_BANK_RE = re.compile(
    r"\b(" + "|".join(re.escape(b) for b in BANKS) + r")\b" + _GAP + r"(?:no\.?\s*rek(?:ening)?\.?\s*:?\s*)?(\d[\d \-]{6,22}\d)" + _OWNER,
    re.IGNORECASE,
)
_EWALLET_RE = re.compile(
    r"\b(" + "|".join(re.escape(e) for e in EWALLETS) + r")\b" + _GAP + r"((?:\+?62|0)8\d[\d \-]{6,13}\d)" + _OWNER,
    re.IGNORECASE,
)
_NMID_RE = re.compile(r"\bID\d{13}\b")
_QRIS_RE = re.compile(r"\bQRIS\b", re.IGNORECASE)
_VA_RE = re.compile(r"(?:virtual\s+account|\bVA\b)" + _GAP + r"(\d[\d \-]{8,22}\d)", re.IGNORECASE)
_PHONE_RE = re.compile(r"0?8\d{8,11}")
_LINK_ALT_TEXT_RE = re.compile(r"link\s+alternatif|alternatif\s+link|link\s+alternative|link\s+login\s+alternatif|mirror\s+link|link\s+mirror", re.IGNORECASE)
_PLAY_RE = re.compile(r"play\.google\.com/store/apps/details\?id=([A-Za-z0-9_.]{3,150})", re.IGNORECASE)
_APK_RE = re.compile(r"""(?:href|src)=["']([^"']{1,300}\.apk)(?:[?#][^"']*)?["']""", re.IGNORECASE)
_APPSTORE_RE = re.compile(r"apps\.apple\.com/[a-z/]*app/[^\"'\s]*?id(\d{6,12})", re.IGNORECASE)
_GENERATOR_RE = re.compile(r"""<meta[^>]+name=["']generator["'][^>]+content=["']([^"']{1,120})["']""", re.IGNORECASE)
_FRAMEWORK_MARKERS: list[tuple[str, re.Pattern[str]]] = [
    ("WordPress", re.compile(r"/wp-content/|/wp-includes/", re.IGNORECASE)),
    ("Next.js", re.compile(r"/_next/static/|__NEXT_DATA__")),
    ("Nuxt", re.compile(r"__NUXT__|/_nuxt/")),
    ("Angular", re.compile(r"\bng-version=")),
    ("Vue", re.compile(r"\bdata-v-[0-9a-f]{8}\b")),
    ("Laravel Livewire", re.compile(r"livewire", re.IGNORECASE)),
    ("Bootstrap", re.compile(r"bootstrap(?:\.min)?\.(?:css|js)", re.IGNORECASE)),
    ("jQuery", re.compile(r"jquery(?:[.-]\d[\d.]*)?(?:\.min)?\.js", re.IGNORECASE)),
]
_COOKIE_FRAMEWORKS = {"phpsessid": "PHP", "laravel_session": "Laravel", "xsrf-token": "Laravel", "ci_session": "CodeIgniter",
                      "wordpress_": "WordPress", "asp.net_sessionid": "ASP.NET", "jsessionid": "Java", "connect.sid": "Express"}


def _quote(text: str, start: int, end: int) -> str:
    return text[start : min(end, start + MAX_QUOTE)]


def _add(out: list[Signal], signal: Signal, seen: set[tuple[str, str]]) -> None:
    key = (signal.kind, signal.value)
    if key in seen or len(out) >= MAX_PER_KIND * 4:
        return
    seen.add(key)
    out.append(signal)


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


# ------------------------------------------------------------- page extractors

class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []  # (href, rel)
        self.icons: list[str] = []
        self.scripts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {k.lower(): (v or "") for k, v in attrs}
        if tag == "a" and values.get("href"):
            self.links.append((values["href"].strip(), values.get("rel", "").lower()))
        elif tag == "link" and "icon" in values.get("rel", "").lower() and values.get("href"):
            self.icons.append(values["href"].strip())
        elif tag == "script" and values.get("src"):
            self.scripts.append(values["src"].strip())


def _parse_links(html: str) -> _Links:
    parser = _Links()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # malformed markup: keep what was parsed
        pass
    return parser


def extract_trackers(text: str, source: str) -> list[Signal]:
    out: list[Signal] = []
    seen: set[tuple[str, str]] = set()
    for kind, pattern in _TRACKERS:
        for m in pattern.finditer(text):
            value = m.group(1) if m.groups() else m.group(0)
            _add(out, Signal(kind, value, _quote(text, m.start(), m.end()), m.start(), source), seen)
    for m in _AFFILIATE_RE.finditer(text):
        _add(out, Signal("affiliate_param", f"{m.group(1).lower()}={m.group(2)}", _quote(text, m.start(), m.end()), m.start(), source), seen)
    for m in _SPONSORED_RE.finditer(text):
        _add(out, Signal("sponsored_link", "rel=sponsored", _quote(text, m.start(), m.end()), m.start(), source), seen)
    return out


def extract_ads(text: str, source: str) -> list[Signal]:
    out: list[Signal] = []
    seen: set[tuple[str, str]] = set()
    for kind, pattern in _ADS:
        m = pattern.search(text)
        if m:
            _add(out, Signal(kind, m.group(0), _quote(text, m.start(), m.end()), m.start(), source), seen)
    return out


def extract_legal(text: str, source: str) -> list[Signal]:
    out: list[Signal] = []
    seen: set[tuple[str, str]] = set()
    for label, pattern in _LEGAL:
        m = pattern.search(text)
        if m:
            _add(out, Signal("legal_claim", label, _quote(text, max(0, m.start() - 60), m.end() + 60), max(0, m.start() - 60), source), seen)
    return out


def extract_contacts(text: str, source: str) -> list[Signal]:
    out: list[Signal] = []
    seen: set[tuple[str, str]] = set()
    for m in _CONTACT_HREF_RE.finditer(text):
        href = m.group(1)
        for kind, pattern in _CONTACT_KINDS:
            found = pattern.search(href)
            if found:
                value = found.group(1) if found.groups() else href
                _add(out, Signal(kind, value[:200], _quote(text, m.start(1), m.end(1)), m.start(1), source), seen)
                break
    return out


def _va_phone_warning(digits: str) -> str:
    for prefix_len in (3, 4, 5):
        rest = digits[prefix_len:]
        if _PHONE_RE.fullmatch(rest):
            return (
                f"VA {digits[:prefix_len]} + {rest} looks like a top-up prefix plus a phone number (e-wallet top-up "
                "to a personal account, e.g. DANA's BCA prefix 3901), not a payment-gateway VA: verify before claiming PAY_VA."
            )
    return ""


def extract_payments(text: str, source: str) -> tuple[list[Signal], list[str]]:
    out: list[Signal] = []
    warnings: list[str] = []
    seen: set[tuple[str, str]] = set()
    for m in _BANK_RE.finditer(text):
        number = _digits(m.group(2))
        if not 8 <= len(number) <= 18:
            continue
        owner = (m.group(3) or "").strip()
        value = f"{m.group(1).upper()} {number}" + (f" a.n. {owner}" if owner else "")
        signal = Signal("bank_account", value, _quote(text, m.start(), m.end()), m.start(), source,
                        extra={"bank": m.group(1).upper(), "number": number, "owner": owner})
        if _PHONE_RE.fullmatch(number):
            signal.note = "the account number looks like a phone number"
        _add(out, signal, seen)
    for m in _EWALLET_RE.finditer(text):
        number = _digits(m.group(2))
        owner = (m.group(3) or "").strip()
        value = f"{m.group(1).upper()} {number}" + (f" a.n. {owner}" if owner else "")
        _add(out, Signal("ewallet", value, _quote(text, m.start(), m.end()), m.start(), source,
                         extra={"wallet": m.group(1).upper(), "number": number, "owner": owner}), seen)
    for m in _NMID_RE.finditer(text):
        _add(out, Signal("qris_nmid", m.group(0), _quote(text, m.start(), m.end()), m.start(), source), seen)
    qris = _QRIS_RE.search(text)
    if qris:
        _add(out, Signal("qris_mentioned", "QRIS", _quote(text, max(0, qris.start() - 40), qris.end() + 40), max(0, qris.start() - 40), source), seen)
    for m in _VA_RE.finditer(text):
        digits = _digits(m.group(1))
        if not 10 <= len(digits) <= 20:
            continue
        warning = _va_phone_warning(digits)
        signal = Signal("virtual_account", digits, _quote(text, m.start(), m.end()), m.start(), source, note=warning,
                        extra={"prefix": digits[:4]})
        _add(out, signal, seen)
        if warning and warning not in warnings:
            warnings.append(warning)
    return out, warnings


def _external_domains(links: list[tuple[str, str]], base_url: str) -> list[str]:
    own = base_domain((urlsplit(base_url).hostname or "").lower().removeprefix("www."))
    found: dict[str, None] = {}
    for href, _rel in links:
        if not href.lower().startswith(("http://", "https://", "//")):
            continue
        host = (urlsplit(urljoin(base_url, href)).hostname or "").lower().removeprefix("www.")
        if not host or "." not in host:
            continue
        base = base_domain(host)
        if base == own or base in COMMON_PLATFORMS or host in COMMON_PLATFORMS or base in SHORTENERS or host in SHORTENERS:
            continue
        found.setdefault(host, None)
    return list(found)


def extract_link_alt(text: str, links: list[tuple[str, str]], base_url: str, source: str) -> dict[str, Any]:
    """A "link alternatif" page: the wording plus >=2 mirror domains linked (handbook LINK_ALT)."""
    m = _LINK_ALT_TEXT_RE.search(text)
    domains = _external_domains(links, base_url)
    bases = list(dict.fromkeys(base_domain(d) for d in domains))
    detected = bool(m) and len(bases) >= 2
    return {
        "detected": detected,
        "wording": bool(m),
        "quote": _quote(text, m.start(), m.end()) if m else "",
        "offset": m.start() if m else None,
        "source": source,
        "mirror_domains": domains[:MAX_PER_KIND],
    }


def extract_apps(text: str, base_url: str, source: str) -> list[Signal]:
    out: list[Signal] = []
    seen: set[tuple[str, str]] = set()
    for m in _PLAY_RE.finditer(text):
        _add(out, Signal("play_store", m.group(1), _quote(text, m.start(), m.end()), m.start(), source), seen)
    for m in _APPSTORE_RE.finditer(text):
        _add(out, Signal("app_store", m.group(1), _quote(text, m.start(), m.end()), m.start(), source), seen)
    for m in _APK_RE.finditer(text):
        url = urljoin(base_url, m.group(1))
        _add(out, Signal("apk_link", url[:300], _quote(text, m.start(1), m.end(1)), m.start(1), source), seen)
    return out


def extract_fingerprint(text: str, headers: dict[str, str], scripts: list[str], base_url: str) -> dict[str, Any]:
    h = {k.lower(): v for k, v in headers.items()}
    server = h.get("server", "")
    cdn: list[str] = []
    checks = [
        ("Cloudflare", "cf-ray" in h or "cloudflare" in server.lower()),
        ("Amazon CloudFront", "x-amz-cf-id" in h or "cloudfront" in h.get("via", "").lower()),
        ("Akamai", any(k.startswith("x-akamai") for k in h) or "akamai" in server.lower()),
        ("Fastly", "x-fastly-request-id" in h or "fastly" in h.get("x-served-by", "").lower()),
        ("Vercel", "x-vercel-id" in h),
        ("Netlify", "x-nf-request-id" in h),
        ("DDoS-Guard", "ddos-guard" in server.lower()),
        ("Sucuri", "x-sucuri-id" in h),
        ("BunnyCDN", "bunnycdn" in server.lower()),
        ("Google Cloud", "gws" == server.lower() or "google frontend" in server.lower()),
        ("LiteSpeed", "litespeed" in server.lower() or "x-litespeed-cache" in h),
    ]
    cdn = [name for name, hit in checks if hit]
    frameworks: list[str] = []
    for name, pattern in _FRAMEWORK_MARKERS:
        if pattern.search(text):
            frameworks.append(name)
    cookies = h.get("set-cookie", "").lower()
    for marker, name in _COOKIE_FRAMEWORKS.items():
        if marker in cookies and name not in frameworks:
            frameworks.append(name)
    generator = _GENERATOR_RE.search(text)
    own = base_domain((urlsplit(base_url).hostname or "").lower().removeprefix("www."))
    asset_hosts: dict[str, None] = {}
    for src in scripts:
        host = (urlsplit(urljoin(base_url, src)).hostname or "").lower()
        if host and base_domain(host) != own:
            asset_hosts.setdefault(host, None)
    headers_kept = {k: h[k] for k in ("server", "x-powered-by", "via", "cf-ray", "x-cache", "x-served-by", "x-vercel-id") if k in h}
    return {
        "server": server[:120],
        "powered_by": h.get("x-powered-by", "")[:120],
        "cdn": cdn,
        "frameworks": frameworks,
        "generator": generator.group(1) if generator else "",
        "generator_quote": generator.group(0)[:MAX_QUOTE] if generator else "",
        "script_hosts": list(asset_hosts)[:MAX_PER_KIND],
        "headers": headers_kept,
    }


def extract_page(text: str, headers: dict[str, str], final_url: str, sha256: str, redirect_chain: list[str] | None = None,
                 js_redirect: str = "") -> dict[str, Any]:
    """All page-level signals from one archived response."""
    source = f"raw:{sha256}"
    links = _parse_links(text)
    payments, warnings = extract_payments(text, source)
    chain = list(redirect_chain or [])
    if js_redirect:
        chain.append(js_redirect)
    return {
        "raw_sha256": sha256,
        "final_url": final_url,
        "trackers": [asdict(s) for s in extract_trackers(text, source)],
        "ads": [asdict(s) for s in extract_ads(text, source)],
        "legal": [asdict(s) for s in extract_legal(text, source)],
        "contacts": [asdict(s) for s in extract_contacts(text, source)],
        "payments": [asdict(s) for s in payments],
        "apps": [asdict(s) for s in extract_apps(text, final_url, source)],
        "link_alt": extract_link_alt(text, links.links, final_url, source),
        "redirect_chain": chain[:6],
        "fingerprint": extract_fingerprint(text, headers, links.scripts, final_url),
        "icon_hrefs": links.icons[:5],
        "warnings": warnings,
    }


def item_hints(page: dict[str, Any], lookups: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Which item codes the evidence may support (hints only; the score estimator and people decide)."""
    lookups = lookups or {}
    hints: list[dict[str, str]] = []

    def hint(code: str, why: str) -> None:
        hints.append({"code": code, "why": why})

    fp = page.get("fingerprint") or {}
    if fp.get("cdn") or fp.get("frameworks") or fp.get("server") or (lookups.get("rdap") or {}).get("registrar"):
        hint("EVID_FINGERPRINT", "hosting/CDN/framework/registrar identified")
    if page.get("link_alt", {}).get("detected"):
        hint("LINK_ALT", f"{len(page['link_alt']['mirror_domains'])} mirror domain(s) linked with link-alternatif wording")
    if page.get("ads"):
        hint("ADS_NETWORK", ", ".join(sorted({a['kind'] for a in page['ads']})))
    tracker_kinds = {t["kind"] for t in page.get("trackers", [])}
    if len(tracker_kinds) >= 2:
        hint("ADS_AUDIT", ", ".join(sorted(tracker_kinds)))
    if page.get("apps"):
        hint("ADS_STORE", ", ".join(a["value"] for a in page["apps"][:3]))
    chain = page.get("redirect_chain") or []
    if len({base_domain((urlsplit(u).hostname or "").lower()) for u in chain if urlsplit(u).hostname}) >= 2:
        hint("ADS_REDIRECT", f"{len(chain)} hop(s) across domains (only counts for an ad click chain)")
    if page.get("legal"):
        hint("LEGAL_CLAIM", ", ".join(s["value"] for s in page["legal"][:5]))
    kinds = {p["kind"] for p in page.get("payments", [])}
    if "bank_account" in kinds:
        hint("PAY_BANK", "bank account shown (SEMI: a person confirms bank, number and name)")
    if "ewallet" in kinds:
        hint("PAY_EWALLET", "e-wallet number shown (SEMI)")
    if "qris_nmid" in kinds:
        hint("PAY_QRIS", "QRIS NMID shown (SEMI)")
    if "virtual_account" in kinds and not page.get("warnings"):
        hint("PAY_VA", "virtual account shown")
    if (lookups.get("favicon") or {}).get("mmh3") is not None or tracker_kinds or (lookups.get("certs") or {}).get("co_domains"):
        hint("KLASTER_SIG1", "cluster signal available (favicon / tracker / certificate); compare across domains")
    return hints


# ------------------------------------------------------------ public lookups

def doh_client(settings: Settings) -> httpx.Client:
    """DNS-over-HTTPS / RDAP client (module-level so tests can inject a mock transport)."""
    return httpx.Client(timeout=httpx.Timeout(20.0, connect=10.0), follow_redirects=True, headers={"User-Agent": "IWIT research tracker"})


def dns_lookup(settings: Settings, name: str, types: tuple[str, ...] = ("A", "AAAA", "NS", "MX")) -> dict[str, list[str]]:
    """Public DNS records via Google's DoH JSON API (no contact with the site)."""
    records: dict[str, list[str]] = {}
    with doh_client(settings) as client:
        for rtype in types:
            response = client.get("https://dns.google/resolve", params={"name": name, "type": rtype})
            response.raise_for_status()
            data = response.json()
            records[rtype] = sorted({str(a.get("data", "")).rstrip(".") for a in data.get("Answer", []) or [] if a.get("data")})
            if data.get("Status") == 3:
                records["status"] = ["NXDOMAIN"]
    return records


def _vcard(entity: dict[str, Any], key: str) -> str:
    for item in (entity.get("vcardArray") or [None, []])[1] or []:
        if isinstance(item, list) and item and item[0] == key and len(item) > 3:
            return str(item[3])
    return ""


def rdap_lookup(settings: Settings, domain: str) -> dict[str, Any]:
    """Registrar, dates, status and abuse contact from RDAP (rdap.org bootstrap)."""
    with doh_client(settings) as client:
        response = client.get(f"https://rdap.org/domain/{domain}")
    if response.status_code == 404:
        return {"found": False}
    response.raise_for_status()
    data = response.json()
    result: dict[str, Any] = {"found": True, "registrar": "", "registrar_iana_id": "", "abuse_email": "", "abuse_phone": "",
                              "events": {}, "status": data.get("status", []),
                              "nameservers": sorted({str(n.get("ldhName", "")).lower() for n in data.get("nameservers", []) if n.get("ldhName")})}
    for event in data.get("events", []):
        if event.get("eventAction") and event.get("eventDate"):
            result["events"][event["eventAction"]] = event["eventDate"]

    def walk(entities: list[dict[str, Any]]) -> None:
        for entity in entities or []:
            roles = entity.get("roles", [])
            if "registrar" in roles and not result["registrar"]:
                result["registrar"] = _vcard(entity, "fn")
                for pid in entity.get("publicIds", []) or []:
                    if "IANA" in str(pid.get("type", "")):
                        result["registrar_iana_id"] = str(pid.get("identifier", ""))
            if "abuse" in roles:
                result["abuse_email"] = result["abuse_email"] or _vcard(entity, "email")
                result["abuse_phone"] = result["abuse_phone"] or _vcard(entity, "tel")
            walk(entity.get("entities", []))

    walk(data.get("entities", []))
    return result


def cert_names(settings: Settings, domain: str) -> dict[str, Any]:
    """Names on certificates issued for ``domain`` (crt.sh) and the other domains sharing them (SAN)."""
    from app.services import discovery_service

    with discovery_service.ct_client(settings) as client:
        response = client.get("https://crt.sh/", params={"q": domain, "output": "json", "deduplicate": "Y"})
    response.raise_for_status()
    try:
        rows = response.json()
    except ValueError:
        rows = []
    names: set[str] = set()
    co_domains: dict[str, set[str]] = {}
    issuers: set[str] = set()
    for row in rows[:2000]:
        cert_names_ = {n.strip().lower().removeprefix("*.") for n in str(row.get("name_value", "")).splitlines() if n.strip()}
        names |= cert_names_
        if row.get("issuer_name"):
            issuers.add(str(row["issuer_name"])[:200])
        bases = {base_domain(n) for n in cert_names_ if "." in n}
        if base_domain(domain) in bases:
            for other in bases - {base_domain(domain)}:
                co_domains.setdefault(other, set()).add(str(row.get("id", "")))
    return {
        "certificates": len(rows),
        "names": sorted(names)[:200],
        "co_domains": {d: sorted(ids)[:10] for d, ids in sorted(co_domains.items())},
        "issuers": sorted(issuers)[:20],
    }


def favicon_lookup(settings: Settings, final_url: str, icon_hrefs: list[str]) -> dict[str, Any]:
    """Fetch the icon the page references (else ``/favicon.ico``) once; mmh3/sha256/md5 of its bytes."""
    url = urljoin(final_url, icon_hrefs[0]) if icon_hrefs else urljoin(final_url, "/favicon.ico")
    if url.lower().startswith("data:"):
        header, _, payload = url.partition(",")
        content = base64.b64decode(payload) if ";base64" in header else payload.encode("utf-8")
        return _favicon_result("inline data: URI", 200, header[5:], content)
    with site_check_service.http_client(settings) as client:
        for _ in range(FAVICON_MAX_REDIRECTS + 1):
            site_check_service._safe_hop(url)  # SSRF guard: public hosts, default ports only
            request = client.build_request("GET", url, headers={"Accept": "image/*,*/*;q=0.5"})
            response = client.send(request, stream=True)
            try:
                location = response.headers.get("location")
                if response.is_redirect and location:
                    url = urljoin(url, location.strip())
                    continue
                chunks: list[bytes] = []
                size = 0
                for chunk in response.iter_bytes():
                    chunks.append(chunk)
                    size += len(chunk)
                    if size > FAVICON_MAX_BYTES:
                        break
                content = b"".join(chunks)[:FAVICON_MAX_BYTES]
                return _favicon_result(url, response.status_code, response.headers.get("content-type", ""), content)
            finally:
                response.close()
    return {"url": url, "http_status": None, "error": "too many redirects"}


def _favicon_result(url: str, status: int, content_type: str, content: bytes) -> dict[str, Any]:
    ok = status == 200 and bool(content) and b"<html" not in content[:512].lower()
    return {
        "url": url,
        "http_status": status,
        "content_type": content_type[:100],
        "size": len(content),
        "mmh3": favicon_hash(content) if ok else None,
        "sha256": hashlib.sha256(content).hexdigest() if ok else "",
        "md5": hashlib.md5(content).hexdigest() if ok else "",  # noqa: S324 - fingerprint, not security
        "shodan_query": f"http.favicon.hash:{favicon_hash(content)}" if ok else "",
    }


# --------------------------------------------------------------- orchestrator

def _path(settings: Settings, candidate_id: str):
    return settings.signals_dir / f"{candidate_id}.json"


def load(settings: Settings, candidate_id: str) -> dict[str, Any] | None:
    try:
        return json.loads(_path(settings, candidate_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(settings: Settings, candidate_id: str, data: dict[str, Any]) -> None:
    with _file_lock:
        try:
            atomic_write_bytes(_path(settings, candidate_id), json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))
        except OSError as exc:
            raise StorageError(f"Could not save signals for {candidate_id}: {exc}") from exc


def collect(
    settings: Settings,
    candidate_id: str,
    normalized_url: str,
    snapshot: site_check_service.SiteSnapshot | None,
    *,
    favicon: bool = True,
    dns: bool = True,
    rdap: bool = True,
    certs: bool = True,
) -> dict[str, Any]:
    """Extract page signals from the latest archived response and run the chosen public lookups."""
    from app.services.url_normalizer import InvalidURLError, seed_domain

    if snapshot is None or not snapshot.raw_sha256:
        raise BusinessRuleError("Run a site check first: signals are read from the archived raw response.", code="no_raw_response")
    text = raw_archive.raw_text(settings, snapshot.raw_sha256)
    meta = raw_archive.meta(settings, snapshot.raw_sha256)
    fetches = meta.get("fetches") or []
    headers = (fetches[-1] if fetches else meta.get("first") or {}).get("headers", {}) or {}
    page = extract_page(text, headers, snapshot.final_url or f"https://{normalized_url}", snapshot.raw_sha256,
                        snapshot.redirect_chain, snapshot.js_redirect)
    try:
        seed = seed_domain(normalized_url)
    except InvalidURLError:
        seed = normalized_url.split("/", 1)[0]
    lookups: dict[str, Any] = {}
    errors: dict[str, str] = {}
    steps = [
        ("favicon", favicon, lambda: favicon_lookup(settings, page["final_url"], page["icon_hrefs"])),
        ("dns", dns, lambda: dns_lookup(settings, seed)),
        ("rdap", rdap, lambda: rdap_lookup(settings, seed)),
        ("certs", certs, lambda: cert_names(settings, seed)),
    ]
    for name, wanted, run in steps:
        if not wanted:
            continue
        try:
            lookups[name] = run()
        except (httpx.HTTPError, ValueError, site_check_service.UnsafeTargetError) as exc:
            errors[name] = f"{type(exc).__name__}: {exc}"[:300]
    data = {
        "candidate_id": candidate_id,
        "seed_domain": seed,
        "collected_at": now().isoformat(),
        "page": page,
        **lookups,
        "errors": errors,
    }
    data["item_hints"] = item_hints(page, lookups)
    save(settings, candidate_id, data)
    return data
