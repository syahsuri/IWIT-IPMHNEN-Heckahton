"""AI assistant (DeepSeek or any OpenAI-compatible chat-completions API).

The assistant only *advises*: it suggests a category, gives a likelihood that a
site is illegal under Indonesian law, drafts evidence notes and suggests search
queries. It never changes a candidate's review status and never decides what
gets submitted - a team member does.

Configure with ``IWIT_AI_API_KEY`` (required), ``IWIT_AI_BASE_URL`` (default
``https://api.deepseek.com``) and ``IWIT_AI_MODEL`` (default ``deepseek-chat``),
as environment variables or in ``backend/.env``.
"""

from __future__ import annotations

import csv
import json
import re
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Callable

import httpx

from app.config import Settings
from app.models.common import now
from app.models.enums import AIVerdict
from app.services.errors import AppError

AI_CATEGORIES = (
    "Judi Online",
    "Pinjol Ilegal",
    "Phishing/Penipuan",
    "Investasi Bodong",
    "Pornografi",
    "Obat/Barang Terlarang",
    "Lainnya (Ilegal)",
    "Tidak Ilegal",
)
_VERDICTS = {
    "likely_illegal": AIVerdict.LIKELY_ILLEGAL,
    "illegal": AIVerdict.LIKELY_ILLEGAL,
    "uncertain": AIVerdict.UNCERTAIN,
    "unclear": AIVerdict.UNCERTAIN,
    "likely_legal": AIVerdict.LIKELY_LEGAL,
    "legal": AIVerdict.LIKELY_LEGAL,
}

ASSESS_SYSTEM_PROMPT = f"""Kamu adalah analis yang membantu tim riset menilai apakah sebuah situs web kemungkinan \
melanggar hukum Indonesia (UU ITE dan aturan terkait): judi online, pinjaman online ilegal (tanpa izin OJK), \
phishing/penipuan, investasi bodong, pornografi, penjualan obat/barang terlarang, dan sejenisnya.

Aturan:
- Kamu hanya memberi SARAN. Keputusan akhir dibuat manusia dan panitia.
- Nilai HANYA dari data yang diberikan (domain, judul, teks halaman, redirect, kata kunci). Jangan mengarang fakta.
- Jika data halaman tidak ada atau situs tidak bisa diakses, nilai dari nama domain saja dan beri confidence rendah (maks 40).
- Situs berita, pemerintah, edukasi, atau yang hanya MEMBAHAS judi/pinjol bukan situs ilegal.
- Halaman blokir ISP/Komdigi (Internet Positif/TrustPositif) berarti situs sudah diblokir; sebutkan itu di ringkasan.

Jawab HANYA dengan satu objek JSON valid, tanpa teks lain, dengan format:
{{"category": salah satu dari {json.dumps(list(AI_CATEGORIES), ensure_ascii=False)},
 "verdict": "likely_illegal" | "uncertain" | "likely_legal",
 "confidence": bilangan bulat 0-100 (seberapa yakin verdict-mu benar),
 "summary": "1-2 kalimat bahasa Indonesia",
 "indicators": ["indikator konkret yang terlihat di data", "..."],
 "evidence_notes": "catatan bukti faktual dan ringkas untuk dokumentasi tim (apa yang terlihat, bukan opini)"}}"""

QUERY_SYSTEM_PROMPT = """Kamu membantu tim riset menemukan situs ilegal (judi online, pinjol ilegal, phishing, \
investasi bodong, dll.) di Indonesia untuk dilaporkan lewat jalur resmi. Buat kueri pencarian untuk mesin pencari \
umum (Google/Bing/DuckDuckGo) yang cenderung memunculkan situs pelaku itu sendiri, bukan berita tentangnya.

Gunakan istilah promosi yang dipakai pelaku (mis. "gacor", "maxwin", "link alternatif", "deposit pulsa", \
"langsung cair", "tanpa BI checking"), operator pencarian (tanda kutip, OR, intitle:, inurl:, site:, minus untuk \
mengecualikan berita), dan variasi bahasa Indonesia/gaul. Jangan sertakan instruksi peretasan.

Jawab HANYA dengan JSON: {"queries": [{"query": "...", "note": "alasan singkat"}]}"""


class AINotConfiguredError(AppError):
    status_code = 503
    code = "ai_not_configured"


class AIServiceError(AppError):
    status_code = 502
    code = "ai_error"


@dataclass(slots=True)
class AIAssessment:
    category: str
    verdict: AIVerdict
    confidence: int
    summary: str
    indicators: list[str] = field(default_factory=list)
    evidence_notes: str = ""
    model: str = ""
    assessed_at: datetime = field(default_factory=now)
    used_site_snapshot: bool = False

    def to_json(self) -> dict:
        data = asdict(self)
        data["verdict"] = self.verdict.value
        data["assessed_at"] = self.assessed_at.isoformat()
        return data

    @classmethod
    def from_json(cls, data: dict) -> AIAssessment:
        values = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        values["verdict"] = AIVerdict(values["verdict"])
        values["assessed_at"] = datetime.fromisoformat(values["assessed_at"])
        return cls(**values)


def http_client(settings: Settings) -> httpx.Client:
    """HTTP client for the AI API (module-level so tests can inject a mock transport)."""
    return httpx.Client(timeout=httpx.Timeout(settings.ai_timeout_seconds, connect=10.0))


def status(settings: Settings) -> dict[str, Any]:
    host = re.sub(r"^https?://", "", settings.ai_base_url).split("/", 1)[0]
    return {"configured": settings.ai_configured, "model": settings.ai_model, "provider": host}


class RateLimiter:
    """Sliding-window limiter shared by every AI call in the process (Netra: 30 RPM per key)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._times: deque[float] = deque()

    def acquire(self, rpm: int) -> None:
        while True:
            with self._lock:
                current = monotonic()
                while self._times and current - self._times[0] >= 60:
                    self._times.popleft()
                if len(self._times) < rpm:
                    self._times.append(current)
                    return
                wait = 60 - (current - self._times[0])
            sleep(max(wait, 0.05))

    def reset(self) -> None:
        with self._lock:
            self._times.clear()


# Module-level so tests can replace the clock and make waits instant.
monotonic: Callable[[], float] = time.monotonic
sleep: Callable[[float], None] = time.sleep
limiter = RateLimiter()

USAGE_FILE = "ai_usage.csv"
USAGE_COLUMNS = ["timestamp", "task", "model", "subject", "ok", "error_code", "latency_ms", "prompt_tokens", "completion_tokens", "attempts"]
_usage_lock = threading.Lock()


def _log_usage(settings: Settings, **row: Any) -> None:
    """Append one line to data/ai_usage.csv (proof of AI use for the dossier "Metode" section).

    Never logs the key or the prompt text."""
    path = settings.data_dir / USAGE_FILE
    try:
        with _usage_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            new = not path.exists()
            with path.open("a", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USAGE_COLUMNS)
                if new:
                    writer.writeheader()
                writer.writerow({k: row.get(k, "") for k in USAGE_COLUMNS})
    except OSError:
        pass  # logging must never break an AI call


def usage_rows(settings: Settings) -> list[dict[str, str]]:
    path = settings.data_dir / USAGE_FILE
    if not path.exists():
        return []
    with _usage_lock, path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def usage_summary(settings: Settings, recent: int = 50) -> dict[str, Any]:
    rows = usage_rows(settings)
    ok = [r for r in rows if r.get("ok") == "1"]
    by_task: dict[str, int] = {}
    for r in ok:
        by_task[r.get("task") or "other"] = by_task.get(r.get("task") or "other", 0) + 1
    return {
        "total": len(rows),
        "ok": len(ok),
        "errors": len(rows) - len(ok),
        "by_task": by_task,
        "models": sorted({r.get("model", "") for r in ok if r.get("model")}),
        "first_at": rows[0]["timestamp"] if rows else None,
        "last_at": rows[-1]["timestamp"] if rows else None,
        "recent": rows[-recent:][::-1],
        "ai_used": ai_used_label(settings),
    }


def ai_used_label(settings: Settings) -> str:
    """The ``ai_used`` string for claims.json, e.g. ``deepseek/...:uncensored via api.netra.sh``."""
    host = re.sub(r"^https?://", "", settings.ai_base_url).split("/", 1)[0]
    return f"{settings.ai_model} via {host}"


def chat_json(
    settings: Settings,
    system: str,
    user: str,
    *,
    max_tokens: int = 900,
    temperature: float = 0.2,
    task: str = "other",
    subject: str = "",
) -> dict:
    """Send one chat request (rate-limited, retried on 429, logged) and parse the JSON object in the reply."""
    if not settings.ai_configured:
        raise AINotConfiguredError(
            "The AI assistant is not configured. Set IWIT_AI_API_KEY (and optionally IWIT_AI_BASE_URL, "
            "IWIT_AI_MODEL) in backend/.env or the environment, then restart the API."
        )
    url = settings.ai_base_url.rstrip("/")
    if not url.endswith("/chat/completions"):
        url += "/chat/completions"
    payload = {
        "model": settings.ai_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {settings.ai_api_key}", "Content-Type": "application/json"}
    started = time.perf_counter()
    attempts = 0
    log = {"task": task, "model": settings.ai_model, "subject": subject[:200]}

    def fail(exc: AIServiceError) -> AIServiceError:
        _log_usage(settings, timestamp=now().isoformat(), ok="0", error_code=exc.code, attempts=attempts,
                   latency_ms=int((time.perf_counter() - started) * 1000), **log)
        return exc

    while True:
        attempts += 1
        limiter.acquire(settings.ai_rpm)
        try:
            with http_client(settings) as client:
                response = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise fail(AIServiceError("The AI service did not answer in time; try again.", code="ai_timeout")) from exc
        except httpx.HTTPError as exc:
            raise fail(AIServiceError(f"Could not reach the AI service: {exc}")) from exc
        if response.status_code == 429 and attempts <= settings.ai_max_retries:
            try:
                wait = float(response.headers.get("retry-after", ""))
            except ValueError:
                wait = 2.0 * attempts
            sleep(max(0.5, min(wait, 30.0)))
            continue
        break
    if response.status_code in (401, 403):
        raise fail(AIServiceError("The AI service rejected the API key (check IWIT_AI_API_KEY).", code="ai_auth"))
    if response.status_code == 429:
        raise fail(AIServiceError("The AI service is rate-limiting requests (30 per minute); wait a moment and retry.", code="ai_rate_limited"))
    if response.status_code >= 400:
        raise fail(AIServiceError(f"The AI service answered HTTP {response.status_code}: {response.text[:300]}"))
    try:
        body = response.json()
        content = body["choices"][0]["message"]["content"] or ""
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise fail(AIServiceError("Unexpected response format from the AI service.")) from exc
    usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
    try:
        data = parse_json_reply(content)
    except AIServiceError as exc:
        raise fail(exc) from exc
    _log_usage(settings, timestamp=now().isoformat(), ok="1", attempts=attempts,
               latency_ms=int((time.perf_counter() - started) * 1000),
               prompt_tokens=usage.get("prompt_tokens", ""), completion_tokens=usage.get("completion_tokens", ""), **log)
    return data


def parse_json_reply(content: str) -> dict:
    """Extract the JSON object from a model reply (tolerates think-blocks and code fences)."""
    text = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL | re.IGNORECASE).strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise AIServiceError("The AI reply contained no JSON object.", code="ai_bad_reply")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise AIServiceError("The AI reply was not valid JSON.", code="ai_bad_reply") from exc
    if not isinstance(data, dict):
        raise AIServiceError("The AI reply was not a JSON object.", code="ai_bad_reply")
    return data


# ------------------------------------------------------------------ features

def build_assessment_prompt(
    normalized_url: str,
    snapshot: dict | None,
    notes: str = "",
) -> str:
    lines = [f"URL (bentuk catat kompetisi): {normalized_url}"]
    if snapshot:
        lines += [
            f"Hasil cek situs: {snapshot.get('status')} {('(' + snapshot['note'] + ')') if snapshot.get('note') else ''}",
            f"HTTP status: {snapshot.get('http_status')}",
            f"URL akhir: {snapshot.get('final_url') or '-'}",
        ]
        if snapshot.get("redirect_chain"):
            lines.append("Rantai redirect: " + " -> ".join(snapshot["redirect_chain"][:6]))
        if snapshot.get("js_redirect"):
            lines.append(f"Redirect via script ke: {snapshot['js_redirect']}")
        lines += [
            f"Judul halaman: {snapshot.get('title') or '-'}",
            f"Meta description: {snapshot.get('description') or '-'}",
        ]
        if snapshot.get("keyword_hits"):
            hits = "; ".join(f"{cat}: {', '.join(words)}" for cat, words in snapshot["keyword_hits"].items())
            lines.append(f"Kata kunci terdeteksi: {hits}")
        if snapshot.get("outbound_domains"):
            lines.append("Domain yang ditautkan: " + ", ".join(snapshot["outbound_domains"][:12]))
        lines.append("Teks halaman (cuplikan):\n" + (snapshot.get("text_excerpt") or "(kosong)")[:3500])
    else:
        lines.append("Data halaman: TIDAK ADA (situs belum dicek). Nilai dari nama domain saja.")
    if notes.strip():
        lines.append("Catatan tim yang sudah ada:\n" + notes.strip()[:1500])
    return "\n".join(lines)


def assess(settings: Settings, normalized_url: str, snapshot: dict | None, notes: str = "") -> AIAssessment:
    data = chat_json(settings, ASSESS_SYSTEM_PROMPT, build_assessment_prompt(normalized_url, snapshot, notes), task="assess", subject=normalized_url)
    return _assessment_from(data, settings.ai_model, used_snapshot=bool(snapshot))


def _assessment_from(data: dict, model: str, used_snapshot: bool) -> AIAssessment:
    category = str(data.get("category") or "").strip()
    match = next((c for c in AI_CATEGORIES if c.casefold() == category.casefold()), None)
    verdict_key = re.sub(r"[\s\-]+", "_", str(data.get("verdict") or "").strip().lower())
    verdict = _VERDICTS.get(verdict_key, AIVerdict.UNCERTAIN)
    raw_confidence = data.get("confidence", 0)
    try:
        value = float(str(raw_confidence).strip().rstrip("%"))
    except (TypeError, ValueError):
        value = 0.0
    if isinstance(raw_confidence, float) and 0 < value < 1:
        value *= 100  # the model answered on a 0-1 scale
    confidence = max(0, min(100, int(round(value))))
    if not used_snapshot:
        confidence = min(confidence, 40)
    indicators = data.get("indicators") or []
    if not isinstance(indicators, list):
        indicators = [str(indicators)]
    return AIAssessment(
        category=match or ("Lainnya (Ilegal)" if verdict is AIVerdict.LIKELY_ILLEGAL else category[:100] or "Lainnya (Ilegal)"),
        verdict=verdict,
        confidence=confidence,
        summary=str(data.get("summary") or "").strip()[:2000],
        indicators=[str(i).strip()[:300] for i in indicators if str(i).strip()][:10],
        evidence_notes=str(data.get("evidence_notes") or "").strip()[:4000],
        model=model,
        used_site_snapshot=used_snapshot,
    )


# Built-in queries used when no AI is configured (and as inspiration otherwise).
QUERY_TEMPLATES: dict[str, list[tuple[str, str]]] = {
    "Judi Online": [
        ('"slot gacor" "link alternatif" -berita -news', "Situs slot sering memasang daftar link alternatif"),
        ('"daftar slot" "deposit pulsa" tanpa potongan', "Istilah pendaftaran dan deposit khas situs slot"),
        ('intitle:"slot gacor hari ini" maxwin', "Judul halaman promosi slot"),
        ('"bonus new member 100" slot', "Promo khas bandar slot"),
        ('"togel online" "bandar terpercaya" -kompas -detik', "Situs bandar togel"),
        ('"rtp live" "slot" "pola gacor"', "Situs info RTP biasanya milik/afiliasi bandar"),
        ('"situs judi bola" "mix parlay" daftar', "Situs taruhan olahraga"),
        ('inurl:slot site:*.blogspot.com OR site:*.wordpress.com gacor', "Blog gratis yang dipakai sebagai doorway"),
        ('"login" "slot88" OR "slot777" OR "zeus" -berita', "Merek slot populer"),
        ('"deposit dana" "deposit ovo" "slot" daftar', "Metode deposit e-wallet"),
    ],
    "Pinjol Ilegal": [
        ('"pinjaman online" "langsung cair" "tanpa bi checking"', "Klaim khas pinjol ilegal"),
        ('"pinjol" "tanpa ktp" OR "hanya ktp" cair 5 menit', "Syarat longgar yang mencurigakan"),
        ('"download apk" pinjaman "cair hari ini" -ojk.go.id', "APK pinjol di luar Play Store"),
        ('"dana cepat" "limit" "tanpa survei" pinjaman -berita', "Promosi pinjaman cepat"),
        ('"pinjaman online" "bunga 0%" "tanpa jaminan" daftar', "Janji bunga tidak wajar"),
    ],
    "Phishing/Penipuan": [
        ('"klaim hadiah" "undian" "bri" OR "bca" OR "mandiri" -berita', "Halaman undian palsu bank"),
        ('"verifikasi akun" "dana" OR "ovo" OR "gopay" login -help', "Login palsu e-wallet"),
        ('"perubahan tarif transfer" bank "setuju" form', "Modus tarif transfer"),
        ('"bansos" "cek penerima" "isi data" -go.id', "Situs bansos palsu (bukan domain go.id)"),
        ('"paket anda" "kurir" "lihat foto paket" apk', "Modus kurir/APK"),
    ],
    "Investasi Bodong": [
        ('"robot trading" "profit harian" "member get member"', "Skema robot trading"),
        ('"investasi" "keuntungan pasti" "per hari" daftar -ojk', "Janji imbal hasil tetap"),
        ('"arisan online" "slot" "jaminan untung"', "Arisan/investasi berantai"),
        ('"mining" "deposit minimal" "withdraw" profit harian usdt', "Skema mining/crypto"),
    ],
    "Pornografi": [
        ('"nonton bokep" "terbaru" streaming', "Situs streaming konten dewasa"),
        ('"video viral" "full" "no sensor" link', "Doorway konten dewasa"),
    ],
}


def template_queries(category: str, keywords: str = "", count: int = 10) -> list[dict[str, str]]:
    pools = [QUERY_TEMPLATES[category]] if category in QUERY_TEMPLATES else list(QUERY_TEMPLATES.values())
    items = [pair for pool in pools for pair in pool]
    extra = keywords.strip()
    result = []
    for query, note in items[:count]:
        result.append({"query": f"{query} {extra}".strip(), "note": note})
    return result


def generate_queries(settings: Settings, category: str, keywords: str = "", count: int = 10) -> list[dict[str, str]]:
    user = (
        f"Kategori: {category or 'campuran (judi online, pinjol ilegal, phishing, investasi bodong)'}\n"
        f"Kata kunci tambahan dari tim: {keywords.strip() or '-'}\n"
        f"Buat {count} kueri yang beragam (variasi istilah, operator, dan sudut pandang)."
    )
    data = chat_json(settings, QUERY_SYSTEM_PROMPT, user, max_tokens=1200, temperature=0.7, task="queries", subject=category)
    raw = data.get("queries") or []
    queries: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, str):
            query, note = item, ""
        elif isinstance(item, dict):
            query, note = str(item.get("query") or ""), str(item.get("note") or "")
        else:
            continue
        query = query.strip()[:300]
        if query and query.casefold() not in seen:
            seen.add(query.casefold())
            queries.append({"query": query, "note": note.strip()[:300]})
    if not queries:
        raise AIServiceError("The AI returned no search queries; try again.", code="ai_bad_reply")
    return queries[:count]
