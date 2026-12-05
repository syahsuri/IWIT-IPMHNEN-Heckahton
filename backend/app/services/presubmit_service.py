"""Pre-submit checklist (handbook Lampiran C) + integrity checks (T1.11).

Each item is ``pass`` / ``fail`` (blocks the submission) / ``warn`` / ``na``. Checks that need the
network (site still active) run only when asked, through the regular passive site check.

Privacy default (Q3, strictest reading): NIK, phone numbers that are not a displayed payment account or
the site's own contact, and secrets block the submission; user e-mails warn.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from app.models.case import Case
from app.models.common import now
from app.models.enums import SiteStatus
from app.services import ai_service, case_service, cluster_service, dossier_service, intel_service, item_codes, score_service, signals_service
from app.services.csv_storage import Storage
from app.services.url_normalizer import seed_domain

MAX_FOUND_AGE = timedelta(hours=24)
RECHECK_FRESH = timedelta(hours=1)

_NIK_RE = re.compile(r"(?<!\d)(1[1-9]|[2-8]\d|9[1-4])(\d{2})(\d{2})([0-6]\d|7[01])(0[1-9]|1[0-2])(\d{2})(\d{4})(?!\d)")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?62[\s\-]?|0)8\d{1,3}[\s\-.]?\d{3,4}[\s\-.]?\d{3,5}(?!\d)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_SECRET_RES = [
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("API key", re.compile(r"\b(?:sk|pk)-[A-Za-z0-9_\-]{20,}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36}\b")),
    ("password / secret", re.compile(r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|db_pass(?:word)?)\s*[:=]\s*['\"]?[^\s'\"<>]{4,}")),
]
PROVIDERS = ("cloudflare", "hostinger", "idcloudhost", "niagahoster", "rumahweb", "dewaweb", "jagoan hosting", "namecheap", "godaddy",
             "google", "amazon", "aws", "digitalocean", "vultr", "ovh", "hetzner", "contabo", "alibaba", "tencent", "gname", "dynadot",
             "porkbun", "pandi", "qwords", "domainesia", "exabytes", "biznet", "telkom", "meta", "facebook", "tiktok", "komdigi", "aduankonten")


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def sensitive_scan(texts: list[str], allowed_numbers: set[str], allowed_emails: set[str]) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    blob = "\n".join(t for t in texts if t)
    for m in _NIK_RE.finditer(blob):
        key = ("NIK", m.group(0))
        if key not in seen:
            seen.add(key)
            findings.append({"kind": "NIK", "value": m.group(0)[:6] + "…", "severity": "fail"})
    for m in _PHONE_RE.finditer(blob):
        digits = _digits(m.group(0))
        normalized = "0" + digits[2:] if digits.startswith("62") else digits
        if normalized in allowed_numbers or digits in allowed_numbers:
            continue
        key = ("phone", normalized)
        if key not in seen:
            seen.add(key)
            findings.append({"kind": "phone number", "value": normalized[:5] + "…", "severity": "fail"})
    for label, pattern in _SECRET_RES:
        for m in pattern.finditer(blob):
            key = (label, m.group(0))
            if key not in seen:
                seen.add(key)
                findings.append({"kind": label, "value": m.group(0)[:12] + "…", "severity": "fail"})
    for m in _EMAIL_RE.finditer(blob):
        email = m.group(0).lower()
        if email in allowed_emails:
            continue
        key = ("email", email)
        if key not in seen:
            seen.add(key)
            findings.append({"kind": "e-mail", "value": email, "severity": "warn"})
    return findings


def _item(items: list[dict[str, Any]], key: str, label: str, status: str, detail: str = "") -> None:
    items.append({"id": key, "label": label, "status": status, "detail": detail})


def run(
    storage: Storage,
    case: Case,
    planned_submit_at: datetime | None = None,
    recheck_site: bool = False,
    actor: str = "presubmit",
) -> dict[str, Any]:
    settings = storage.settings
    submit_at = planned_submit_at or now()
    if submit_at.tzinfo is None:
        submit_at = submit_at.replace(tzinfo=settings.tz)
    items: list[dict[str, Any]] = []
    cluster = cluster_service.evaluate(storage, case)
    score = score_service.case_score(storage, case)
    index = cluster_service._candidate_index(storage)  # noqa: SLF001
    seed_member = next((m for m in case.members if m.role == "seed"), None)
    seed_candidate = (seed_member.candidate_id if seed_member else None) or index.get(case.seed_domain)
    seed_signals = signals_service.load(settings, seed_candidate) if seed_candidate else None
    versions = dossier_service.list_versions(storage, case.id)
    latest = versions[0] if versions else None

    # C1 normalized domain
    _item(items, "C1", "Domain sudah dinormalisasi (tanpa www, path, huruf kecil)",
          "pass" if seed_domain(case.seed_domain) == case.seed_domain else "fail", case.seed_domain)

    # C2 found_at within 24 h
    if case.found_at is None:
        _item(items, "C2", "found_at benar dan dalam 24 jam terakhir", "fail", "found_at kosong")
    else:
        found = case.found_at if case.found_at.tzinfo else case.found_at.replace(tzinfo=settings.tz)
        age = submit_at - found
        if age < timedelta(0):
            _item(items, "C2", "found_at benar dan dalam 24 jam terakhir", "fail", "found_at setelah waktu submit")
        elif age > MAX_FOUND_AGE:
            _item(items, "C2", "found_at benar dan dalam 24 jam terakhir", "fail",
                  f"found_at {age.total_seconds() / 3600:.1f} jam sebelum submit (maks 24 jam, handbook 5.1)")
        else:
            _item(items, "C2", "found_at benar dan dalam 24 jam terakhir", "pass", f"{age.total_seconds() / 3600:.1f} jam sebelum submit")

    # C3 site still active
    snapshot = intel_service.load_intel(storage, seed_candidate)["site"] if seed_candidate else None
    if recheck_site and seed_candidate:
        intel_service.triage(storage, [seed_candidate], actor, check_site=True, assess=False)
        snapshot = intel_service.load_intel(storage, seed_candidate)["site"]
    if snapshot is None:
        _item(items, "C3", "Situs masih aktif saat submit", "fail", "seed belum pernah dicek")
    elif snapshot.status not in (SiteStatus.LIVE, SiteStatus.REDIRECTED, SiteStatus.PROTECTED):
        _item(items, "C3", "Situs masih aktif saat submit", "fail",
              f"{snapshot.status.value}: melaporkan situs mati/parkir = -2 poin (handbook 9)")
    elif submit_at - snapshot.checked_at > RECHECK_FRESH:
        _item(items, "C3", "Situs masih aktif saat submit", "warn",
              f"{snapshot.status.value}, tapi dicek {snapshot.checked_at:%Y-%m-%d %H:%M}; cek ulang sebelum submit")
    else:
        _item(items, "C3", "Situs masih aktif saat submit", "pass", f"{snapshot.status.value} pada {snapshot.checked_at:%H:%M}")

    # C4 AI used + ai_used
    usage = ai_service.usage_summary(settings, recent=0)
    if usage.get("ok", 0) > 0:
        _item(items, "C4", "DeepSeek Uncensored dipakai dan tercatat di ai_used", "pass",
              f"{usage['ok']} permintaan AI tercatat; ai_used = {ai_service.ai_used_label(settings)}")
    else:
        _item(items, "C4", "DeepSeek Uncensored dipakai dan tercatat di ai_used", "fail",
              "belum ada pemakaian AI tercatat: submission tanpa jejak AI dianggap tidak lengkap (handbook 4.2)")

    # C5 every item has a real evidence page
    problems = []
    if not case.claims:
        problems.append("belum ada klaim")
    if score["unsupported_claims"]:
        problems.append("klaim tanpa bukti yang ditemukan app: " + ", ".join(score["unsupported_claims"]))
    if latest is None:
        problems.append("dossier belum dibuat")
    else:
        if latest.get("case_version") != case.version:
            problems.append(f"dossier dibuat dari versi {latest.get('case_version')}, kasus sekarang versi {case.version}: buat ulang")
        problems.extend(latest.get("validation", {}).get("errors", []))
    _item(items, "C5", "Setiap item_code punya halaman bukti yang benar-benar mendukung", "fail" if problems else "pass", "; ".join(problems))

    # C6 cluster from >=2 classes
    klaster = [c.item_code for c in case.claims if c.item_code.startswith("KLASTER_") and c.item_code in cluster["supports"]]
    if not klaster:
        _item(items, "C6", "Klaster dari >=2 kelas sinyal, bukan hanya NS/IP", "na", "tidak ada klaim KLASTER_")
    else:
        bad = [c for c in klaster if not cluster["supports"][c]]
        _item(items, "C6", "Klaster dari >=2 kelas sinyal, bukan hanya NS/IP", "fail" if bad else "pass",
              "; ".join(f"{c}: {cluster['reasons'][c]}" for c in (bad or klaster)))

    # C7 subdomains grouped
    domains = [m.domain for m in case.members]
    _item(items, "C7", "Subdomain dikelompokkan ke domain terdaftar", "pass" if len(set(domains)) == len(domains) else "fail",
          f"{len(domains)} domain terdaftar")

    # C8 sensitive data
    allowed_numbers: set[str] = set()
    page = (seed_signals or {}).get("page") or {}
    for p in page.get("payments", []):
        number = (p.get("extra") or {}).get("number", "")
        if number:
            allowed_numbers.add(number)
    for c in page.get("contacts", []):
        if c.get("kind") == "whatsapp":
            digits = _digits(c.get("value", ""))
            allowed_numbers.update({digits, "0" + digits[2:] if digits.startswith("62") else digits})
    from app.services import claims_service

    profile = claims_service.load_profile(settings)
    allowed_emails = {profile["contact"].lower()} if profile["contact"] else set()
    rdap = (seed_signals or {}).get("rdap") or {}
    if rdap.get("abuse_email"):
        allowed_emails.add(rdap["abuse_email"].lower())
    texts = [case.summary, case.notes] + [f"{c.quote}\n{c.note}\n{c.evidence_ref}" for c in case.claims]
    if snapshot is not None:
        texts.append(snapshot.text_excerpt[:1200])
    texts.extend(l.get("quote", "") for l in page.get("legal", []))
    findings = sensitive_scan(texts, allowed_numbers, allowed_emails)
    fails = [f for f in findings if f["severity"] == "fail"]
    _item(items, "C8", "Tidak ada NIK, nomor HP, atau kredensial mentah di dossier",
          "fail" if fails else ("warn" if findings else "pass"),
          "; ".join(f"{f['kind']}: {f['value']}" for f in findings) or "tidak ditemukan")

    # C9 screenshots show URL and time, not reused
    shot_problems = []
    if not case.screenshots:
        shot_problems.append("belum ada screenshot")
    for shot in case.screenshots:
        if not shot.url_shown or shot.taken_at is None:
            shot_problems.append(f"{shot.sha256[:10]}…: URL/waktu yang tampak belum dicatat")
    owners: dict[str, list[str]] = {}
    for other in case_service.list_cases(storage):
        for shot in other.screenshots:
            owners.setdefault(shot.sha256, []).append(f"{other.id}:{shot.domain}")
    reused = [f"{sha[:10]}… dipakai di {', '.join(v)}" for sha, v in owners.items() if len(v) > 1 and any(s.sha256 == sha for s in case.screenshots)]
    shot_problems.extend(reused)
    _item(items, "C9", "Screenshot menampilkan URL dan waktu, tidak diedit, tidak dipakai ulang", "fail" if shot_problems else "pass",
          "; ".join(shot_problems))

    # C10 DEEP_WRITE: never used by this team
    _item(items, "C10", "DEEP_WRITE: perubahan sudah dikembalikan", "na", "tim tidak pernah memakai item DEEP_*")

    # C11 PDF size and text layer
    if latest is None:
        _item(items, "C11", "PDF <=25 MB dan punya text layer", "fail", "dossier belum dibuat")
    else:
        size_ok = latest.get("size", 0) <= dossier_service.MAX_PDF_BYTES
        _item(items, "C11", "PDF <=25 MB dan punya text layer", "pass" if size_ok else "fail",
              f"{latest.get('size', 0) / 1024 / 1024:.1f} MB, {latest.get('pages')} halaman, teks asli (dibuat IWIT)")

    # C12 ticket numbers exact + provider match (L3)
    tickets = [c for c in case.claims if c.item_code in ("ACT_TICKET", "ACT_ADUAN")]
    if not tickets:
        _item(items, "C12", "Nomor tiket/aduan ditulis persis", "na", "tidak ada klaim tiket")
    else:
        issues = [f"{c.item_code} tanpa ref_id" for c in tickets if not c.ref_id.strip()]
        known = " ".join([
            rdap.get("registrar", ""), " ".join((page.get("fingerprint") or {}).get("cdn", [])),
            (page.get("fingerprint") or {}).get("server", ""),
        ]).lower()
        for c in tickets:
            mentioned = [p for p in PROVIDERS if p in f"{c.note} {c.evidence_ref}".lower()]
            if c.item_code == "ACT_TICKET" and mentioned and known.strip() and not any(p in known for p in mentioned):
                issues.append(f"{c.ref_id}: provider {', '.join(mentioned)} tidak cocok dengan data domain ({known.strip()[:80]}) (L3)")
        status = "fail" if any("tanpa ref_id" in i for i in issues) else ("warn" if issues else "pass")
        _item(items, "C12", "Nomor tiket/aduan ditulis persis", status, "; ".join(issues) or "salin persis dari email/situs penyedia")

    # Extra integrity checks
    times = []
    for shot in case.screenshots:
        if shot.taken_at and shot.taken_at > submit_at:
            times.append(f"screenshot {shot.sha256[:10]}… diambil {shot.taken_at:%Y-%m-%d %H:%M}, setelah waktu submit (L2)")
        if shot.taken_at and case.found_at and shot.taken_at < case.found_at - timedelta(minutes=5):
            times.append(f"screenshot {shot.sha256[:10]}… lebih awal dari found_at")
    _item(items, "X1", "Konsistensi waktu: found_at <= bukti <= submit", "fail" if any("setelah" in t for t in times) else ("warn" if times else "pass"),
          "; ".join(times) or "urutan waktu konsisten")
    category_note = ""
    category_status = "pass"
    if snapshot is not None:
        words = snapshot.body_hits.get("Judi Online", [])
        if case.category_claim == "judol" and len(words) < 2:
            category_status, category_note = "warn", "kategori judol tetapi isi halaman hampir tanpa kata judi"
        title = (snapshot.title or "").lower()
        if case.category_claim == "judol" and any(w in title for w in ("berita", "news", "portal", "kompas", "detik")):
            category_status, category_note = "warn", "terlihat seperti portal berita dengan iklan slot: pertimbangkan tidak_yakin"
    seed_ai = storage.candidates.get(seed_candidate) if seed_candidate else None
    if seed_ai is not None and getattr(seed_ai, "ai_category", "") and item_codes.category_claim_for(seed_ai.ai_category) != case.category_claim:
        category_status = "warn"
        category_note = (category_note + "; " if category_note else "") + f"AI menilai kategori '{seed_ai.ai_category}'"
    _item(items, "X2", "Kategori masuk akal", category_status, category_note or case.category_claim)
    if cluster["warnings"]:
        _item(items, "X3", "Peringatan klaster", "warn", " ".join(cluster["warnings"][:3]))

    # X4 tickets claimed = tickets recorded in the abuse log, sent before the submit time (L2)
    from app.services import abuse_service  # local import: abuse_service imports the case services

    if tickets:
        recorded = {r["ticket_number"]: (r, found) for r, found in abuse_service.annotated_for_case(storage, case) if r["ticket_number"]}
        problems, cautions = [], []
        for c in tickets:
            report, found = recorded.get(c.ref_id.strip(), (None, None))
            if report is None:
                cautions.append(f"{c.ref_id or c.item_code}: tidak tercatat di log laporan abuse (catat laporan + nomor tiket persis)")
                continue
            if report["sent_at"] and datetime.fromisoformat(report["sent_at"]) > submit_at:
                problems.append(f"{c.ref_id}: laporan dikirim {report['sent_at'][:16]}, setelah waktu submit (L2): masukkan sebagai update bukti")
            late_shots = [s for s in report["screenshots"] if s.get("taken_at") and datetime.fromisoformat(s["taken_at"]) > submit_at]
            if late_shots:
                problems.append(f"{c.ref_id}: screenshot tiket diambil {late_shots[0]['taken_at'][:16]}, setelah waktu submit (L2)")
            if c.item_code == "ACT_ADUAN" and report["kind"] != "komdigi":
                cautions.append(f"{c.ref_id}: ACT_ADUAN untuk aduan Komdigi/TrustPositif, tetapi laporan ini ke {report['provider']}")
            cautions.extend(f"{c.ref_id}: {issue}" for issue in found["l3"])
            if not report["screenshots"]:
                cautions.append(f"{c.ref_id}: belum ada screenshot tiket (URL/header email dan waktu terlihat)")
        status_x4 = "fail" if problems else ("warn" if cautions else "pass")
        _item(items, "X4", "Tiket cocok dengan log laporan dan terkirim sebelum submit", status_x4,
              "; ".join(problems + cautions) or "semua tiket tercatat dan terkirim sebelum submit")

    errors = sum(1 for i in items if i["status"] == "fail")
    warnings = sum(1 for i in items if i["status"] == "warn")
    return {
        "case_id": case.id,
        "checked_at": now().isoformat(),
        "planned_submit_at": submit_at.isoformat(),
        "ok": errors == 0,
        "errors": errors,
        "warnings": warnings,
        "items": items,
        "reminder": "Submit di platform resmi dilakukan manusia; app hanya menyiapkan dan memeriksa.",
    }
