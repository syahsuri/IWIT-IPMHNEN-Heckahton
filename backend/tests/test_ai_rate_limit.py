"""Netra limits: 30 requests/minute per key; 429 = wait and retry; every call is logged (no prompts, no key)."""

from __future__ import annotations

import json

import httpx
import pytest

from app.config import Settings
from app.services import ai_service

REPLY = {"choices": [{"message": {"content": json.dumps({"queries": ["a"]})}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


@pytest.fixture
def clock(monkeypatch):
    state = {"t": 1000.0, "slept": []}
    monkeypatch.setattr(ai_service, "monotonic", lambda: state["t"])

    def fake_sleep(seconds):
        state["slept"].append(seconds)
        state["t"] += seconds

    monkeypatch.setattr(ai_service, "sleep", fake_sleep)
    ai_service.limiter.reset()
    yield state
    ai_service.limiter.reset()


def settings(tmp_path, **kw) -> Settings:
    return Settings(data_dir=tmp_path, ai_api_key="secret-key", **kw)


def use(monkeypatch, handler):
    monkeypatch.setattr(ai_service, "http_client", lambda s: httpx.Client(transport=httpx.MockTransport(handler)))


def test_defaults_point_to_netra():
    s = Settings()
    assert s.ai_base_url == "https://api.netra.sh/v1"
    assert s.ai_model == "deepseek/deepseek-v4.1-flash:uncensored"
    assert s.ai_rpm <= 30
    assert ai_service.ai_used_label(s) == "deepseek/deepseek-v4.1-flash:uncensored via api.netra.sh"


def test_requests_per_minute_are_limited(tmp_path, monkeypatch, clock):
    use(monkeypatch, lambda r: httpx.Response(200, json=REPLY))
    s = settings(tmp_path, ai_rpm=3)
    for _ in range(4):
        ai_service.chat_json(s, "sys", "user", task="queries")
    assert clock["slept"] and abs(sum(clock["slept"]) - 60) < 0.01  # the 4th call waited for the window


def test_429_is_retried_then_logged(tmp_path, monkeypatch, clock):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) < 3:
            return httpx.Response(429, headers={"retry-after": "2"})
        return httpx.Response(200, json=REPLY)

    use(monkeypatch, handler)
    s = settings(tmp_path)
    assert ai_service.chat_json(s, "sys", "user", task="queries", subject="Judi Online") == {"queries": ["a"]}
    assert len(calls) == 3 and clock["slept"] == [2.0, 2.0]
    rows = ai_service.usage_rows(s)
    assert len(rows) == 1 and rows[0]["ok"] == "1" and rows[0]["attempts"] == "3" and rows[0]["task"] == "queries"
    assert rows[0]["prompt_tokens"] == "10"
    text = (tmp_path / ai_service.USAGE_FILE).read_text(encoding="utf-8")
    assert "secret-key" not in text and "user" not in text.split("\n", 1)[1]  # no key, no prompt


def test_429_gives_up_after_retries(tmp_path, monkeypatch, clock):
    use(monkeypatch, lambda r: httpx.Response(429))
    s = settings(tmp_path, ai_max_retries=2)
    with pytest.raises(ai_service.AIServiceError) as err:
        ai_service.chat_json(s, "sys", "user", task="assess")
    assert err.value.code == "ai_rate_limited"
    rows = ai_service.usage_rows(s)
    assert rows[-1]["ok"] == "0" and rows[-1]["error_code"] == "ai_rate_limited" and rows[-1]["attempts"] == "3"


def test_usage_summary(tmp_path, monkeypatch, clock):
    use(monkeypatch, lambda r: httpx.Response(200, json=REPLY))
    s = settings(tmp_path)
    ai_service.chat_json(s, "sys", "u", task="assess")
    ai_service.chat_json(s, "sys", "u", task="queries")
    summary = ai_service.usage_summary(s)
    assert summary["ok"] == 2 and summary["by_task"] == {"assess": 1, "queries": 1}
    assert summary["ai_used"].endswith("via api.netra.sh")
