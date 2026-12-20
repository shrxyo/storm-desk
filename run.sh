#!/usr/bin/env bash
# Start Storm Desk: creates a virtualenv, installs dependencies, serves http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null 2>&1; then uv venv -q --python 3.12 .venv; else python3 -m venv .venv; fi
fi
if command -v uv >/dev/null 2>&1; then uv pip install -q --python .venv/bin/python -r requirements.txt
else .venv/bin/python -m pip install -q -r requirements.txt; fi
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env. To ask questions, add your free Groq API key (https://console.groq.com/keys) to GROQ_API_KEY in .env and run ./run.sh again. The table and map work without it."
fi
echo "Storm Desk is starting. Open http://localhost:${PORT:-8000}"
exec .venv/bin/python -m uvicorn storm.api:app --port "${PORT:-8000}"
