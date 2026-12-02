"""Draft of the competition write-up (Markdown, in Indonesian).

The top three teams must hand in a write-up. This builds a factual first draft
from the team's own data - results, methodology, sources, statistics, timeline,
rejection reasons, compliance - with clearly marked places for the team to add
their own narrative. Numbers come straight from the CSV tables.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from app.models.candidate import Candidate
from app.models.common import now
from app.models.enums import AIVerdict, OfficialStatus
from app.models.research_source import ResearchSource
from app.models.submission import Submission
from app.models.team import TeamMember
from app.services.csv_storage import Storage
from app.services.scoring_engine import compute_score, daily_timeline
from app.services.team_service import performance

TODO = "_[Lengkapi oleh tim]_"


def _table(headers: list[str], rows: list[list[object]]) -> str:
    if not rows:
        return "_Belum ada data._\n"
    def cell(value: object) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def _pct(part: int, whole: int) -> str:
    return f"{part / whole * 100:.1f}%" if whole else "-"


def build_markdown(storage: Storage, team_name: str = "") -> str:
    tz = storage.settings.tz
    candidates: list[Candidate] = storage.candidates.view().models  # type: ignore[assignment]
    submissions: list[Submission] = sorted(storage.submissions.view().models, key=lambda s: (s.submitted_at, s.id))  # type: ignore[arg-type]
    members: list[TeamMember] = storage.team_members.view().models  # type: ignore[assignment]
    sources: list[ResearchSource] = storage.research_sources.view().models  # type: ignore[assignment]
    score = compute_score(submissions)

    def local(dt: datetime | None) -> str:
        return dt.astimezone(tz).strftime("%d %b %Y %H:%M:%S") if dt else "-"

    decided = score.valid + score.rejected + score.duplicate
    by_category = Counter(c.category for c in candidates)
    site_checked = [c for c in candidates if c.site_status]
    ai_assessed = [c for c in candidates if c.ai_verdict]
    by_site = Counter(c.site_status.value for c in site_checked if c.site_status)
    by_verdict = Counter(c.ai_verdict.value for c in ai_assessed if c.ai_verdict)
    reasons = Counter((s.rejection_reason or "(tanpa alasan)").strip() for s in submissions if s.official_status is OfficialStatus.REJECTED)
    first_sub = submissions[0].submitted_at if submissions else None
    last_sub = submissions[-1].submitted_at if submissions else None

    # How well the AI's advice matched the organizers' decisions (decided entries only).
    candidate_by_id = {c.id: c for c in candidates}
    ai_rows = []
    for verdict in AIVerdict:
        linked = [
            s for s in submissions
            if s.official_status is not OfficialStatus.PENDING
            and (c := candidate_by_id.get(s.candidate_id)) is not None and c.ai_verdict is verdict
        ]
        if linked:
            valid = sum(1 for s in linked if s.official_status is OfficialStatus.VALID)
            ai_rows.append([verdict.value, len(linked), valid, _pct(valid, len(linked))])

    title = f"# Write-up Hackathon Berantas Web Ilegal — {team_name or '[Nama Tim]'}"
    out: list[str] = [
        title,
        "",
        f"_Draf dibuat otomatis oleh IWIT pada {local(now())} ({storage.settings.timezone}). "
        "Semua angka diambil dari catatan tim; bagian bertanda “Lengkapi oleh tim” perlu diisi._",
        "",
        "## 1. Ringkasan",
        "",
        _table(
            ["Metrik", "Nilai"],
            [
                ["Poin terkonfirmasi (entri Valid)", score.total_points],
                ["Total entri disubmit", score.total_submissions],
                ["Valid / Ditolak / Duplikat / Menunggu", f"{score.valid} / {score.rejected} / {score.duplicate} / {score.pending}"],
                ["Tingkat keberhasilan (Valid ÷ sudah dinilai)", _pct(score.valid, decided)],
                ["Kandidat yang diriset", len(candidates)],
                ["Submit pertama – terakhir", f"{local(first_sub)} – {local(last_sub)}"],
                [
                    "Waktu submit poin terakhir (tie-break)",
                    local(score.last_valid_submission.submitted_at) if score.last_valid_submission else "-",
                ],
            ],
        ),
        TODO + " — 2–3 kalimat tentang pendekatan dan hasil utama tim.",
        "",
        "## 2. Tim",
        "",
        _table(
            ["Nama", "Peran", "Fokus kategori", "Kandidat", "Submit", "Valid", "Poin"],
            [
                [r.name, next((m.role for m in members if m.id == r.member_id), "-"),
                 next((m.assigned_category for m in members if m.id == r.member_id), "") or "-",
                 r.stats.candidates, r.stats.submissions, r.stats.valid, r.stats.points]
                for r in performance(storage, candidates, submissions, score)
            ],
        ),
        "## 3. Metodologi",
        "",
        "Alur kerja tim untuk setiap situs:",
        "",
        "1. **Penemuan** — mengumpulkan domain dari sumber publik yang sah (mesin pencari, laporan resmi, berita, "
        "pesan spam yang diterima, log Certificate Transparency). URL diekstrak dan dinormalisasi otomatis sesuai "
        "aturan bentuk catat panitia, lalu dicek duplikasinya terhadap catatan tim.",
        "2. **Cek situs pasif** — halaman depan dibuka satu kali (satu permintaan GET, maksimal 5 redirect, tanpa "
        "crawling, tanpa menebak path, tanpa login atau mengisi formulir) untuk memastikan situs aktif dan merekam "
        "judul, teks, dan rantai redirect sebagai bukti.",
        "3. **Triase AI** — model AI (DeepSeek) memberi saran kategori, kemungkinan ilegal, dan draf catatan bukti "
        "berdasarkan snapshot tersebut. AI hanya memberi saran.",
        "4. **Review manusia** — anggota tim memeriksa bukti dan memutuskan status review; status *Approved* / "
        "*Ready to Submit* hanya bisa dipilih setelah bukti terdokumentasi.",
        "5. **Submit manual** — URL disubmit oleh anggota tim lewat form resmi, lalu dicatat beserta jam submit.",
        "",
        f"Cakupan alat bantu: {len(site_checked)} kandidat dicek situsnya, {len(ai_assessed)} dinilai AI.",
        "",
        TODO + " — teknik pencarian yang paling efektif, kata kunci, dan pola yang ditemukan.",
        "",
        "### Sumber riset",
        "",
        _table(
            ["Sumber", "Jenis", "Keterangan"],
            [[s.name, s.source_type.value, s.description or s.url or "-"] for s in sources],
        ),
        "## 4. Statistik",
        "",
        "### Kandidat per kategori",
        "",
        _table(["Kategori", "Jumlah"], [[k, v] for k, v in by_category.most_common()]),
        "### Hasil cek situs",
        "",
        _table(["Status situs", "Jumlah"], [[k, v] for k, v in by_site.most_common()]),
        "### Saran AI",
        "",
        _table(["Verdict AI", "Jumlah"], [[k, v] for k, v in by_verdict.most_common()]),
        "### Kesesuaian saran AI dengan keputusan panitia",
        "",
        _table(["Verdict AI", "Entri sudah dinilai", "Valid", "Persentase Valid"], ai_rows),
        "## 5. Kronologi harian",
        "",
        _table(
            ["Tanggal", "Disubmit", "Valid", "Ditolak", "Duplikat", "Menunggu", "Poin kumulatif"],
            [
                [p.date.isoformat(), p.submitted, p.valid, p.rejected, p.duplicate, p.pending, p.cumulative_points]
                for p in daily_timeline(score.chronology, tz)
            ],
        ),
        "## 6. Alasan penolakan",
        "",
        _table(["Alasan", "Jumlah"], [[k, v] for k, v in reasons.most_common()]),
        TODO + " — pelajaran dari entri yang ditolak dan bagaimana tim menyesuaikan.",
        "",
        "## 7. Kepatuhan dan etika",
        "",
        "- Tidak ada peretasan, pemindaian port, brute force, pengambilalihan akun, atau serangan terhadap layanan apa pun.",
        "- Situs kandidat hanya dibuka secara pasif (satu permintaan ke halaman depan); tidak ada data yang dikirim ke situs tersebut.",
        "- Form submit resmi diisi manual oleh anggota tim; tidak ada otomatisasi terhadap platform kompetisi.",
        "- Data riset disimpan lokal oleh tim; informasi sensitif ditangani sesuai prosedur pelaporan yang aman.",
        "- Pemblokiran adalah kewenangan pihak berwenang; tim hanya melaporkan.",
        "",
        "## 8. Pelajaran dan saran",
        "",
        TODO,
        "",
    ]
    return "\n".join(out)
