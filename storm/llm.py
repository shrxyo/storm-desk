"""Gemini JSON calls with retry and an optional on-disk cache."""
import json
import os
import random
import time
from pathlib import Path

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


def call_json(prompt: str, schema: dict, cache_key: str | None = None) -> dict:
    """Ask Gemini for JSON matching `schema`. Cached at cache/<cache_key>.json when a key is given."""
    cache_file = CACHE_DIR / f"{cache_key}.json" if cache_key else None
    if cache_file and cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    from google.genai import errors
    client = _get_client()
    config = _config(schema)
    names = models()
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

    if cache_file:
        CACHE_DIR.mkdir(exist_ok=True)
        cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data
