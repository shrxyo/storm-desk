"""Write review.md: records worth a human look, each beside its report text.

Usage: python -m storm.review
"""
import json
import random
import re

from .data import ROOT, load_records, load_reports
from .extract import LOG_JSONL

PATTERNS = {
    "property_damage_usd": r"\$\s?\d",
    "wind_speed_mph": r"\d\s*(mph|miles per hour|knots?|kts?)\b",
    "tornado_rating": r"\bEF[-\s]?[0-5]\b",
    "deaths": r"\b(killed|fatal\w*|died|deaths?)\b",
    "injuries": r"\binjur\w*",
    "hail_size_in": r"(\d+(\.\d+)?\s*inch\w*\s*(diameter|hail)|\bhail\b[^.]{0,60}\b(penny|nickel|quarter|half dollar|ping ?pong|golf ?ball|egg|tennis ball|baseball|softball|grapefruit|dvd)s?)",
}


def flags(rec: dict, text: str, notes: list[str], county: str = "") -> list[str]:
    out = []
    for field, pat in PATTERNS.items():
        if rec[field]["value"] is None and re.search(pat, text, re.I):
            out.append(f"{field} is empty but the text mentions it")
    out += [f"validator: {n}" for n in notes]
    if len(text) > 1500:
        out.append("long report")
    others = {c for c in re.findall(r"(\w+) County portion", text) if c.lower() != county.lower()}
    if others:
        out.append("multi-county")
    return out


def _fmt(rid: str, rec: dict, rep: dict, reasons: list[str]) -> str:
    lines = [f"## {rid} ({rep.get('county', '')}, {rep.get('state', '')})", "",
             "**Why:** " + "; ".join(reasons), "", "> " + rep["text"].replace("\n", "\n> "), ""]
    for k, v in rec.items():
        if k in ("id", "summary"):
            continue
        if k == "damaged":
            lines.append(f"- damaged: " + (", ".join(f"{d['value']} (\"{d['quote']}\")" for d in v) or "—"))
        elif v["value"] is not None:
            lines.append(f"- {k}: **{v['value']}** — \"{v['quote']}\"")
    lines += [f"- summary: {rec['summary']}", "", "---", ""]
    return "\n".join(lines)


def build_review(records: dict, reports: dict, notes: dict) -> tuple[str, int]:
    flagged, clean = [], []
    for rid, rec in records.items():
        rep = reports[rid]
        f = flags(rec, rep["text"], notes.get(rid, []), rep.get("county", ""))
        (flagged if f else clean).append((rid, f))
    spot = random.Random(0).sample(clean, min(10, len(clean)))
    parts = [f"# Review list\n\n{len(flagged)} flagged + {len(spot)} spot checks "
             f"out of {len(records)} records.\n"]
    parts += [_fmt(rid, records[rid], reports[rid], f) for rid, f in flagged]
    parts += [_fmt(rid, records[rid], reports[rid], ["spot check"]) for rid, _ in spot]
    return "\n".join(parts), len(flagged)


def main() -> None:
    notes = {}
    if LOG_JSONL.exists():
        for line in LOG_JSONL.read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            notes[e["id"]] = e["notes"]
    md, n = build_review(load_records(), load_reports(), notes)
    (ROOT / "review.md").write_text(md, encoding="utf-8")
    print(f"review.md: {n} flagged records")


if __name__ == "__main__":
    main()
