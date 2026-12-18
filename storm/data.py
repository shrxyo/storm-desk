"""Load the source CSV and the extracted records."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS_CSV = ROOT / "storm_reports.csv"
RECORDS_JSONL = ROOT / "records.jsonl"


def _float(s: str) -> float | None:
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def load_reports(path=REPORTS_CSV) -> dict[str, dict]:
    """Reports keyed by id, in CSV order. Text is kept exactly as read (no cleanup)."""
    out = {}
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            row["lat"], row["lon"] = _float(row["lat"]), _float(row["lon"])
            out[row["id"]] = row
    return out


def load_records(path=RECORDS_JSONL) -> dict[str, dict]:
    path = Path(path)
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["id"]: r for r in (json.loads(line) for line in f if line.strip())}
