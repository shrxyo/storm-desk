"""Measure accuracy, not just consistency.

  records   : score records.jsonl against hand-checked values in eval/gold_records.json (no model calls)
  questions : ask each question in eval/questions.json, run the model's plan and the hand-written
              plan through the same Python code, and compare the answers (1 request per new question,
              0 once its plan is cached)

Run: python -m storm.evaluate [records|questions|all]   (writes eval/results.md)
"""
import json
import sys

from .answer import run_plan
from .data import ROOT, load_records, load_reports
from .llm import LLMError
from .query import clean_plan
from .schema import SCALAR_FIELDS, damaged_items

EVAL_DIR = ROOT / "eval"
GOLD_FILE = EVAL_DIR / "gold_records.json"
QUESTIONS_FILE = EVAL_DIR / "questions.json"
RESULTS_FILE = EVAL_DIR / "results.md"


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= max(0.01, abs(b) * 1e-6)
    if isinstance(a, str) and isinstance(b, str):
        return a.strip().lower() == b.strip().lower()
    return a == b


def score_records(records: dict, gold: dict) -> dict:
    """Per field: correct, wrong (both set, differ), missed (gold set, record empty), extra
    (gold empty, record set). `damaged` is scored per category."""
    fields = {f: {"correct": 0, "wrong": 0, "missed": 0, "extra": 0} for f in SCALAR_FIELDS}
    fields["damaged"] = {"correct": 0, "missed": 0, "extra": 0, "records_exact": 0}
    mismatches, not_extracted, scored = [], [], 0
    for rid, g in gold.items():
        rec = records.get(rid)
        if rec is None:
            not_extracted.append(rid)
            continue
        scored += 1
        for f in SCALAR_FIELDS:
            got, want = rec[f]["value"], g.get(f)
            if got is None and want is None:
                kind = "correct"
            elif got is None:
                kind = "missed"
            elif want is None:
                kind = "extra"
            else:
                kind = "correct" if _same(got, want) else "wrong"
            fields[f][kind] += 1
            if kind != "correct":
                mismatches.append({"id": rid, "field": f, "got": got, "want": want})
        got_d = {d["value"] for d in damaged_items(rec["damaged"])}
        want_d = set(g.get("damaged") or [])
        d = fields["damaged"]
        d["correct"] += len(got_d & want_d)
        d["missed"] += len(want_d - got_d)
        d["extra"] += len(got_d - want_d)
        if got_d == want_d:
            d["records_exact"] += 1
        else:
            mismatches.append({"id": rid, "field": "damaged", "got": sorted(got_d), "want": sorted(want_d)})
    return {"scored": scored, "not_extracted": not_extracted, "fields": fields, "mismatches": mismatches}


def _ids(items) -> list[str]:
    return sorted(x["id"] for x in items)


def eval_questions(questions: list[dict], records: dict, reports: dict, interpret) -> list[dict]:
    """Pass = the model's plan gives the same answer, sources and matching reports as the
    hand-written plan. Both go through the same Python code, so this tests the planning step."""
    states = {r["state"] for r in reports.values()}
    out = []
    for q in questions:
        want = run_plan(clean_plan(q["expect_plan"], states), records, reports)
        try:
            got = run_plan(interpret(q["question"]), records, reports)
        except LLMError as e:
            got = {"answer": f"service error: {e}", "intent": "error", "sources": [], "matches": [], "plan": None}
        passed = got["intent"] == want["intent"]
        if passed and want["intent"] == "search":      # same reports found; answer wording may differ
            passed = _ids(got["matches"]) == _ids(want["matches"])
        elif passed and want["intent"] == "aggregate":  # same number, same sources, same reports
            passed = (got["answer"] == want["answer"] and _ids(got["sources"]) == _ids(want["sources"])
                      and _ids(got["matches"]) == _ids(want["matches"]))
        # unsupported: saying "not in the data" is the whole answer; the model's reason may vary
        out.append({"question": q["question"], "passed": passed, "want_answer": want["answer"],
                    "got_answer": got["answer"], "got_plan": got.get("plan")})
    return out


def _pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f}%" if d else "n/a"


def records_report(result: dict) -> str:
    lines = [f"## Records vs hand-checked values ({result['scored']} reports scored)", ""]
    if result["not_extracted"]:
        lines += [f"Not extracted yet (skipped): {', '.join(result['not_extracted'])}", ""]
    lines += ["| Field | Correct | Wrong | Missed | Extra | Accuracy |", "|---|---|---|---|---|---|"]
    for f in SCALAR_FIELDS:
        s = result["fields"][f]
        total = sum(s.values())
        lines.append(f"| {f} | {s['correct']} | {s['wrong']} | {s['missed']} | {s['extra']} | {_pct(s['correct'], total)} |")
    d = result["fields"]["damaged"]
    lines.append(f"| damaged (categories) | {d['correct']} | – | {d['missed']} | {d['extra']} | "
                 f"{_pct(d['records_exact'], result['scored'])} of records exact |")
    if result["mismatches"]:
        lines += ["", "Mismatches:", ""] + [f"- {m['id']} {m['field']}: got {m['got']!r}, want {m['want']!r}"
                                             for m in result["mismatches"]]
    return "\n".join(lines)


def questions_report(results: list[dict]) -> str:
    n = sum(r["passed"] for r in results)
    lines = [f"## Questions: {n} of {len(results)} give the expected answer", ""]
    for r in results:
        lines.append(f"- {'PASS' if r['passed'] else 'FAIL'}: {r['question']}")
        if not r["passed"]:
            lines += [f"  - expected: {r['want_answer']}", f"  - got: {r['got_answer']}",
                      f"  - model plan: {json.dumps(r['got_plan'])}"]
    return "\n".join(lines)


def main(argv: list[str]) -> None:
    what = argv[0] if argv else "all"
    reports, loaded = load_reports(), load_records()
    parts = ["# Storm Desk evaluation", ""]
    if what in ("records", "all"):
        gold = json.loads(GOLD_FILE.read_text(encoding="utf-8"))["records"]
        parts.append(records_report(score_records(loaded, gold)))
    if what in ("questions", "all"):
        from .api import RECORDS, STATES  # every report, with empty records for any not extracted
        from .query import interpret
        qs = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
        parts += ["", questions_report(eval_questions(qs, RECORDS, reports, lambda q: interpret(q, STATES)))]
    text = "\n".join(parts) + "\n"
    RESULTS_FILE.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main(sys.argv[1:])
