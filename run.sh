#!/usr/bin/env bash
# Start Storm Desk: creates a virtualenv, installs dependencies, serves http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"
# the code needs Python 3.10 or newer (macOS's built-in python3 is often 3.9)
find_python() {
  for c in python3.12 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      echo "$c"; return 0
    fi
  done
  return 1
}
if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv -q --python 3.12 .venv
  else
    PY=$(find_python) || {
      echo "Storm Desk needs Python 3.10 or newer (3.12 recommended), and none was found."
      echo "Install it from https://www.python.org/downloads/ (or: brew install python@3.12),"
      echo "or install uv from https://docs.astral.sh/uv/ and run ./run.sh again."
      exit 1
    }
    "$PY" -m venv .venv
  fi
fi
if command -v uv >/dev/null 2>&1; then uv pip install -q --python .venv/bin/python -r requirements.txt
else .venv/bin/python -m pip install -q -r requirements.txt; fi
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env. To ask questions, add your free Groq API key (https://console.groq.com/keys) to GROQ_API_KEY in .env and run ./run.sh again. The table and map work without it."
fi
echo "Storm Desk is starting. Open http://localhost:${PORT:-8000}"
exec .venv/bin/python -m uvicorn storm.api:app --port "${PORT:-8000}"
