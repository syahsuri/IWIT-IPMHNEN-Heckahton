"""Finding candidates faster, by lawful means only.

* ``extract`` pulls every URL / domain out of pasted text (search-result pages,
  spam SMS or WhatsApp messages, social posts, news articles), undoing common
  obfuscation such as ``slot88[.]com`` or ``slot88 (dot) com``.
* ``ct_search`` looks a keyword up in public Certificate Transparency logs
  (crt.sh): newly issued certificates reveal freshly created mirror domains.
* ``classify`` normalizes each URL with the competition rules and says whether
  it is new to the team, already recorded or submitted, a path/subdomain
  variant of something the team has (risky: may be rejected), a common
  platform or a link shortener.
* ``add_candidates`` records the chosen URLs in one step.

Nothing here opens a candidate website.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

import httpx

from app.config import Settings
from app.models.enums import Priority
from app.schemas.candidates import CandidateSummary
from app.services.activity_service import log_activity
from app.services.csv_storage import Storage
from app.services.errors import AppError, BusinessRuleError
from app.services.url_normalizer import base_domain, url_relation, validate_url

MAX_TEXT_CHARS = 300_000
MAX_RESULTS = 2000

_DEOBFUSCATE = [
    (re.compile(r"\s*(?:\[\s*\.\s*\]|\(\s*\.\s*\)|\{\s*\.\s*\})\s*"), "."),
    (re.compile(r"\s*(?:\[|\(|\{)\s*dot\s*(?:\]|\)|\})\s*", re.IGNORECASE), "."),
    (re.compile(r"\s+dot\s+(?=[a-z]{2,10}\b)", re.IGNORECASE), "."),
    (re.compile(r"\bhxxps?(?=://)", re.IGNORECASE), lambda m: m.group(0).lower().replace("hxxp", "http")),
    (re.compile(r"(?<=[a-z0-9])\s\.\s(?=[a-z0-9])", re.IGNORECASE), "."),
]
_URL_RE = re.compile(r"\bhttps?://[^\s<>\"'`{}|\\^\[\]]+", re.IGNORECASE)
_DOMAIN_RE = re.compile(
    r"(?<![@\w.\-/])((?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,24}|xn--[a-z0-9\-]{1,59}))"
    r"(/[^\s<>\"'`{}|\\^\[\]]*)?",
    re.IGNORECASE,
)
_TRAILING = ".,;:!?)]}'\"»”’>"
# Things that look like domains in text but are file names.
_FILE_SUFFIXES = frozenset(
    {
        "png", "jpg", "jpeg", "gif", "webp", "svg", "ico", "bmp", "js", "css", "html", "htm", "php", "asp",
        "aspx", "jsp", "json", "xml", "csv", "txt", "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "rar",
        "exe", "apk", "mp3", "mp4", "avi", "mkv", "wav", "py", "ts", "tsx", "md", "yml", "yaml", "ini", "log",
        "jar", "dll", "bin", "iso", "dmg", "tmp", "bak",
    }
)
# Big legitimate platforms: never the illegal site itself (a specific page on
# them is reported to the platform, not through this competition).
COMMON_PLATFORMS = frozenset(
    {
        "google.com", "google.co.id", "goo.gl", "g.co", "gstatic.com", "googleusercontent.com", "youtube.com",
        "youtu.be", "facebook.com", "fb.com", "fb.me", "fb.watch", "instagram.com", "threads.net", "twitter.com",
        "x.com", "t.co", "tiktok.com", "linkedin.com", "pinterest.com", "reddit.com", "whatsapp.com", "wa.me",
        "t.me", "telegram.me", "telegram.org", "discord.com", "discord.gg", "line.me", "wikipedia.org",
        "wikimedia.org", "microsoft.com", "live.com", "office.com", "apple.com", "icloud.com", "amazon.com",
        "github.com", "gitlab.com", "cloudflare.com", "bing.com", "duckduckgo.com", "yahoo.com", "gmail.com",
        "shopee.co.id", "tokopedia.com", "lazada.co.id", "bukalapak.com", "blibli.com", "gojek.com", "grab.com",
        "detik.com", "kompas.com", "tribunnews.com", "liputan6.com", "cnnindonesia.com", "tempo.co",
        "cnbcindonesia.com", "kumparan.com", "okezone.com", "suara.com", "antaranews.com", "republika.co.id",
        "kominfo.go.id", "komdigi.go.id", "ojk.go.id", "polri.go.id", "trustpositif.komdigi.go.id",
        "aduankonten.id", "imphnen.dev", "crt.sh", "archive.org", "w3.org", "schema.org", "example.com",
        "example.id", "localhost.localdomain",
        # Live chat, support and freelance widgets that gambling pages link to (not the operator).
        "lc.chat", "livechat.com", "livechatinc.com", "tawk.to", "zendesk.com", "zdassets.com", "zopim.com",
        "jivosite.com", "jivochat.com", "crisp.chat", "tidio.com", "intercom.io", "seoclerk.com",
        "fiverr.com", "upwork.com",
        # Analytics, CDNs, fonts and share buttons.
        "google-analytics.com", "googletagmanager.com", "googleapis.com", "doubleclick.net",
        "googlesyndication.com", "cloudflareinsights.com", "jsdelivr.net", "cdnjs.com", "unpkg.com",
        "bootstrapcdn.com", "jquery.com", "fontawesome.com", "histats.com", "statcounter.com",
        "addtoany.com", "sharethis.com", "gravatar.com", "wp.com", "wordpress.org", "dmca.com",
        # Licence bodies and responsible-gambling sites that pages cite (not targets themselves).
        "begambleaware.org", "gamcare.org.uk", "pagcor.ph", "mga.org.mt", "gaming-curacao.com",
        "curacao-egaming.com", "itechlabs.com", "gaminglabs.com", "ecogra.org",
    }
)
SHORTENERS = frozenset(
    {
        "bit.ly", "s.id", "tinyurl.com", "cutt.ly", "linktr.ee", "rebrand.ly", "is.gd", "v.gd", "ow.ly",
        "shorturl.at", "rb.gy", "t.ly", "tiny.cc", "lnk.bio", "heylink.me", "linkin.bio", "bio.link",
        "shope.ee", "lynk.id", "msha.ke", "taplink.cc", "beacons.ai", "solo.to", "bitly.com",
        "pxl.to", "t2m.io", "bit.do", "cutt.us", "short.gy", "shorturl.asia", "tny.im", "urlz.fr",
        "linkr.bio", "allmylinks.com", "linkfly.to", "l.ead.me", "smarturl.it", "trib.al",
    }
)
_PROTECTED_SUFFIXES = (".go.id", ".ac.id", ".sch.id", ".mil.id", ".gov", ".edu")


class CTSearchError(AppError):
    status_code = 502
    code = "ct_unavailable"


@dataclass(slots=True)
class Related:
    relation: str  # path_variant | subdomain_variant
    kind: str  # candidate | submission
    id: str
    normalized_url: str
    status: str


@dataclass(slots=True)
class DiscoveryRow:
    original: str
    status: str  # new | recorded | submitted | invalid | ignored | shortener
    normalized: str | None = None
    domain: str | None = None
    base_domain: str | None = None
    reason: str = ""
    existing_id: str | None = None
    related: list[Related] = field(default_factory=list)
    seen_at: str | None = None  # e.g. certificate issue date for CT results


# ---------------------------------------------------------------- extraction

def deobfuscate(text: str) -> str:
    for pattern, replacement in _DEOBFUSCATE:
        text = pattern.sub(replacement, text)
    return text


def extract_urls(text: str) -> list[str]:
    """Every URL or bare domain in ``text``, in order of first appearance."""
    text = deobfuscate(text[:MAX_TEXT_CHARS])
    found: dict[str, None] = {}

    def add(raw: str) -> None:
        raw = raw.rstrip(_TRAILING)
        if raw:
            found.setdefault(raw, None)

    remainder = []
    last = 0
    for match in _URL_RE.finditer(text):
        add(match.group(0))
        remainder.append(text[last : match.start()])
        last = match.end()
    remainder.append(text[last:])
    for chunk in remainder:
        for match in _DOMAIN_RE.finditer(chunk):
            host = match.group(1)
            if host.rsplit(".", 1)[-1].lower() in _FILE_SUFFIXES:
                continue
            add(host + (match.group(2) or ""))
        if len(found) >= MAX_RESULTS:
            break
    return list(found)[:MAX_RESULTS]


# ------------------------------------------------------------ classification

def classify(storage: Storage, urls: list[str], keep_path: bool = False, seen_at: dict[str, str] | None = None) -> list[DiscoveryRow]:
    candidates = storage.candidates.view().models
    submissions = storage.submissions.view().models
    by_url: dict[str, list] = {}
    by_base: dict[str, list] = {}
    for record in [*candidates, *submissions]:
        by_url.setdefault(record.normalized_url, []).append(record)
        host = record.normalized_url.split("/", 1)[0]
        by_base.setdefault(base_domain(host), []).append(record)

    rows: list[DiscoveryRow] = []
    seen: set[str] = set()
    for original in urls:
        check = validate_url(original)
        if not check.valid or not check.normalized or not check.domain:
            rows.append(DiscoveryRow(original, "invalid", reason=check.error_message or "Invalid URL."))
            continue
        host = check.domain
        normalized = check.normalized if keep_path else host
        if normalized in seen:
            continue
        seen.add(normalized)
        base = base_domain(host)
        row = DiscoveryRow(original, "new", normalized, host, base, seen_at=(seen_at or {}).get(original))
        if base in COMMON_PLATFORMS or host in COMMON_PLATFORMS:
            row.status, row.reason = "ignored", "Common legitimate platform"
        elif host.endswith(_PROTECTED_SUFFIXES):
            row.status, row.reason = "ignored", "Government / education domain"
        elif host in SHORTENERS or base in SHORTENERS:
            row.status, row.reason = "shortener", "Link shortener: open it manually to find the real destination"
        exact = by_url.get(normalized, [])
        submitted = [r for r in exact if hasattr(r, "official_status")]
        recorded = [r for r in exact if not hasattr(r, "official_status")]
        if submitted:
            first = min(submitted, key=lambda s: (s.submitted_at, s.id))
            row.status, row.existing_id = "submitted", first.id
            row.reason = f"Already submitted by the team ({first.official_status.value})"
        elif recorded:
            first = min(recorded, key=lambda c: (c.created_at, c.id))
            row.status, row.existing_id = "recorded", first.id
            row.reason = f"Already recorded internally ({first.internal_status.value})"
        for record in by_base.get(base, []):
            relation = url_relation(normalized, record.normalized_url)
            if relation:
                is_submission = hasattr(record, "official_status")
                row.related.append(
                    Related(
                        relation,
                        "submission" if is_submission else "candidate",
                        record.id,
                        record.normalized_url,
                        record.official_status.value if is_submission else record.internal_status.value,
                    )
                )
        row.related = row.related[:10]
        rows.append(row)
    return rows


# ------------------------------------------------- certificate transparency

def ct_client(settings: Settings) -> httpx.Client:
    """HTTP client for crt.sh (module-level so tests can inject a mock transport)."""
    return httpx.Client(timeout=httpx.Timeout(60.0, connect=10.0), headers={"User-Agent": "IWIT research tracker"})


def ct_search(settings: Settings, keyword: str, days: int = 30) -> tuple[list[str], dict[str, str]]:
    """Domains with a certificate whose name contains ``keyword``, newest first.

    Returns the domains and, per domain, the date its newest certificate became valid.
    """
    keyword = keyword.strip().lower()
    if not re.fullmatch(r"[a-z0-9\-]{4,40}", keyword):
        raise BusinessRuleError(
            "Use one keyword of 4-40 letters, digits or hyphens (e.g. 'gacor', 'slot88', 'pinjol').",
            code="invalid_keyword",
        )
    try:
        with ct_client(settings) as client:
            response = client.get(
                "https://crt.sh/", params={"q": f"%{keyword}%", "output": "json", "exclude": "expired", "deduplicate": "Y"}
            )
    except httpx.TimeoutException as exc:
        raise CTSearchError("crt.sh did not answer in time; it is often busy. Try a more specific keyword or retry.") from exc
    except httpx.HTTPError as exc:
        raise CTSearchError(f"Could not reach crt.sh: {exc}") from exc
    if response.status_code != 200:
        raise CTSearchError(f"crt.sh answered HTTP {response.status_code}; it is often busy, retry in a minute.")
    try:
        entries = response.json()
    except ValueError as exc:
        raise CTSearchError("crt.sh returned an unreadable answer; retry in a minute.") from exc

    cutoff = datetime.now().date().toordinal() - max(1, days)
    newest: dict[str, str] = {}
    for entry in entries if isinstance(entries, list) else []:
        not_before = str(entry.get("not_before") or "")[:10]
        try:
            if date.fromisoformat(not_before).toordinal() < cutoff:
                continue
        except ValueError:
            continue
        for name in str(entry.get("name_value") or "").splitlines():
            host = name.strip().lower().removeprefix("*.").removeprefix("www.")
            if keyword in host and validate_url(host).valid and newest.get(host, "") < not_before:
                newest[host] = not_before
    ordered = sorted(newest, key=lambda h: (newest[h], h), reverse=True)[:MAX_RESULTS]
    return ordered, {h: newest[h] for h in ordered}


# ------------------------------------------------------------------- writing

def add_candidates(
    storage: Storage,
    urls: list[str],
    actor: str,
    *,
    category: str = "Uncategorized",
    discovery_source: str = "",
    researcher: str = "",
    priority: Priority = Priority.MEDIUM,
    discovery_date: date | None = None,
    backup_reason: str = "discovery",
) -> tuple[list[CandidateSummary], list[dict]]:
    """Record new candidates; URLs already recorded (or repeated) are skipped, not duplicated."""
    skipped: list[dict] = []
    payloads: list[dict] = []
    with storage.candidates.locked():
        existing = {c.normalized_url: c.id for c in storage.candidates.view().models}
        batch: set[str] = set()
        for url in urls:
            check = validate_url(url)
            if not check.valid or not check.normalized:
                skipped.append({"url": url, "reason": check.error_message or "Invalid URL.", "existing_id": None})
                continue
            if check.normalized in existing:
                skipped.append({"url": url, "reason": "Already recorded internally", "existing_id": existing[check.normalized]})
                continue
            if check.normalized in batch:
                continue
            batch.add(check.normalized)
            payloads.append(
                {
                    "original_url": url.strip(),
                    "category": category or "Uncategorized",
                    "discovery_source": discovery_source,
                    "discovery_date": discovery_date or date.today(),
                    "researcher": researcher,
                    "priority": priority,
                }
            )
        created = storage.candidates.bulk_create(payloads, reason=backup_reason) if payloads else []
    if created:
        log_activity(
            storage, actor, "candidate.discovered", "candidate", created[0].id,
            f"{len(created)} candidates added from discovery ({discovery_source or 'no source'}); "
            f"first {created[0].id}, last {created[-1].id}",
        )
    return [CandidateSummary.of(c) for c in created], skipped  # type: ignore[arg-type]
