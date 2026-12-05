"""Abuse report helper (T2.1): suggested recipients, report drafts and a log of what people sent.

The app **never sends anything**. It suggests where to report (from the case's own passive data:
RDAP registrar + abuse e-mail, CDN/hosting fingerprint, ad networks, app stores, payment rails,
Komdigi), drafts the text, and records what a person actually sent: provider, channel, time, the
ticket number copied exactly from the provider, and official replies.

Integrity rules (handbook Don't list, lessons L2/L3):

* a ticket number can only be recorded on a report marked sent, and is locked once recorded;
* sent / reply times cannot be in the future, and a reply cannot precede the report;
* a report sent after the seed's first submission is flagged: it can only reach the organizers as
  an evidence update (max 5 per submission);
* the provider must match the domain's own passive data (RDAP registrar, CDN headers), and a ticket
  screenshot must show the provider's site or a mail client (L3: the sample dossier attributed a
  hostinger.com ticket to IDCloudHost);
* ticket screenshots are stored by sha256 and, like site screenshots, never reused (Don't #3).
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from app.models.case import Case
from app.models.common import now
from app.services import case_service, claims_service, cluster_service, intel_service, signals_service
from app.services.csv_storage import Storage
from app.services.errors import BusinessRuleError, ConflictError, RecordNotFoundError, StorageError
from app.services.url_normalizer import base_domain
from app.utils.atomic import atomic_write_bytes

REPORTS_FILE = "abuse_reports.json"
KINDS = ("registrar", "hosting", "cdn", "ads", "store", "komdigi", "payment", "other")
CHANNELS = ("email", "form", "portal", "in_app", "phone", "other")
STATUSES = ("draft", "sent", "acknowledged", "actioned", "rejected", "no_reply")
CLOCK_SKEW = timedelta(minutes=5)
_ID_RE = re.compile(r"^ABR-\d{4,6}$")
_lock = threading.RLock()

# Well-known public channels only; everything else comes from the case's own data (RDAP etc.).
KNOWN_CHANNELS: dict[str, dict[str, str]] = {
    "Cloudflare": {"channel": "form", "recipient": "https://abuse.cloudflare.com/", "hint": "Cloudflare abuse form (category: other / illegal content)."},
    "Komdigi": {"channel": "portal", "recipient": "https://aduankonten.id", "hint": "Aduan konten Komdigi; the reply contains the aduan number for ACT_ADUAN."},
    "Google Play": {"channel": "in_app", "recipient": "Play Store listing → ⋮ → Flag as inappropriate", "hint": "Report the app from its store listing; keep a screenshot of the confirmation."},
    "Google Ads": {"channel": "form", "recipient": "Ad menu → About this ad → Report ad", "hint": "Report each ad from the ad itself (My Ad Center)."},
}
INDONESIAN_PROVIDERS = ("pandi", "idcloudhost", "niagahoster", "rumahweb", "dewaweb", "jagoan", "qwords", "domainesia", "exabytes", "biznet",
                        "telkom", "komdigi", "dana", "ovo", "gopay", "shopeepay", "linkaja", "bca", "bri", "bni", "mandiri", "cimb", "permata")
AD_NETWORK_PROVIDER = {"adsense": "Google Ads", "google_ads": "Google Ads", "gpt": "Google Ads", "doubleclick": "Google Ads"}
# A ticket or reply is often photographed in the team's own mail client: that is not a provider mismatch.
WEBMAIL_HOSTS = ("mail.google.com", "outlook.live.com", "outlook.office.com", "outlook.office365.com", "mail.yahoo.com",
                 "mail.proton.me", "mail.zoho.com", "mail.yandex.com")
_NAME_STOPWORDS = {"inc", "llc", "ltd", "corp", "corporation", "company", "limited", "tbk", "the", "gmbh", "registrar", "internet",
                   "services", "service", "group", "holdings", "technologies", "technology", "solutions", "online", "global", "domain",
                   "domains", "hosting", "indonesia", "abuse", "team", "network", "networks", "cloud", "official"}


# ------------------------------------------------------------------ storage

def _load(storage: Storage) -> list[dict[str, Any]]:
    try:
        return json.loads((storage.settings.data_dir / REPORTS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(storage: Storage, reports: list[dict[str, Any]]) -> None:
    try:
        atomic_write_bytes(storage.settings.data_dir / REPORTS_FILE, json.dumps(reports, ensure_ascii=False, indent=1).encode("utf-8"))
    except OSError as exc:
        raise StorageError(f"Could not save the abuse reports: {exc}") from exc


def _next_id(reports: list[dict[str, Any]]) -> str:
    numbers = [int(r["id"].split("-")[1]) for r in reports if _ID_RE.match(r.get("id", ""))]
    return f"ABR-{(max(numbers) + 1) if numbers else 1:04d}"


def _aware(value: datetime | None, storage: Storage) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=storage.settings.tz)
    return value


def _not_future(value: datetime, label: str) -> None:
    if value > now() + CLOCK_SKEW:
        raise BusinessRuleError(f"{label} is in the future: record the real time shown by the provider or your mail client.", code="time_in_future")


# ------------------------------------------------------------------ provider matching (L3)

def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def _name_tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if len(t) >= 4 and t not in _NAME_STOPWORDS}


def provider_matches(a: str, b: str) -> bool:
    """Loose name match: 'PT Pandi' ~ 'PANDI', 'NameCheap, Inc.' ~ 'Namecheap', 'Cloudflare, Inc.' ~ 'Cloudflare'."""
    ca, cb = _compact(a), _compact(b)
    if len(ca) < 3 or len(cb) < 3:
        return False
    return ca in cb or cb in ca or bool(_name_tokens(a) & _name_tokens(b))


def _host_of(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    if "@" in text and "://" not in text:
        return text.rsplit("@", 1)[1].strip().strip(">").lower()
    try:
        return (urlsplit(text if "://" in text else f"https://{text}").hostname or "").lower()
    except ValueError:
        return ""


def screenshot_host_issue(url_shown: str, provider: str, recipient: str) -> str:
    """Why a ticket screenshot's address bar does not fit the provider ('' when it fits or cannot be checked)."""
    host = _host_of(url_shown)
    if not host:
        return ""
    if any(host == w or host.endswith("." + w) for w in WEBMAIL_HOSTS) or host.startswith(("webmail.", "mail.")):
        return ""
    recipient_host = _host_of(recipient)
    try:
        if recipient_host and base_domain(recipient_host) == base_domain(host):
            return ""
    except Exception:  # noqa: BLE001 - malformed host: fall through to the name check
        pass
    compact_host = _compact(host)
    if _compact(provider) and _compact(provider) in compact_host:
        return ""
    if any(token in compact_host for token in _name_tokens(provider)):
        return ""
    return (f"the screenshot shows {host}, which is not {provider}'s site"
            + (f" ({recipient_host})" if recipient_host else "") + " (L3: provider and ticket screenshot must match)")


def _known_providers(storage: Storage, case: Case) -> dict[str, list[str]] | None:
    """Registrars (RDAP) and CDNs (headers) seen on the case's domains; None when no signals were collected."""
    signals = _member_signals(storage, case)
    if not signals:
        return None
    known: dict[str, list[str]] = {"registrar": [], "cdn": []}
    for _domain, data in signals:
        registrar = (data.get("rdap") or {}).get("registrar")
        if registrar and registrar not in known["registrar"]:
            known["registrar"].append(registrar)
        for cdn in ((data.get("page") or {}).get("fingerprint") or {}).get("cdn", []):
            if cdn not in known["cdn"] and cdn != "LiteSpeed":
                known["cdn"].append(cdn)
    return known


def provider_issue(report: dict[str, Any], known: dict[str, list[str]] | None) -> str:
    """L3: a registrar/CDN report must go to a provider the domain's own data shows."""
    kind = report.get("kind")
    if known is None or kind not in ("registrar", "cdn"):
        return ""
    seen = known.get(kind, [])
    if any(provider_matches(report["provider"], name) for name in seen):
        return ""
    label = "RDAP registrar" if kind == "registrar" else "CDN in the response headers"
    shown = ", ".join(seen) if seen else "none recorded"
    return f"{report['provider']} is not the {label} of the case domains ({shown}) (L3: check who really serves the domain)"


# ------------------------------------------------------------------ targets

def _member_signals(storage: Storage, case: Case) -> list[tuple[str, dict[str, Any]]]:
    index = cluster_service._candidate_index(storage)  # noqa: SLF001
    out = []
    for member in case.members:
        candidate_id = member.candidate_id or index.get(member.domain)
        data = signals_service.load(storage.settings, candidate_id) if candidate_id else None
        if data:
            out.append((member.domain, data))
    return out


def targets(storage: Storage, case: Case) -> list[dict[str, Any]]:
    """Where this case can be reported, derived only from its collected signals (plus Komdigi)."""
    found: dict[tuple[str, str], dict[str, Any]] = {}

    def add(kind: str, provider: str, domain: str, why: str, channel: str = "", recipient: str = "", hint: str = "") -> None:
        key = (kind, provider.lower())
        known = KNOWN_CHANNELS.get(provider, {})
        entry = found.setdefault(key, {
            "kind": kind, "provider": provider, "channel": channel or known.get("channel", "email" if recipient and "@" in recipient else "other"),
            "recipient": recipient or known.get("recipient", ""), "hint": hint or known.get("hint", ""), "domains": [], "why": why,
        })
        if domain not in entry["domains"]:
            entry["domains"].append(domain)

    for domain, data in _member_signals(storage, case):
        rdap = data.get("rdap") or {}
        if rdap.get("registrar"):
            email = rdap.get("abuse_email", "")
            add("registrar", rdap["registrar"], domain, "RDAP registrar of the domain", recipient=email,
                hint="Abuse contact from RDAP." if email else "RDAP has no abuse e-mail: use the registrar's abuse page.")
        page = data.get("page") or {}
        fp = page.get("fingerprint") or {}
        for cdn in fp.get("cdn", []):
            if cdn == "LiteSpeed":
                continue  # a web server, not a provider
            add("cdn", cdn, domain, f"response headers show {cdn}")
        for ad in page.get("ads", []):
            provider = AD_NETWORK_PROVIDER.get(ad.get("kind", ""), ad.get("kind", "ad network"))
            add("ads", provider, domain, f"ad code on the page ({ad.get('value', '')[:60]})")
        for app in page.get("apps", []):
            if app.get("kind") == "play_store":
                add("store", "Google Play", domain, f"Play Store app {app.get('value', '')}")
            elif app.get("kind") == "app_store":
                add("store", "Apple App Store", domain, f"App Store app {app.get('value', '')}",
                    channel="form", recipient="https://reportaproblem.apple.com", hint="Report a problem → report a scam or fraud.")
        for pay in page.get("payments", []):
            extra = pay.get("extra") or {}
            provider = extra.get("bank") or extra.get("wallet") or ("QRIS (Bank Indonesia)" if pay.get("kind") == "qris_nmid" else "")
            if provider:
                add("payment", str(provider)[:60], domain, f"payment account shown on the page ({pay.get('value', '')[:60]})",
                    channel="phone", recipient="Official complaint channel of the bank / e-wallet; OJK 157",
                    hint="Report the account as used for gambling; ask for a complaint number.")
    add("komdigi", "Komdigi", case.seed_domain, "illegal content in Indonesia (always applicable)")
    order = {k: i for i, k in enumerate(KINDS)}
    return sorted(found.values(), key=lambda t: (order.get(t["kind"], 99), t["provider"].lower()))


# ------------------------------------------------------------------ drafts

def _language(kind: str, provider: str) -> str:
    low = provider.lower()
    return "id" if kind in ("komdigi", "payment") or any(p in low for p in INDONESIAN_PROVIDERS) else "en"


def _evidence_lines(storage: Storage, case: Case) -> list[str]:
    lines: list[str] = []
    seed_member = next((m for m in case.members if m.role == "seed"), None)
    candidate_id = (seed_member.candidate_id if seed_member else None) or cluster_service._candidate_index(storage).get(case.seed_domain)  # noqa: SLF001
    snapshot = intel_service.load_intel(storage, candidate_id)["site"] if candidate_id else None
    if snapshot is not None:
        stamp = snapshot.checked_at.astimezone(storage.settings.tz).isoformat(timespec="minutes")
        lines.append(f"{snapshot.final_url or snapshot.requested_url} — HTTP {snapshot.http_status}, checked {stamp}"
                     + (f", raw response sha256 {snapshot.raw_sha256}" if snapshot.raw_sha256 else ""))
    for claim in case.claims:
        if claim.quote.strip():
            lines.append(f'"{claim.quote.strip()[:200]}"')
        if len(lines) >= 6:
            break
    for shot in case.screenshots[:5]:
        when = shot.taken_at.astimezone(storage.settings.tz).isoformat(timespec="minutes") if shot.taken_at else "time not recorded"
        lines.append(f"screenshot of {shot.url_shown or shot.domain} at {when} (sha256 {shot.sha256[:16]}…)")
    return lines


def draft(storage: Storage, case: Case, kind: str, provider: str, recipient: str = "") -> dict[str, Any]:
    """A report text for a person to review and send. Never sent by the app."""
    if kind not in KINDS:
        raise BusinessRuleError(f"kind must be one of {', '.join(KINDS)}.", code="bad_kind")
    profile = claims_service.load_profile(storage.settings)
    lang = _language(kind, provider)
    cluster = cluster_service.evaluate(storage, case)
    domains = list(dict.fromkeys([case.seed_domain, *cluster.get("cluster_claim", [])]))
    category = {"judol": ("online gambling", "judi online"), "penipuan": ("fraud / scam", "penipuan"),
                "ilegal_lain": ("illegal content", "konten ilegal"), "tidak_yakin": ("suspected illegal content", "dugaan konten ilegal")}[case.category_claim]
    evidence = _evidence_lines(storage, case)
    team = profile["team"] or "[team name]"
    contact = profile["contact"] or "[contact e-mail]"
    if lang == "id":
        subject = f"Laporan {category[1]}: {case.seed_domain}"
        body = [
            f"Yth. tim {provider},",
            "",
            f"Kami melaporkan situs {category[1]} yang dilarang menurut hukum Indonesia (UU ITE) dan menggunakan layanan Anda.",
            "",
            "Domain:",
            *[f"- {d}" for d in domains],
            "",
        ]
        if case.summary.strip():
            body += ["Ringkasan:", case.summary.strip(), ""]
        body += ["Bukti (diambil secara pasif dari halaman publik):", *[f"- {line}" for line in evidence], ""]
        body += ["Mohon ditindaklanjuti sesuai ketentuan layanan Anda dan mohon kirimkan nomor tiket/aduan untuk laporan ini.", "",
                 "Hormat kami,", f"Tim {team}", contact]
    else:
        subject = f"Abuse report — {category[0]}: {case.seed_domain}"
        body = [
            f"Dear {provider} abuse team,",
            "",
            f"We report a {category[0]} website that is illegal under Indonesian law (UU ITE) and uses your service.",
            "",
            "Domains:",
            *[f"- {d}" for d in domains],
            "",
        ]
        if case.summary.strip():
            body += ["Summary:", case.summary.strip(), ""]
        body += ["Evidence (collected passively from public pages):", *[f"- {line}" for line in evidence], ""]
        body += ["Please act under your acceptable use policy and reply with a ticket number for this report.", "",
                 "Regards,", f"Team {team}", contact]
    return {
        "kind": kind, "provider": provider, "recipient": recipient, "language": lang, "subject": subject, "body": "\n".join(body),
        "reminder": "Review and send it yourself. Then record it here with the exact ticket number the provider gives.",
    }


# ------------------------------------------------------------------ records

def _first_submission(storage: Storage, case: Case) -> datetime | None:
    from app.services import submission_log_service  # local import: the log imports case services

    times = [datetime.fromisoformat(e["submitted_at"]) for e in submission_log_service.entries(storage)
             if e["kind"] == "new" and (e["case_id"] == case.id or e["seed_domain"] == case.seed_domain)]
    return min(times, default=None)


def _context(storage: Storage, case: Case) -> dict[str, Any]:
    return {"first_submit": _first_submission(storage, case), "known": _known_providers(storage, case)}


def report_issues(report: dict[str, Any], ctx: dict[str, Any]) -> dict[str, list[str]]:
    """Integrity findings for one report: ``l2`` (timing), ``l3`` (provider) and ``missing`` (incomplete evidence)."""
    first_submit: datetime | None = ctx.get("first_submit")
    issues: dict[str, list[str]] = {"l2": [], "l3": [], "missing": []}
    sent = datetime.fromisoformat(report["sent_at"]) if report.get("sent_at") else None
    if sent and first_submit and sent > first_submit:
        issues["l2"].append(f"Sent after the first submission ({first_submit.isoformat(timespec='minutes')}): it can only be added "
                            "as an evidence update (max 5), never in the original dossier (L2).")
    for shot in report.get("screenshots", []):
        taken = datetime.fromisoformat(shot["taken_at"]) if shot.get("taken_at") else None
        if taken and first_submit and taken > first_submit and not (sent and first_submit and sent > first_submit):
            issues["l2"].append(f"Screenshot {shot['sha256'][:10]}… was taken after the first submission: evidence update only (L2).")
        mismatch = screenshot_host_issue(shot.get("url_shown", ""), report["provider"], report.get("recipient", ""))
        if mismatch:
            issues["l3"].append(f"Screenshot {shot['sha256'][:10]}…: {mismatch}.")
    mismatch = provider_issue(report, ctx.get("known"))
    if mismatch:
        issues["l3"].append(mismatch + ".")
    if report["status"] != "draft" and not report.get("ticket_number") and report["kind"] in ("registrar", "hosting", "cdn", "komdigi"):
        issues["missing"].append("No ticket number yet: ACT_TICKET / ACT_ADUAN need the exact number from the provider.")
    if report.get("ticket_number") and not report.get("screenshots"):
        issues["missing"].append("No screenshot of the ticket yet: keep one with the URL bar (or mail header) and the time visible.")
    return issues


def _annotate(report: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    issues = report_issues(report, ctx)
    return {**report, "screenshots": report.get("screenshots", []), "warnings": issues["l2"] + issues["l3"] + issues["missing"]}


def list_reports(storage: Storage, case_id: str) -> dict[str, Any]:
    case = case_service.get_case(storage, case_id)
    ctx = _context(storage, case)
    reports = [_annotate(r, ctx) for r in _load(storage) if r["case_id"] == case_id]
    first = ctx["first_submit"]
    return {"reports": reports, "first_submission_at": first.isoformat() if first else None}


def reports_for_case(storage: Storage, case_id: str) -> list[dict[str, Any]]:
    return [{**r, "screenshots": r.get("screenshots", [])} for r in _load(storage) if r["case_id"] == case_id]


def annotated_for_case(storage: Storage, case: Case) -> list[tuple[dict[str, Any], dict[str, list[str]]]]:
    """Each report of the case with its integrity findings (used by the pre-submit checklist)."""
    ctx = _context(storage, case)
    return [(r, report_issues(r, ctx)) for r in reports_for_case(storage, case.id)]


def create(storage: Storage, case_id: str, actor: str, data: dict[str, Any]) -> dict[str, Any]:
    case = case_service.get_case(storage, case_id)
    kind = data.get("kind", "other")
    if kind not in KINDS:
        raise BusinessRuleError(f"kind must be one of {', '.join(KINDS)}.", code="bad_kind")
    channel = data.get("channel") or "other"
    if channel not in CHANNELS:
        raise BusinessRuleError(f"channel must be one of {', '.join(CHANNELS)}.", code="bad_channel")
    provider = str(data.get("provider") or "").strip()
    if not provider:
        raise BusinessRuleError("provider is required (who the report goes to).", code="provider_required")
    sent_at = _aware(data.get("sent_at"), storage)
    if sent_at is not None:
        _not_future(sent_at, "sent_at")
    stamp = now().isoformat()
    with _lock:
        reports = _load(storage)
        report = {
            "id": _next_id(reports),
            "case_id": case.id,
            "seed_domain": case.seed_domain,
            "kind": kind,
            "provider": provider[:120],
            "channel": channel,
            "recipient": str(data.get("recipient") or "").strip()[:300],
            "subject": str(data.get("subject") or "").strip()[:300],
            "body": str(data.get("body") or "")[:20000],
            "status": "sent" if sent_at else "draft",
            "sent_at": sent_at.isoformat() if sent_at else None,
            "sent_by": actor if sent_at else "",
            "ticket_number": "",
            "ticket_recorded_at": None,
            "replies": [],
            "screenshots": [],
            "note": str(data.get("note") or "").strip()[:2000],
            "created_at": stamp,
            "created_by": actor,
            "updated_at": stamp,
            "updated_by": actor,
        }
        reports.append(report)
        _save(storage, reports)
    return _annotate(report, _context(storage, case))


def update(storage: Storage, report_id: str, actor: str, changes: dict[str, Any]) -> dict[str, Any]:
    with _lock:
        reports = _load(storage)
        report = next((r for r in reports if r["id"] == report_id), None)
        if report is None:
            raise RecordNotFoundError(f"No abuse report with id '{report_id}'.")
        if "sent_at" in changes and changes["sent_at"] is not None:
            sent_at = _aware(changes["sent_at"], storage)
            _not_future(sent_at, "sent_at")
            if report["sent_at"] and report.get("ticket_number") and sent_at.isoformat() != report["sent_at"]:
                raise ConflictError("The send time is locked once a ticket number is recorded.", code="sent_at_locked")
            report["sent_at"] = sent_at.isoformat()
            report["sent_by"] = report["sent_by"] or actor
            if report["status"] == "draft":
                report["status"] = "sent"
        ticket = changes.get("ticket_number")
        if ticket is not None:
            ticket = ticket.strip()
            if report["ticket_number"] and ticket != report["ticket_number"]:
                raise ConflictError("The ticket number is already recorded and cannot be changed.", code="ticket_locked")
            if ticket and not report["sent_at"]:
                raise BusinessRuleError("Mark the report as sent (with the real send time) before recording its ticket number.",
                                        code="not_sent")
            if ticket and not report["ticket_number"]:
                report["ticket_number"] = ticket[:200]
                report["ticket_recorded_at"] = now().isoformat()
        status = changes.get("status")
        if status is not None:
            if status not in STATUSES:
                raise BusinessRuleError(f"status must be one of {', '.join(STATUSES)}.", code="bad_status")
            if status != "draft" and not report["sent_at"]:
                raise BusinessRuleError("Record when the report was sent first.", code="not_sent")
            if status == "draft" and report["sent_at"]:
                raise BusinessRuleError("A sent report cannot go back to draft.", code="already_sent")
            report["status"] = status
        for key, limit in (("recipient", 300), ("subject", 300), ("note", 2000), ("body", 20000)):
            if changes.get(key) is not None:
                if key == "body" and report["sent_at"]:
                    raise BusinessRuleError("The text of a sent report is kept as sent.", code="already_sent")
                report[key] = str(changes[key])[:limit]
        if changes.get("channel") is not None:
            if changes["channel"] not in CHANNELS:
                raise BusinessRuleError(f"channel must be one of {', '.join(CHANNELS)}.", code="bad_channel")
            report["channel"] = changes["channel"]
        report["updated_at"] = now().isoformat()
        report["updated_by"] = actor
        _save(storage, reports)
    case = case_service.get_case(storage, report["case_id"])
    return _annotate(report, _context(storage, case))


def add_reply(storage: Storage, report_id: str, actor: str, received_at: datetime, summary: str, official: bool) -> dict[str, Any]:
    received_at = _aware(received_at, storage)
    _not_future(received_at, "received_at")
    summary = summary.strip()
    if not summary:
        raise BusinessRuleError("Summarize what the provider replied.", code="summary_required")
    with _lock:
        reports = _load(storage)
        report = next((r for r in reports if r["id"] == report_id), None)
        if report is None:
            raise RecordNotFoundError(f"No abuse report with id '{report_id}'.")
        if not report["sent_at"]:
            raise BusinessRuleError("A reply needs a sent report.", code="not_sent")
        if received_at < datetime.fromisoformat(report["sent_at"]) - CLOCK_SKEW:
            raise BusinessRuleError("The reply is earlier than the report was sent.", code="reply_before_send")
        report["replies"].append({
            "id": uuid.uuid4().hex[:10], "received_at": received_at.isoformat(), "summary": summary[:2000], "official": bool(official),
            "recorded_by": actor, "recorded_at": now().isoformat(),
        })
        if official and report["status"] == "sent":
            report["status"] = "acknowledged"
        report["updated_at"] = now().isoformat()
        report["updated_by"] = actor
        _save(storage, reports)
    case = case_service.get_case(storage, report["case_id"])
    return _annotate(report, _context(storage, case))


# ------------------------------------------------------------------ screenshots (ticket / reply proof)

def screenshot_owner(storage: Storage, sha: str) -> dict[str, Any] | None:
    """The abuse report that holds this screenshot hash, if any (used by the case screenshot reuse check)."""
    for report in _load(storage):
        if any(s.get("sha256") == sha for s in report.get("screenshots", [])):
            return report
    return None


def add_screenshot(
    storage: Storage,
    report_id: str,
    actor: str,
    *,
    content: bytes,
    filename: str,
    content_type: str,
    url_shown: str,
    taken_at: datetime | None,
    caption: str = "",
) -> dict[str, Any]:
    """Proof of a sent report, its ticket or a reply: the provider page or e-mail with the time visible."""
    ext = case_service.SCREENSHOT_TYPES.get((content_type or "").split(";")[0].strip().lower())
    if ext is None:
        raise BusinessRuleError("Screenshots must be PNG, JPEG or WebP images.", code="bad_screenshot_type")
    if not content:
        raise BusinessRuleError("The screenshot is empty.", code="empty_screenshot")
    if len(content) > case_service.MAX_SCREENSHOT_BYTES:
        raise BusinessRuleError("Screenshots are limited to 15 MB each.", code="screenshot_too_large")
    if taken_at is None:
        raise BusinessRuleError("Record the time visible on the screenshot (handbook: URL and time visible).", code="taken_at_required")
    taken_at = _aware(taken_at, storage)
    _not_future(taken_at, "taken_at")
    sha = hashlib.sha256(content).hexdigest()
    with _lock:
        reports = _load(storage)
        report = next((r for r in reports if r["id"] == report_id), None)
        if report is None:
            raise RecordNotFoundError(f"No abuse report with id '{report_id}'.")
        if not report["sent_at"]:
            raise BusinessRuleError("Mark the report as sent (with the real send time) before adding proof of it.", code="not_sent")
        if taken_at < datetime.fromisoformat(report["sent_at"]) - CLOCK_SKEW:
            raise BusinessRuleError("The screenshot time is earlier than the report was sent.", code="shot_before_send")
        holder = screenshot_owner(storage, sha)
        if holder is not None:
            raise ConflictError(f"This exact screenshot is already attached to {holder['id']}. Each report needs its own screenshot.",
                                code="screenshot_reused")
        case_owner = case_service._screenshot_owner(storage, sha, include_abuse=False)  # noqa: SLF001
        if case_owner is not None:
            raise ConflictError(f"This exact screenshot is already used as a site screenshot in {case_owner[0].id}.", code="screenshot_reused")
        relative = f"screenshots/{sha}{ext}"
        try:
            atomic_write_bytes(storage.settings.data_dir / relative, content)
        except OSError as exc:
            raise StorageError(f"Could not save the screenshot: {exc}") from exc
        report.setdefault("screenshots", []).append({
            "sha256": sha, "file": relative, "filename": (filename or "")[:200], "content_type": (content_type or "")[:50],
            "size": len(content), "url_shown": (url_shown or "").strip()[:2000], "taken_at": taken_at.isoformat(),
            "caption": (caption or "").strip()[:500], "uploaded_at": now().isoformat(), "uploaded_by": actor,
        })
        report["updated_at"] = now().isoformat()
        report["updated_by"] = actor
        _save(storage, reports)
    case = case_service.get_case(storage, report["case_id"])
    return _annotate(report, _context(storage, case))


def remove_screenshot(storage: Storage, report_id: str, sha: str, actor: str) -> dict[str, Any]:
    with _lock:
        reports = _load(storage)
        report = next((r for r in reports if r["id"] == report_id), None)
        if report is None:
            raise RecordNotFoundError(f"No abuse report with id '{report_id}'.")
        shot = next((s for s in report.get("screenshots", []) if s["sha256"] == sha), None)
        if shot is None:
            raise RecordNotFoundError("No such screenshot on this report.")
        case = case_service.get_case(storage, report["case_id"])
        if case.status in ("submitted", "updated"):
            raise BusinessRuleError("Evidence of a submitted case is kept for the audit (Don't #13).", code="case_submitted")
        report["screenshots"] = [s for s in report["screenshots"] if s["sha256"] != sha]
        report["updated_at"] = now().isoformat()
        report["updated_by"] = actor
        _save(storage, reports)
        if screenshot_owner(storage, sha) is None and case_service._screenshot_owner(storage, sha, include_abuse=False) is None:  # noqa: SLF001
            (storage.settings.data_dir / shot["file"]).unlink(missing_ok=True)
    return _annotate(report, _context(storage, case))


def screenshot_path(storage: Storage, report_id: str, sha: str) -> tuple[Path, str]:
    report = next((r for r in _load(storage) if r["id"] == report_id), None)
    if report is None:
        raise RecordNotFoundError(f"No abuse report with id '{report_id}'.")
    for shot in report.get("screenshots", []):
        if shot["sha256"] == sha:
            return storage.settings.data_dir / shot["file"], shot.get("content_type") or "application/octet-stream"
    raise RecordNotFoundError("No such screenshot on this report.")


# ------------------------------------------------------------------ evidence

def evidence(storage: Storage, case: Case, before: datetime | None = None) -> dict[str, str]:
    """ACT_* evidence from recorded reports (sent before ``before`` when given)."""
    out: dict[str, str] = {}
    sent = []
    for report in reports_for_case(storage, case.id):
        if not report["sent_at"]:
            continue
        if before is not None and datetime.fromisoformat(report["sent_at"]) > before:
            continue
        sent.append(report)
        if report["ticket_number"]:
            code = "ACT_ADUAN" if report["kind"] == "komdigi" else "ACT_TICKET"
            out.setdefault(code, f"{report['provider']} ticket {report['ticket_number']} ({report['id']})")
        if any(reply["official"] for reply in report["replies"]):
            out.setdefault("ACT_ACK", f"official reply from {report['provider']} ({report['id']})")
    rails = sorted({r["kind"] for r in sent if r["ticket_number"] or any(x["official"] for x in r["replies"])})
    if len(rails) >= 2:
        out["ACT_MULTIRAIL"] = f"{len(rails)} action rails with a ticket or reply: {', '.join(rails)} (check they are active)"
    return out
