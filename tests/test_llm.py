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


def test_query_models_default_to_small_model(monkeypatch):
    monkeypatch.setenv("QUERY_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_QUERY_MODEL", raising=False)
    monkeypatch.delenv("GROQ_QUERY_FALLBACK_MODELS", raising=False)
    assert llm.query_models() == ["openai/gpt-oss-20b"]
    monkeypatch.setenv("GROQ_QUERY_MODEL", "q-main")
    monkeypatch.setenv("GROQ_QUERY_FALLBACK_MODELS", "q-back")
    assert llm.query_models() == ["q-main", "q-back"]


def test_call_json_models_override_skips_extraction_models(groq, monkeypatch):
    def post(url, headers, json, timeout):
        groq.append(json["model"])
        return FakeResp(429, {"error": {"message": "rate limit"}}) if len(groq) < 3 else ok('{"x": 1}')
    monkeypatch.setattr(llm.httpx, "post", post)
    assert llm.call_json("p", {}, models=["q-model"]) == {"x": 1}
    assert set(groq) == {"q-model"}  # never touches model-a / model-b


def test_cache_file_records_which_model_answered(groq, monkeypatch):
    monkeypatch.setattr(llm.httpx, "post", lambda url, headers, json, timeout: ok('{"a": 1}'))
    assert llm.call_json("p", {}, cache_key="k2") == {"a": 1}
    import json as _j
    assert _j.loads((llm.CACHE_DIR / "k2.json").read_text())["_model"] == "model-a"
    assert llm.call_json("p", {}, cache_key="k2") == {"a": 1}   # served from cache, without the marker
    assert llm.cached_model("k2") == "model-a" and llm.cached_model("missing") is None


def test_daily_limit_fails_fast_without_retries(groq, monkeypatch):
    def post(url, headers, json, timeout):
        groq.append(1)
        return FakeResp(429, {"error": {"message": "Rate limit reached for model `m` on requests per day (RPD): Limit 1000"}})
    monkeypatch.setattr(llm.httpx, "post", post)
    with pytest.raises(llm.LLMError, match="daily limit"):
        llm.call_json("p", {}, models=["m"])
    assert len(groq) == 1


def test_query_provider_defaults_to_llm_provider(monkeypatch):
    monkeypatch.delenv("QUERY_PROVIDER", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    assert llm.query_provider() == "groq"
    monkeypatch.setenv("QUERY_PROVIDER", "Gemini")
    assert llm.query_provider() == "gemini"


def test_gemini_query_models(monkeypatch):
    monkeypatch.setenv("QUERY_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_QUERY_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_QUERY_FALLBACK_MODELS", raising=False)
    assert llm.query_models() == ["gemini-3.8-flash"]
    monkeypatch.setenv("GEMINI_QUERY_MODEL", "g-main")
    monkeypatch.setenv("GEMINI_QUERY_FALLBACK_MODELS", "g-back, g-main")
    assert llm.query_models() == ["g-main", "g-back"]


def test_query_on_gemini_never_calls_groq(groq, monkeypatch):
    """Extraction stays on Groq while page questions go to Gemini."""
    monkeypatch.setenv("QUERY_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_QUERY_MODEL", "g-main")
    monkeypatch.delenv("GEMINI_QUERY_FALLBACK_MODELS", raising=False)
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: pytest.fail("Groq was called"))
    seen = []
    monkeypatch.setattr(llm, "_gemini_json", lambda p, s, models=None: seen.append(models) or {"ok": 1})
    out = llm.call_json("p", {}, cache_key="kq", models=llm.query_models(), provider_name=llm.query_provider())
    assert out == {"ok": 1} and seen == [["g-main"]]
    assert llm.cached_model("kq") == "g-main"
