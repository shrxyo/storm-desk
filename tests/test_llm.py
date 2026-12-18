import json
import pytest
from storm import llm


class FakeResp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.text = json.dumps(body)
    def json(self):
        return self._body


def ok(content):
    return FakeResp(200, {"choices": [{"message": {"content": content}}]})


@pytest.fixture
def groq(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "model-a")
    monkeypatch.setenv("GROQ_FALLBACK_MODELS", "model-b")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    calls = []
    return calls


def test_groq_json_call_and_cache(groq, monkeypatch):
    def post(url, headers, json, timeout):
        groq.append((url, headers, json))
        return ok('{"answer": 42}')
    monkeypatch.setattr(llm.httpx, "post", post)
    assert llm.call_json("prompt text", {"type": "OBJECT"}, cache_key="k1") == {"answer": 42}
    url, headers, body = groq[0]
    assert "groq.com" in url and headers["Authorization"] == "Bearer test-key"
    assert body["model"] == "model-a" and body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"}
    assert body["messages"][-1]["content"].startswith("prompt text")
    assert llm.call_json("prompt text", {"type": "OBJECT"}, cache_key="k1") == {"answer": 42}
    assert len(groq) == 1  # second call served from cache


def test_groq_rate_limit_falls_back_to_next_model(groq, monkeypatch):
    def post(url, headers, json, timeout):
        groq.append(json["model"])
        return FakeResp(429, {"error": {"message": "rate limit"}}) if json["model"] == "model-a" else ok('{"x": 1}')
    monkeypatch.setattr(llm.httpx, "post", post)
    assert llm.call_json("p", {}) == {"x": 1}
    assert groq[:2] == ["model-a", "model-a"] and groq[-1] == "model-b"


def test_groq_missing_key_raises(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "")
    with pytest.raises(llm.LLMError, match="GROQ_API_KEY"):
        llm.call_json("p", {})


def test_groq_bad_request_raises_without_retry(groq, monkeypatch):
    def post(url, headers, json, timeout):
        groq.append(1); return FakeResp(400, {"error": {"message": "bad"}})
    monkeypatch.setattr(llm.httpx, "post", post)
    with pytest.raises(llm.LLMError):
        llm.call_json("p", {})
    assert len(groq) == 1
