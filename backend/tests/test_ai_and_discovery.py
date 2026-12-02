from __future__ import annotations

import json

import httpx
import pytest

from app.config import Settings
from app.models.enums import AIVerdict
from app.services import ai_service, discovery_service
from app.services.ai_service import AINotConfiguredError, AIServiceError, parse_json_reply


def ai_settings(tmp_path) -> Settings:
    return Settings(data_dir=tmp_path, ai_api_key="test-key", ai_base_url="https://ai.example/v1", ai_model="m1")


def mock_ai(monkeypatch, reply: str | dict, status: int = 200, seen: list | None = None):
    content = reply if isinstance(reply, str) else json.dumps(reply)

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if status != 200:
            return httpx.Response(status, text="nope")
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(ai_service, "http_client", lambda settings: httpx.Client(transport=httpx.MockTransport(handler)))


# ------------------------------------------------------------------------ AI

def test_parse_json_reply_tolerates_wrappers():
    assert parse_json_reply('{"a": 1}') == {"a": 1}
    assert parse_json_reply('<think>hmm {"x":0}</think>\n```json\n{"a": 2}\n```') == {"a": 2}
    assert parse_json_reply('Here you go: {"a": 3} thanks') == {"a": 3}
    with pytest.raises(AIServiceError):
        parse_json_reply("no json here")


def test_assess_sends_request_and_normalizes_reply(tmp_path, monkeypatch):
    seen: list[httpx.Request] = []
    mock_ai(
        monkeypatch,
        {"category": "judi online", "verdict": "Likely Illegal", "confidence": 0.87, "summary": "Situs slot.",
         "indicators": ["slot gacor"], "evidence_notes": "Halaman depan menawarkan deposit slot."},
        seen=seen,
    )
    snapshot = {"status": "Live", "title": "Slot", "text_excerpt": "slot gacor", "keyword_hits": {"Judi Online": ["slot"]}}
    result = ai_service.assess(ai_settings(tmp_path), "slot.id", snapshot)
    assert result.category == "Judi Online"
    assert result.verdict is AIVerdict.LIKELY_ILLEGAL
    assert result.confidence == 87
    assert result.used_site_snapshot is True
    request = seen[0]
    assert str(request.url) == "https://ai.example/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer test-key"
    body = json.loads(request.content)
    assert body["model"] == "m1"
    assert "slot.id" in body["messages"][1]["content"]


def test_assess_without_snapshot_caps_confidence(tmp_path, monkeypatch):
    mock_ai(monkeypatch, {"category": "Pinjol Ilegal", "verdict": "likely_illegal", "confidence": 95, "summary": "x"})
    result = ai_service.assess(ai_settings(tmp_path), "pinjol-cepat.id", None)
    assert result.confidence == 40
    assert result.used_site_snapshot is False


def test_unknown_values_fall_back_safely(tmp_path, monkeypatch):
    mock_ai(monkeypatch, {"category": "Something", "verdict": "maybe", "confidence": "high"})
    result = ai_service.assess(ai_settings(tmp_path), "x.id", {"status": "Live"})
    assert result.verdict is AIVerdict.UNCERTAIN
    assert result.confidence == 0
    assert result.category == "Something"


def test_ai_errors_are_explained(tmp_path, monkeypatch):
    with pytest.raises(AINotConfiguredError):
        ai_service.assess(Settings(data_dir=tmp_path), "x.id", None)
    mock_ai(monkeypatch, {}, status=401)
    with pytest.raises(AIServiceError) as exc:
        ai_service.assess(ai_settings(tmp_path), "x.id", None)
    assert exc.value.code == "ai_auth"
    mock_ai(monkeypatch, {}, status=429)
    with pytest.raises(AIServiceError) as exc:
        ai_service.assess(ai_settings(tmp_path), "x.id", None)
    assert exc.value.code == "ai_rate_limited"


def test_generate_queries_dedupes(tmp_path, monkeypatch):
    mock_ai(monkeypatch, {"queries": [{"query": '"slot gacor"', "note": "a"}, '"slot gacor"', "togel online"]})
    queries = ai_service.generate_queries(ai_settings(tmp_path), "Judi Online")
    assert [q["query"] for q in queries] == ['"slot gacor"', "togel online"]


def test_template_queries_append_keywords():
    queries = ai_service.template_queries("Pinjol Ilegal", "jakarta", 2)
    assert len(queries) == 2 and all(q["query"].endswith("jakarta") for q in queries)


# ----------------------------------------------------------------- discovery

def test_extract_urls_handles_obfuscation_and_noise():
    text = """
    Promo! Kunjungi https://www.SlotGacor88.com/daftar?ref=wa sekarang.
    Link alternatif: gacor99[.]net , maxwin77 (dot) org dan hxxps://bonus-slot.xyz/claim
    lihat juga https://bit.ly/abc123 atau email cs@slotmail.com
    gambar: banner.png script.js, berita di detik.com/artikel.
    """
    urls = discovery_service.extract_urls(text)
    assert "https://www.SlotGacor88.com/daftar?ref=wa" in urls
    assert "gacor99.net" in urls
    assert "maxwin77.org" in urls
    assert "https://bonus-slot.xyz/claim" in urls
    assert "https://bit.ly/abc123" in urls
    assert "detik.com/artikel" in urls
    assert not any("banner.png" in u or "script.js" in u for u in urls)
    assert not any("slotmail.com" in u for u in urls)  # part of an e-mail address


def test_classify_against_team_records(storage):
    from app.services import candidate_service, submission_service
    from app.schemas.candidates import CandidateCreate
    from app.schemas.submissions import SubmissionCreate

    candidate_service.create_candidate(storage, CandidateCreate(original_url="known.id"), "Ani")
    candidate_service.create_candidate(storage, CandidateCreate(original_url="slot.id/promo"), "Ani")
    submission_service.create_submission(storage, SubmissionCreate(submitted_url="sent.id", submitted_by="Ani"), "Ani")

    rows = discovery_service.classify(
        storage,
        ["https://www.Known.id/x", "sent.id", "fresh.id", "fresh.id/again", "bit.ly/zz", "facebook.com/page",
         "dinas.go.id", "slot.id", "m.slot.id", "localhost"],
    )
    by = {r.original: r for r in rows}
    assert by["https://www.Known.id/x"].status == "recorded"  # domain only by default
    assert by["https://www.Known.id/x"].normalized == "known.id"
    assert by["sent.id"].status == "submitted"
    assert by["fresh.id"].status == "new"
    assert "fresh.id/again" not in by  # same domain as a previous line
    assert by["bit.ly/zz"].status == "shortener"
    assert by["facebook.com/page"].status == "ignored"
    assert by["dinas.go.id"].status == "ignored"
    assert by["localhost"].status == "invalid"
    assert [(r.relation, r.normalized_url) for r in by["slot.id"].related] == [("path_variant", "slot.id/promo")]
    assert by["m.slot.id"].related[0].relation == "subdomain_variant"

    with_path = discovery_service.classify(storage, ["https://www.Known.id/x"], keep_path=True)
    assert with_path[0].normalized == "known.id/x" and with_path[0].status == "new"
    assert with_path[0].related[0].relation == "path_variant"


def test_add_candidates_skips_existing_and_repeats(storage):
    created, skipped = discovery_service.add_candidates(
        storage, ["a-slot.id", "https://www.A-Slot.id/", "b-slot.id", "nope"], "Ani", category="Judi Online",
        discovery_source="crt.sh",
    )
    assert [c.normalized_url for c in created] == ["a-slot.id", "b-slot.id"]
    assert [s["url"] for s in skipped] == ["nope"]
    created2, skipped2 = discovery_service.add_candidates(storage, ["b-slot.id", "c-slot.id"], "Ani")
    assert [c.normalized_url for c in created2] == ["c-slot.id"]
    assert skipped2[0]["existing_id"] == created[1].id
    stored = {c.normalized_url: c for c in storage.candidates.view().models}
    assert stored["a-slot.id"].category == "Judi Online" and stored["a-slot.id"].discovery_source == "crt.sh"


def test_ct_search_parses_and_filters(tmp_path, monkeypatch):
    from datetime import date, timedelta

    today = date.today().isoformat()
    old = (date.today() - timedelta(days=400)).isoformat()
    entries = [
        {"name_value": "gacor99.com\n*.gacor99.com", "not_before": today + "T00:00:00"},
        {"name_value": "www.supergacor.net", "not_before": today + "T01:00:00"},
        {"name_value": "oldgacor.org", "not_before": old + "T00:00:00"},
        {"name_value": "unrelated.com", "not_before": today + "T00:00:00"},
    ]
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=entries)

    monkeypatch.setattr(discovery_service, "ct_client", lambda s: httpx.Client(transport=httpx.MockTransport(handler)))
    hosts, dates = discovery_service.ct_search(Settings(data_dir=tmp_path), "gacor", days=30)
    assert set(hosts) == {"gacor99.com", "supergacor.net"}
    assert dates["gacor99.com"] == today
    assert seen[0].url.params["q"] == "%gacor%"


def test_ct_search_rejects_bad_keywords_and_reports_outages(tmp_path, monkeypatch):
    from app.services.errors import BusinessRuleError

    with pytest.raises(BusinessRuleError):
        discovery_service.ct_search(Settings(data_dir=tmp_path), "a b")
    monkeypatch.setattr(
        discovery_service, "ct_client",
        lambda s: httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503))),
    )
    with pytest.raises(discovery_service.CTSearchError):
        discovery_service.ct_search(Settings(data_dir=tmp_path), "gacor")
