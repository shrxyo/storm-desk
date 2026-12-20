"""Gemini and Groq JSON calls with retry and an optional on-disk cache."""
import json
import os
import random
import time
from pathlib import Path

import httpx

from dotenv import load_dotenv

from .data import ROOT

load_dotenv(ROOT / ".env")
CACHE_DIR = ROOT / "cache"
_client = None


class LLMError(RuntimeError):
    pass


def _get_client():
    global _client
    if _client is None:
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not key:
            raise LLMError("no Gemini API key set (add GEMINI_API_KEY to .env)")
        from google import genai
        from google.genai import types
        # a hard per-request limit so an overloaded model can't hang the run
        _client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=120_000))
    return _client


def model_name() -> str:
    return os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.8-flash"


def models() -> list[str]:
    """Main model first, then fallbacks tried when it is overloaded (503/504)."""
    extra = [m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "").split(",") if m.strip()]
    return [model_name()] + [m for m in extra if m != model_name()]


def _config(schema: dict):
    from google.genai import types
    kw = dict(temperature=0, response_mime_type="application/json", response_schema=schema)
    level = os.getenv("GEMINI_THINKING", "low").strip()
    if level:
        kw["thinking_config"] = types.ThinkingConfig(thinking_level=level)
    return types.GenerateContentConfig(**kw)


def provider() -> str:
    return os.getenv("LLM_PROVIDER", "gemini").strip().lower() or "gemini"


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
RETRYABLE = (429, 500, 502, 503, 504)


def _groq_models() -> list[str]:
    main = os.getenv("GROQ_MODEL", "").strip() or "openai/gpt-oss-120b"
    extra = [m.strip() for m in (os.getenv("GROQ_FALLBACK_MODELS") or "qwen/qwen3.8-27b").split(",") if m.strip()]
    return [main] + [m for m in extra if m != main]


def extraction_models() -> list[str]:
    """Extraction uses the main Groq model only (user ruling: every report on the same model)."""
    return _groq_models()[:1]


def query_provider() -> str:
    """Provider for page questions (QUERY_PROVIDER), so they can run on a different
    service from extraction. Defaults to LLM_PROVIDER."""
    return os.getenv("QUERY_PROVIDER", "").strip().lower() or provider()


def query_models() -> list[str]:
    """Models for turning questions into plans: kept apart from the extraction models so
    questions don't spend the extraction model's daily quota."""
    if query_provider() == "gemini":
        main = os.getenv("GEMINI_QUERY_MODEL", "").strip() or "gemini-3.8-flash"
        extra_env = "GEMINI_QUERY_FALLBACK_MODELS"
    else:
        main = os.getenv("GROQ_QUERY_MODEL", "").strip() or "openai/gpt-oss-20b"
        extra_env = "GROQ_QUERY_FALLBACK_MODELS"
    extra = [m.strip() for m in os.getenv(extra_env, "").split(",") if m.strip()]
    return [main] + [m for m in extra if m != main]


def _groq_json(prompt: str, schema: dict, models: list[str] | None = None) -> dict:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise LLMError("no Groq API key set (add GROQ_API_KEY to .env)")
    names = models or _groq_models()
    last = None
    for attempt in range(6):
        model = names[min(attempt // 2, len(names) - 1)]  # two tries per model, then fall back
        body = {
            "model": model, "temperature": 0, "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Reply with a single JSON object only."},
                {"role": "user", "content": prompt + "\n\nJSON schema of the reply: " + json.dumps(schema)},
            ],
        }
        try:
            r = httpx.post(GROQ_URL, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=120)
        except httpx.HTTPError as e:
            last = e
        else:
            if r.status_code == 200:
                try:
                    return json.loads(r.json()["choices"][0]["message"]["content"]), model
                except (KeyError, IndexError, TypeError, json.JSONDecodeError) as e:
                    last = e
            elif r.status_code == 429 and "per day" in r.text and len(names) == 1:
                raise LLMError(f"daily limit reached for {model}; try again after Groq's daily reset")
            elif r.status_code in RETRYABLE:
                last = f"{r.status_code} {r.text[:200]}"
            else:
                raise LLMError(f"Groq error {r.status_code}: {r.text[:200]}")
        time.sleep(min(30, 2 ** attempt * 2) + random.random())
    raise LLMError(f"Groq failed after retries: {str(last)[:200]}")


def call_json(prompt: str, schema: dict, cache_key: str | None = None,
              models: list[str] | None = None, provider_name: str | None = None) -> dict:
    """Ask a provider (`provider_name`, else LLM_PROVIDER=gemini|groq) for JSON matching `schema`.
    Cached at cache/<cache_key>.json when a key is given. `models` overrides that provider's model list."""
    cache_file = CACHE_DIR / f"{cache_key}.json" if cache_key else None
    if cache_file and cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        data.pop("_model", None)
        return data
    if (provider_name or provider()) == "groq":
        data, model = _groq_json(prompt, schema, models)
    else:
        model = (models or [model_name()])[0]
        data = _gemini_json(prompt, schema, models)
    if cache_file:
        CACHE_DIR.mkdir(exist_ok=True)
        cache_file.write_text(json.dumps({**data, "_model": model}, ensure_ascii=False), encoding="utf-8")
    return data


def cached_model(cache_key: str) -> str | None:
    """Which model produced a cached answer (None if not cached or cached before this was recorded)."""
    f = CACHE_DIR / f"{cache_key}.json"
    return json.loads(f.read_text(encoding="utf-8")).get("_model") if f.exists() else None


def _gemini_json(prompt: str, schema: dict, model_list: list[str] | None = None) -> dict:
    from google.genai import errors
    client = _get_client()
    config = _config(schema)
    names = model_list or models()
    last = None
    for attempt in range(6):
        model = names[min(attempt // 2, len(names) - 1)]  # two tries per model, then fall back
        try:
            resp = client.models.generate_content(model=model, contents=prompt, config=config)
            data = json.loads(resp.text)
            break
        except errors.APIError as e:
            last = e
            if getattr(e, "code", None) not in (429, 500, 502, 503, 504):
                raise LLMError(f"Gemini error {getattr(e, 'code', '')}: {e}") from e
        except (json.JSONDecodeError, TypeError, ValueError) as e:
            last = e
        except Exception as e:  # network timeouts etc.
            last = e
        time.sleep(min(30, 2 ** attempt * 2) + random.random())
    else:
        raise LLMError(f"Gemini failed after retries: {str(last)[:200]}")
    return data
