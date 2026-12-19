"""Write review.md: flagged records that nobody has approved yet, each beside its report text.

Usage: python -m storm.review [--approve SD-0001,SD-0002] [--spot-checks N]
"""
import argparse
import hashlib
import json
import random
import re

from .data import ROOT, load_records, load_reports
from .extract import LOG_JSONL, OVERRIDES_JSON, _load_overrides
from .schema import damaged_items
from .validate import possible_misses

APPROVED_JSON = ROOT / "approved.json"


def fingerprint(rec: dict) -> str:
    """Hash of the reviewed values and quotes (not the summary): a changed record needs a new look."""
    body = {k: v for k, v in rec.items() if k != "summary"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def approve(ids: list[str], records: dict, approved: dict) -> dict:
    """Return `approved` ({id: fingerprint}) plus these ids at their current values."""
    unknown = [i for i in ids if i not in records]
    if unknown:
        raise ValueError(f"no record for {', '.join(unknown)}")
    return dict(sorted({**approved, **{i: fingerprint(records[i]) for i in ids}}.items()))


def flags(rec: dict, text: str, notes: list[str], county: str = "", settled: set[str] = frozenset()) -> list[str]:
    """`settled`: fields a person already decided in overrides.json, including decisions to leave them empty."""
    out = [f"{field} is empty but the text mentions it" for field in possible_misses(rec, text) if field not in settled]
    if rec["event_type"]["value"] is None and "event_type" not in settled:
        out.append("event_type is empty")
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
            lines.append(f"- damaged: " + (", ".join(f"{d['value']} (\"{d['quote']}\")" for d in damaged_items(v)) or "—"))
        elif v["value"] is not None:
            lines.append(f"- {k}: **{v['value']}** — \"{v['quote']}\"")
    lines += [f"- summary: {rec['summary']}", "", "---", ""]
    return "\n".join(lines)


def build_review(records: dict, reports: dict, notes: dict, approved: dict | None = None,
                 spot_checks: int = 0, settled: dict | None = None) -> tuple[str, int]:
    approved, settled = approved or {}, settled or {}
    flagged, clean, done = [], [], 0
    for rid, rec in records.items():
        if approved.get(rid) == fingerprint(rec):
            done += 1
            continue
        rep = reports[rid]
        f = flags(rec, rep["text"], notes.get(rid, []), rep.get("county", ""), settled.get(rid, set()))
        (flagged if f else clean).append((rid, f))
    spot = random.Random(0).sample(clean, min(spot_checks, len(clean)))
    extra = f" + {len(spot)} spot checks" if spot else ""
    parts = [f"# Review list\n\n{len(flagged)} flagged{extra} out of {len(records)} records "
             f"({done} already approved, not shown).\n"]
    parts += [_fmt(rid, records[rid], reports[rid], f) for rid, f in flagged]
    parts += [_fmt(rid, records[rid], reports[rid], ["spot check"]) for rid, _ in spot]
    return "\n".join(parts), len(flagged)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--approve", default="", help="comma-separated ids to mark as approved")
    ap.add_argument("--spot-checks", type=int, default=0, help="also list N random unflagged records")
    args = ap.parse_args()
    records = load_records()
    approved = json.loads(APPROVED_JSON.read_text(encoding="utf-8")) if APPROVED_JSON.exists() else {}
    ids = [i.strip() for i in args.approve.split(",") if i.strip()]
    if ids:
        approved = approve(ids, records, approved)
        APPROVED_JSON.write_text(json.dumps(approved, indent=1) + "\n", encoding="utf-8")
    notes = {}
    if LOG_JSONL.exists():
        for line in LOG_JSONL.read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            notes[e["id"]] = e["notes"]
    settled = {rid: {o["field"] for o in os_} for rid, os_ in _load_overrides(OVERRIDES_JSON).items()}
    md, n = build_review(records, load_reports(), notes, approved, args.spot_checks, settled)
    (ROOT / "review.md").write_text(md, encoding="utf-8")
    print(f"review.md: {n} flagged records, {len(approved)} approved")


if __name__ == "__main__":
    main()
