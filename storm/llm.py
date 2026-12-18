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
        _client = genai.Client(api_key=key)
    return _client


def model_name() -> str:
    return os.getenv("GEMINI_MODEL", "").strip() or "gemini-2.5-flash"


def call_json(prompt: str, schema: dict, cache_key: str | None = None) -> dict:
    """Ask Gemini for JSON matching `schema`. Cached at cache/<cache_key>.json when a key is given."""
    cache_file = CACHE_DIR / f"{cache_key}.json" if cache_key else None
    if cache_file and cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    from google.genai import errors, types
    client = _get_client()
    config = types.GenerateContentConfig(
        temperature=0, response_mime_type="application/json", response_schema=schema)
    last = None
    for attempt in range(5):
        try:
            resp = client.models.generate_content(model=model_name(), contents=prompt, config=config)
            data = json.loads(resp.text)
            break
        except errors.APIError as e:
            last = e
            if getattr(e, "code", None) not in (429, 500, 502, 503, 504):
                raise LLMError(f"Gemini error {getattr(e, 'code', '')}: {e}") from e
        except (json.JSONDecodeError, TypeError, ValueError) as e:
            last = e
        time.sleep(min(60, 2 ** attempt * 4) + random.random())
    else:
        raise LLMError(f"Gemini failed after retries: {last}")

    if cache_file:
        CACHE_DIR.mkdir(exist_ok=True)
        cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data
