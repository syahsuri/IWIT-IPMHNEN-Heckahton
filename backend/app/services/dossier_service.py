"""Dossier PDF generator (T1.9), following handbook Lampiran D (without "akses lebih dalam") plus the
mandatory "Metode" section (handbook 4.2).

* Text layer: real text drawn with an embedded Unicode TrueType font (Arial / Consolas from Windows or
  any font in ``app/data/fonts``); falls back to the core Helvetica font with Latin-1 text.
* ``evidence_page`` = the page where the section holding that item's evidence starts, measured from
  the rendered layout. The claims.json block printed inside the dossier contains those numbers, so the
  document is rendered again until the numbers are stable (sample-dossier L1).
* Footer "Halaman x / N" with the real total (L10).
* Screenshots are downscaled/recompressed so the file stays <= 25 MB; each one shows its sha256, the
  URL and time visible on it.
* Every generated version is archived in ``data/dossiers/<case>/<stamp>_<sha12>.pdf`` with its
  claims.json and never overwritten (handbook Don't #13).
"""

from __future__ import annotations

import hashlib
import io
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from app.config import APP_VERSION, Settings
from app.models.case import Case
from app.models.common import now
from app.services import abuse_service, ai_service, claims_service, cluster_service, effect_service, intel_service, item_codes, raw_archive, score_service, signals_service
from app.services.csv_storage import Storage
from app.services.errors import BusinessRuleError, RecordNotFoundError, StorageError
from app.utils.atomic import atomic_write_bytes

MAX_PDF_BYTES = 25 * 1024 * 1024
MAX_RENDER_PASSES = 5
MAX_TICKET_SHOTS = 4  # ticket / reply screenshots from the abuse log shown in "Tindakan"
MAX_EFFECT_ROWS = 10  # latest effect re-checks shown next to the baseline
FONT_DIRS = (Path(__file__).resolve().parent.parent / "data" / "fonts", Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu"))
FONT_CANDIDATES = {
    "regular": ("DejaVuSans.ttf", "arial.ttf", "segoeui.ttf"),
    "bold": ("DejaVuSans-Bold.ttf", "arialbd.ttf", "segoeuib.ttf"),
    "mono": ("DejaVuSansMono.ttf", "consola.ttf", "cour.ttf"),
    "symbols": ("seguisym.ttf", "DejaVuSans.ttf"),
}

# Section key -> (title, item codes whose evidence lives there). Order = Lampiran D.
SECTIONS: list[tuple[str, str]] = [
    ("cover", "Sampul"),
    ("claims_json", "claims.json"),
    ("active", "Bukti aktif"),
    ("elements", "Elemen judol / konten ilegal"),
    ("cluster", "Klaster"),
    ("payments", "Pembayaran"),
    ("ads", "Iklan, pelacak dan klaim legal"),
    ("actions", "Tindakan"),
    ("method", "Metode"),
    ("closing", "Pernyataan penutup dan kontak"),
]


def section_for(code: str) -> str:
    if code in ("EVID_BASIC", "EVID_ACTIVE", "EVID_FINGERPRINT"):
        return "active"
    if code in ("EVID_KEYWORD", "LINK_ALT"):
        return "elements"
    if code.startswith("KLASTER_"):
        return "cluster"
    if code.startswith("PAY_"):
        return "payments"
    if code.startswith(("ADS_", "LEGAL_")):
        return "ads"
    if code.startswith("ACT_"):
        return "actions"
    return "active"


@dataclass
class DossierData:
    case: Case
    profile: dict[str, Any]
    snapshot: Any
    raw_meta: dict[str, Any] | None
    signals: dict[str, Any] | None
    member_signals: dict[str, dict[str, Any]]
    cluster: dict[str, Any]
    score: dict[str, Any]
    ai_usage: dict[str, Any]
    ai_label: str
    generated_at: datetime
    submission_id: str | None
    abuse_reports: list[dict[str, Any]] = field(default_factory=list)
    effects: dict[str, Any] = field(default_factory=dict)


def gather(storage: Storage, case: Case, submission_id: str | None = None) -> DossierData:
    index = cluster_service._candidate_index(storage)  # noqa: SLF001
    seed_member = next((m for m in case.members if m.role == "seed"), None)
    seed_candidate = (seed_member.candidate_id if seed_member else None) or index.get(case.seed_domain)
    snapshot = intel_service.load_intel(storage, seed_candidate)["site"] if seed_candidate else None
    raw_meta = None
    if snapshot is not None and snapshot.raw_sha256:
        try:
            raw_meta = raw_archive.meta(storage.settings, snapshot.raw_sha256)
        except RecordNotFoundError:
            raw_meta = None
    member_signals: dict[str, dict[str, Any]] = {}
    for member in case.members:
        cid = member.candidate_id or index.get(member.domain)
        data = signals_service.load(storage.settings, cid) if cid else None
        if data:
            member_signals[member.domain] = data
    return DossierData(
        case=case,
        profile=claims_service.load_profile(storage.settings),
        snapshot=snapshot,
        raw_meta=raw_meta,
        signals=member_signals.get(case.seed_domain),
        member_signals=member_signals,
        cluster=cluster_service.evaluate(storage, case),
        score=score_service.case_score(storage, case),
        ai_usage=ai_service.usage_summary(storage.settings, recent=0),
        ai_label=ai_service.ai_used_label(storage.settings),
        generated_at=now(),
        submission_id=submission_id,
        abuse_reports=[r for r in abuse_service.reports_for_case(storage, case.id) if r["sent_at"]],
        effects=effect_service.assess(storage, case),
    )


# ----------------------------------------------------------------- rendering

def _find_font(names: tuple[str, ...]) -> Path | None:
    for folder in FONT_DIRS:
        for name in names:
            path = folder / name
            if path.exists():
                return path
    return None


class _PDF:
    """Thin wrapper over fpdf2 that records where each section starts."""

    def __init__(self, data: DossierData, settings: Settings, image_max_px: int, image_quality: int) -> None:
        from fpdf import FPDF

        outer = self
        self.data = data
        self.settings = settings
        self.image_max_px = image_max_px
        self.image_quality = image_quality
        self.section_pages: dict[str, int] = {}

        class Doc(FPDF):
            def header(self) -> None:  # noqa: D401
                if self.page_no() == 1:
                    return
                outer._font("regular", 8)
                self.set_text_color(110, 110, 110)
                self.cell(0, 5, outer._t(f"Dossier {data.case.seed_domain} | {data.profile['team'] or '-'} | dibuat {data.generated_at:%Y-%m-%d %H:%M %Z}"),
                          new_x="LMARGIN", new_y="NEXT", align="L")
                self.set_text_color(0, 0, 0)
                self.ln(2)

            def footer(self) -> None:  # noqa: D401
                self.set_y(-12)
                outer._font("regular", 8)
                self.set_text_color(110, 110, 110)
                self.cell(0, 6, f"Halaman {self.page_no()} / {{nb}}", align="C")
                self.set_text_color(0, 0, 0)

        self.pdf = Doc(format="A4", unit="mm")
        self.pdf.set_auto_page_break(True, margin=16)
        self.pdf.set_margins(16, 14, 16)
        self.pdf.set_title(f"Dossier {data.case.seed_domain}")
        self.pdf.set_author(data.profile["team"] or "IWIT")
        self.pdf.set_creator(f"IWIT {APP_VERSION}")
        self.unicode = False
        regular = _find_font(FONT_CANDIDATES["regular"])
        if regular is not None:
            try:
                self.pdf.add_font("body", "", str(regular))
                bold = _find_font(FONT_CANDIDATES["bold"]) or regular
                self.pdf.add_font("body", "B", str(bold))
                mono = _find_font(FONT_CANDIDATES["mono"]) or regular
                self.pdf.add_font("mono", "", str(mono))
                symbols = _find_font(FONT_CANDIDATES["symbols"])
                if symbols is not None:
                    self.pdf.add_font("symbols", "", str(symbols))
                    self.pdf.set_fallback_fonts(["symbols"])
                self.unicode = True
            except Exception:  # noqa: BLE001 - fall back to core fonts
                self.unicode = False

    # -- primitives
    def _t(self, text: Any) -> str:
        value = "" if text is None else str(text)
        if self.unicode:
            return value
        return value.encode("latin-1", "replace").decode("latin-1")

    def _font(self, kind: str, size: float) -> None:
        if self.unicode:
            family, style = {"regular": ("body", ""), "bold": ("body", "B"), "mono": ("mono", "")}[kind]
        else:
            family, style = {"regular": ("helvetica", ""), "bold": ("helvetica", "B"), "mono": ("courier", "")}[kind]
        self.pdf.set_font(family, style, size)

    def section(self, key: str, number: int, title: str, codes: list[str]) -> None:
        self.pdf.add_page()
        self.section_pages[key] = self.pdf.page_no()
        self._font("bold", 15)
        self.pdf.multi_cell(0, 8, self._t(f"{number}. {title}"), new_x="LMARGIN", new_y="NEXT", align="L")
        if codes:
            self._font("regular", 9)
            self.pdf.set_text_color(60, 60, 60)
            self.pdf.multi_cell(0, 5, self._t("Bukti untuk item: " + ", ".join(codes)), new_x="LMARGIN", new_y="NEXT", align="L")
            self.pdf.set_text_color(0, 0, 0)
        self.pdf.ln(2)

    def h(self, text: str) -> None:
        self.pdf.ln(1)
        self._font("bold", 11)
        self.pdf.multi_cell(0, 6, self._t(text), new_x="LMARGIN", new_y="NEXT", align="L")

    def p(self, text: str, size: float = 10) -> None:
        self._font("regular", size)
        self.pdf.multi_cell(0, 5, self._t(text), new_x="LMARGIN", new_y="NEXT", align="L")

    def mono(self, text: str, size: float = 8) -> None:
        self._font("mono", size)
        self.pdf.multi_cell(0, 4, self._t(text), new_x="LMARGIN", new_y="NEXT", align="L")

    def kv(self, rows: list[tuple[str, Any]]) -> None:
        self.table(["Field", "Nilai"], [[k, v] for k, v in rows], widths=(45, 133))

    def table(self, head: list[str], rows: list[list[Any]], widths: tuple[float, ...] | None = None, size: float = 8.5) -> None:
        if not rows:
            return
        self._font("regular", size)
        with self.pdf.table(col_widths=widths, text_align="LEFT", line_height=4.6, first_row_as_headings=True) as table:
            row = table.row()
            for cell in head:
                row.cell(self._t(cell))
            for values in rows:
                row = table.row()
                for value in values:
                    row.cell(self._t("-" if value in (None, "") else value))
        self.pdf.ln(2)

    def image(self, path: Path, caption: str, heading: str = "") -> None:
        from PIL import Image

        try:
            with Image.open(path) as img:
                img = img.convert("RGB")
                img.thumbnail((self.image_max_px, self.image_max_px))
                buffer = io.BytesIO()
                img.save(buffer, format="JPEG", quality=self.image_quality, optimize=True)
                width_px, height_px = img.size
        except (OSError, ValueError) as exc:
            self.p(f"[screenshot tidak bisa dibaca: {exc}]")
            return
        usable_w = self.pdf.w - self.pdf.l_margin - self.pdf.r_margin
        w = usable_w
        h = w * height_px / max(width_px, 1)
        max_h = self.pdf.h - 60
        if h > max_h:
            h = max_h
            w = h * width_px / max(height_px, 1)
        if self.pdf.get_y() + h + 12 + (8 if heading else 0) > self.pdf.h - self.pdf.b_margin:
            self.pdf.add_page()  # heading and image stay together
        if heading:
            self.h(heading)
        buffer.seek(0)
        self.pdf.image(buffer, x=self.pdf.l_margin, w=w, h=h)
        self._font("regular", 8)
        self.pdf.multi_cell(0, 4, self._t(caption), new_x="LMARGIN", new_y="NEXT", align="L")
        self.pdf.ln(2)


def _codes_by_section(case: Case) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for claim in case.claims:
        out.setdefault(section_for(claim.item_code), []).append(claim.item_code)
    return out


def _claim_quotes(doc: _PDF, case: Case, codes: list[str]) -> None:
    for claim in case.claims:
        if claim.item_code not in codes:
            continue
        if claim.quote or claim.evidence_ref or claim.note:
            doc.h(f"{claim.item_code}")
            if claim.evidence_ref:
                doc.p(f"Referensi bukti: {claim.evidence_ref}", 9)
            if claim.quote:
                doc.p(f"Kutipan persis dari respons mentah (sha256 {claim.raw_sha256}):", 9)
                doc.mono(claim.quote)
            if claim.note:
                doc.p(claim.note, 9)


def render(storage: Storage, data: DossierData, claims_text: str, image_max_px: int = 1600, image_quality: int = 80) -> tuple[bytes, dict[str, int], int]:
    doc = _PDF(data, storage.settings, image_max_px, image_quality)
    case = data.case
    by_section = _codes_by_section(case)
    tz = storage.settings.tz
    number = 0

    def start(key: str, title: str) -> None:
        nonlocal number
        number += 1
        doc.section(key, number, title, by_section.get(key, []))

    # 1. Cover
    start("cover", f"Sampul: dossier {case.seed_domain}")
    found = case.found_at.astimezone(tz).isoformat(timespec="seconds") if case.found_at else "-"
    doc.kv([
        ("Submission ID", data.submission_id or "(belum ada)"),
        ("Tim", data.profile["team"] or "-"),
        ("Seed domain", case.seed_domain),
        ("Kategori", case.category_claim),
        ("Waktu temuan", found),
        ("Dibuat", data.generated_at.astimezone(tz).isoformat(timespec="seconds")),
    ])
    doc.h("Ringkasan")
    doc.p(case.summary or "-")
    doc.h("Tabel klaim")
    catalog = item_codes.catalog()
    claim_pages = json.loads(claims_text).get("claims", [])
    page_of = {c["item_code"]: c.get("evidence_page") for c in claim_pages}
    doc.table(
        ["Item", "Poin", "Kelas", "Halaman bukti", "Dasar"],
        [[c.item_code, catalog[c.item_code].points if c.item_code in catalog else "?", catalog[c.item_code].cls if c.item_code in catalog else "?",
          page_of.get(c.item_code) or "-", catalog[c.item_code].basis if c.item_code in catalog else ""] for c in case.claims],
        widths=(32, 12, 14, 20, 100),
    )
    est = data.score["claimed"]
    doc.p(f"Estimasi internal: {est['before_cap']:g} poin diklaim, dihitung {est['total']:g} (cap {est['cap']} per klaster). "
          "Penilaian resmi ditentukan panitia.", 9)
    doc.h("Pernyataan integritas")
    doc.p("Seluruh bukti dikumpulkan secara pasif dari halaman publik dan layanan publik (DNS, RDAP, crt.sh). Tim tidak melakukan "
          "pemindaian, menebak path, login, mengirim formulir, atau mengakses sistem tanpa izin; tidak ada klaim akses lebih dalam "
          "(DEEP_*). Screenshot tidak diedit. Nomor tiket ditulis persis seperti diterima. AI dipakai sebagai alat bantu, bukan "
          "penentu skor; kesimpulan diverifikasi oleh anggota tim.", 9)

    # 2. claims.json
    start("claims_json", "claims.json (disalin persis)")
    doc.mono(claims_text, 7.5)

    # 3. Active evidence
    start("active", "Bukti aktif")
    snap = data.snapshot
    if snap is not None:
        doc.kv([
            ("Diperiksa", snap.checked_at.astimezone(tz).isoformat(timespec="seconds")),
            ("URL diminta", snap.requested_url),
            ("URL akhir", snap.final_url or "-"),
            ("Status", f"{snap.status.value} (HTTP {snap.http_status})" + (f" - {snap.note}" if snap.note else "")),
            ("Judul", snap.title or "-"),
            ("Respons mentah", f"sha256 {snap.raw_sha256} ({snap.bytes_read} byte)" if snap.raw_sha256 else "-"),
            ("Rantai redirect", " -> ".join(snap.redirect_chain) if snap.redirect_chain else "-"),
        ])
    headers = ((data.raw_meta or {}).get("fetches") or [{}])[-1].get("headers", {}) if data.raw_meta else {}
    keep = ["server", "content-type", "cf-ray", "x-powered-by", "via", "date", "location"]
    if headers:
        doc.h("Header HTTP (dasar klaim)")
        doc.table(["Header", "Nilai"], [[k, headers[k]] for k in keep if k in headers], widths=(40, 138))
    sig = data.signals or {}
    if sig.get("dns"):
        doc.h("DNS (DNS over HTTPS)")
        doc.table(["Tipe", "Nilai"], [[k, ", ".join(v)] for k, v in sig["dns"].items() if v], widths=(25, 153))
    if sig.get("rdap"):
        r = sig["rdap"]
        doc.h("WHOIS / RDAP")
        doc.kv([("Registrar", r.get("registrar")), ("Abuse e-mail", r.get("abuse_email")),
                ("Terdaftar", (r.get("events") or {}).get("registration")), ("Kedaluwarsa", (r.get("events") or {}).get("expiration")),
                ("Name server", ", ".join(r.get("nameservers", [])))])
    fp = (sig.get("page") or {}).get("fingerprint") or {}
    if fp:
        doc.h("Fingerprint")
        doc.kv([("Server", fp.get("server")), ("CDN", ", ".join(fp.get("cdn", []))), ("Framework", ", ".join(fp.get("frameworks", []))),
                ("Generator", fp.get("generator"))])
    _claim_quotes(doc, case, by_section.get("active", []))
    seed_shots = [s for s in case.screenshots if s.domain == case.seed_domain]
    for shot in seed_shots[:2]:
        doc.image(storage.settings.data_dir / shot.file, _caption(shot, tz), heading="Screenshot utama")

    # 4. Elements
    if snap is not None or by_section.get("elements"):
        start("elements", SECTIONS[3][1])
        if snap is not None:
            words = snap.body_hits.get("Judi Online", []) if case.category_claim == "judol" else sum(snap.body_hits.values(), [])
            doc.p("Kata kunci di isi halaman (bukan judul/nama domain): " + (", ".join(words) or "-"))
            if snap.text_excerpt:
                doc.h("Cuplikan teks terlihat")
                doc.p(snap.text_excerpt[:1200], 9)
        alt = (sig.get("page") or {}).get("link_alt") or {}
        if alt.get("detected"):
            doc.h("Halaman link alternatif")
            doc.p(f"Kutipan: \"{alt.get('quote')}\"; mirror: {', '.join(alt.get('mirror_domains', [])[:20])}", 9)
        _claim_quotes(doc, case, by_section.get("elements", []))

    # 5. Cluster
    if len(case.members) > 1 or by_section.get("cluster"):
        start("cluster", "Klaster")
        cl = data.cluster
        doc.p(f"{cl['domains']} domain; kelas sinyal bersama: {', '.join(cl['classes']) or '-'}; "
              f"kelas kuat: {', '.join(cl['strong_classes']) or '-'}. Dihitung otomatis dari data, bukan diketik.", 9)
        doc.table(
            ["Domain", "Kelas sinyal", "Terhubung", "Diverifikasi"],
            [[d, ", ".join(info["classes"]) or "-", "ya" if info["connected"] else "tidak", "ya" if info["verified"] else "tidak"]
             for d, info in sorted(cl["per_domain"].items())],
            widths=(62, 66, 25, 25),
        )
        if cl["shared_signals"]:
            doc.h("Sinyal bersama")
            doc.table(["Kelas", "Nilai", "Domain"], [[s["class"] + (" (lemah)" if s["weak"] else ""), s["value"], ", ".join(s["domains"])]
                                                     for s in cl["shared_signals"][:40]], widths=(30, 60, 88))
        if cl["warnings"]:
            doc.h("Peringatan metodologis")
            for warning in cl["warnings"]:
                doc.p(f"- {warning}", 9)
        _claim_quotes(doc, case, by_section.get("cluster", []))

    # 6. Payments
    payments = (sig.get("page") or {}).get("payments") or []
    if payments or by_section.get("payments"):
        start("payments", "Pembayaran")
        if payments:
            doc.table(["Instrumen", "Nilai", "Catatan"], [[p["kind"], p["value"], p.get("note", "")] for p in payments[:30]], widths=(30, 80, 68))
        for warning in (sig.get("page") or {}).get("warnings", []):
            doc.p(f"Peringatan: {warning}", 9)
        _claim_quotes(doc, case, by_section.get("payments", []))
        for shot in [s for s in case.screenshots if "deposit" in (s.caption or "").lower() or "bayar" in (s.caption or "").lower()][:3]:
            doc.image(storage.settings.data_dir / shot.file, _caption(shot, tz), heading="Screenshot halaman pembayaran")

    # 7. Ads, trackers, legal
    page = sig.get("page") or {}
    if page.get("ads") or page.get("trackers") or page.get("legal") or by_section.get("ads"):
        start("ads", SECTIONS[6][1])
        if page.get("ads"):
            doc.h("Jaringan iklan")
            doc.table(["Jenis", "Penanda"], [[a["kind"], a["value"]] for a in page["ads"]], widths=(45, 133))
        if page.get("trackers"):
            doc.h("Pelacak")
            doc.table(["Jenis", "ID"], [[t["kind"], t["value"]] for t in page["trackers"][:30]], widths=(45, 133))
        if page.get("redirect_chain"):
            doc.h("Rantai redirect")
            doc.p(" -> ".join(page["redirect_chain"]), 9)
        if page.get("legal"):
            doc.h("Klaim legal di halaman")
            doc.table(["Klaim", "Kutipan"], [[l["value"], l["quote"]] for l in page["legal"]], widths=(35, 143))
        if page.get("apps"):
            doc.h("Aplikasi")
            doc.table(["Jenis", "Nilai"], [[a["kind"], a["value"]] for a in page["apps"]], widths=(35, 143))
        _claim_quotes(doc, case, by_section.get("ads", []))

    # 8. Actions
    if by_section.get("actions"):
        start("actions", "Tindakan")
        doc.table(["Item", "Nomor tiket / aduan", "Catatan"],
                  [[c.item_code, c.ref_id or "-", c.note or c.evidence_ref] for c in case.claims if c.item_code.startswith("ACT_")], widths=(30, 60, 88))
        if data.abuse_reports:
            doc.h("Log laporan abuse")
            doc.table(["Penyedia", "Kanal", "Dikirim", "Tiket", "Status"],
                      [[r["provider"], r["channel"], r["sent_at"][:16].replace("T", " "), r["ticket_number"] or "-", r["status"]]
                       for r in data.abuse_reports], widths=(45, 22, 35, 48, 28))
            ticket_shots = [(r, s) for r in data.abuse_reports for s in r.get("screenshots", [])][:MAX_TICKET_SHOTS]
            for r, s in ticket_shots:
                taken = datetime.fromisoformat(s["taken_at"]).astimezone(tz).isoformat(timespec="minutes") if s.get("taken_at") else "-"
                doc.image(storage.settings.data_dir / s["file"],
                          f"{r['provider']} | tiket {r['ticket_number'] or '-'} | URL tampak: {s.get('url_shown') or '-'} | "
                          f"waktu tampak: {taken} | sha256 {s['sha256']}",
                          heading=f"Bukti laporan {r['id']} ({r['provider']})")
        if data.effects.get("checks"):
            doc.h("Verifikasi efek (sebelum / sesudah)")
            base = data.effects.get("baseline") or {}
            rows = [["baseline saat submit", (data.effects.get("submitted_at") or "-")[:16].replace("T", " "), base.get("site_status") or "-",
                     base.get("http_status") or "-", "-"]] if base else []
            rows += [[c["outcome"], c["checked_at"][:16].replace("T", " "), c["site_status"], c["http_status"] or "-", c["dns"].get("status", "-")]
                     for c in data.effects["checks"][-MAX_EFFECT_ROWS:]]
            doc.table(["Pemeriksaan", "Waktu", "Status situs", "HTTP", "DNS (DoH)"], rows, widths=(40, 35, 38, 25, 40))
        _claim_quotes(doc, case, by_section.get("actions", []))

    # 9. Method (mandatory)
    start("method", "Metode")
    usage = data.ai_usage
    doc.p("Alat: " + ", ".join(json.loads(claims_text).get("tools_used", [])))
    doc.p(f"AI: {data.ai_label} (DeepSeek Uncensored via Netra, wajib menurut handbook 4.2).")
    tasks = ", ".join(f"{k}: {v}" for k, v in sorted((usage.get("by_task") or {}).items())) or "-"
    doc.p(f"Pemakaian AI tercatat di log tim: {usage.get('ok', 0)} permintaan berhasil ({tasks}); "
          f"periode {usage.get('first_at') or '-'} s/d {usage.get('last_at') or '-'}.")
    doc.p("Bagian yang dikerjakan dengan AI: menyusun variasi kata kunci pencarian (queries), menilai awal kategori halaman "
          "(assess) dan merangkum. Semua hasil AI diperiksa manusia; AI tidak menentukan skor, klaim, atau status.")
    doc.p("Pengumpulan bukti: satu permintaan GET ke halaman depan per domain (respons mentah diarsipkan dengan sha256), favicon "
          "yang dirujuk halaman, DNS over HTTPS, RDAP dan crt.sh. Kutipan diambil persis dari respons mentah. Klaster dihitung dari "
          "sinyal per kelas (konten/pelacak, sertifikat, infrastruktur - lemah, APK, pola nama).")

    # 10. Closing
    start("closing", "Pernyataan penutup dan kontak")
    doc.p("Tim menyatakan bukti di atas benar dan dapat direproduksi dari sumber publik pada waktu pemeriksaan. Tim siap menjawab "
          "audit panitia dalam 2x24 jam.")
    doc.kv([("Tim", data.profile["team"] or "-"), ("Kontak", data.profile["contact"] or "-")])

    output = bytes(doc.pdf.output())
    return output, dict(doc.section_pages), doc.pdf.page_no()


def _caption(shot: Any, tz: Any) -> str:
    taken = shot.taken_at.astimezone(tz).isoformat(timespec="minutes") if shot.taken_at else "-"
    return f"{shot.domain} | URL tampak: {shot.url_shown or '-'} | waktu tampak: {taken} | sha256 {shot.sha256}"


def build(storage: Storage, case: Case, submission_id: str | None = None) -> tuple[bytes, dict[str, Any], int]:
    """Render until evidence pages are stable; returns (pdf bytes, claims.json dict, page count)."""
    data = gather(storage, case, submission_id)
    pages: dict[str, int] = {}
    pdf = b""
    claims: dict[str, Any] = {}
    page_count = 0
    for attempt in range(MAX_RENDER_PASSES):
        claims = claims_service.build(storage, case, pages or None, submission_id)
        text = claims_service.dumps(claims)
        quality = (1600, 80)
        pdf, section_pages, page_count = render(storage, data, text, *quality)
        if len(pdf) > MAX_PDF_BYTES:
            pdf, section_pages, page_count = render(storage, data, text, 1100, 60)
        new_pages = {c.item_code: section_pages.get(section_for(c.item_code), 0) for c in case.claims}
        if new_pages == pages:
            break
        pages = new_pages
    else:  # pragma: no cover - layouts converge in 2 passes in practice
        raise BusinessRuleError("The dossier layout did not stabilise; try again.", code="layout_unstable")
    if len(pdf) > MAX_PDF_BYTES:
        raise BusinessRuleError("The dossier is larger than 25 MB even after compressing screenshots; remove some.", code="pdf_too_large")
    return pdf, claims, page_count


# -------------------------------------------------------------------- archive

def _archive_dir(storage: Storage, case_id: str) -> Path:
    return storage.settings.data_dir / "dossiers" / case_id


def generate(storage: Storage, case: Case, actor: str, submission_id: str | None = None) -> dict[str, Any]:
    pdf, claims, page_count = build(storage, case, submission_id)
    validation = claims_service.validate(claims, page_count=page_count)
    sha = hashlib.sha256(pdf).hexdigest()
    stamp = now().strftime("%Y%m%dT%H%M%S")
    folder = _archive_dir(storage, case.id)
    name = f"{stamp}_{sha[:12]}"
    meta = {
        "id": name, "case_id": case.id, "case_version": case.version, "seed_domain": case.seed_domain,
        "generated_at": now().isoformat(), "generated_by": actor, "pdf_sha256": sha, "size": len(pdf), "pages": page_count,
        "claims_sha256": hashlib.sha256(claims_service.dumps(claims).encode("utf-8")).hexdigest(),
        "validation": validation,
    }
    try:
        if (folder / f"{name}.pdf").exists():
            raise StorageError("A dossier with this name already exists; archived versions are never overwritten.")
        atomic_write_bytes(folder / f"{name}.pdf", pdf)
        atomic_write_bytes(folder / f"{name}.claims.json", claims_service.dumps(claims).encode("utf-8"))
        atomic_write_bytes(folder / f"{name}.meta.json", json.dumps(meta, ensure_ascii=False, indent=1).encode("utf-8"))
    except OSError as exc:
        raise StorageError(f"Could not archive the dossier: {exc}") from exc
    return {**meta, "claims": claims}


def list_versions(storage: Storage, case_id: str) -> list[dict[str, Any]]:
    folder = _archive_dir(storage, case_id)
    items = []
    for path in sorted(folder.glob("*.meta.json"), reverse=True) if folder.exists() else []:
        try:
            items.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return items


def version_file(storage: Storage, case_id: str, version_id: str, kind: str) -> Path:
    if not version_id.replace("_", "").isalnum() or kind not in ("pdf", "claims.json"):
        raise RecordNotFoundError("No such dossier version.")
    path = _archive_dir(storage, case_id) / f"{version_id}.{kind}"
    if not path.exists():
        raise RecordNotFoundError("No such dossier version.")
    return path
