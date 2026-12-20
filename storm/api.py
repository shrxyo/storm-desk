"""FastAPI app: POST /api/ask, GET /api/records, GET / (the page)."""
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .answer import match_row, run_plan
from .data import ROOT, load_records, load_reports
from .llm import LLMError
from .query import interpret
from .schema import FIELD_ORDER

REPORTS = load_reports()
_loaded = load_records()


def _empty(rid: str) -> dict:
    rec = {k: {"value": None, "quote": None} for k in FIELD_ORDER}
    rec.update(id=rid, damaged={"value": None, "quote": None}, summary="")
    return rec


# every report appears in the app, even if extraction hasn't produced its record yet
RECORDS = {rid: _loaded.get(rid) or _empty(rid) for rid in REPORTS}
STATES = {r["state"] for r in REPORTS.values()}

app = FastAPI(title="Storm Desk")


class Ask(BaseModel):
    question: str


def _error(msg: str) -> dict:
    return {"answer": msg, "intent": "error", "plan": None, "sources": [], "matches": []}


@app.post("/api/ask")
def ask(body: Ask) -> dict:
    q = body.question.strip()
    if not q:
        return _error("Please type a question first.")
    try:
        plan = interpret(q, STATES)
    except LLMError as e:
        return _error(f"Sorry — the question service isn't available right now ({str(e)[:120]}). "
                      "You can still browse all reports below.")
    except Exception:  # e.g. the model returned something odd
        return _error("Sorry — I couldn't work that question out. Please try rephrasing it.")
    try:
        return run_plan(plan, RECORDS, REPORTS)
    except Exception:  # a plan the code can't run is a problem with the question, not a crash
        return _error("Sorry — I couldn't work that question out. Please try rephrasing it.")


@app.get("/api/records")
def records() -> list[dict]:
    return [match_row(RECORDS[rid], REPORTS[rid]) for rid in REPORTS]


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")
