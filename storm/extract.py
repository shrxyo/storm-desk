"""Extract one validated record per report into records.jsonl.

Usage: python -m storm.extract [--ids SD-0001,SD-0002] [--limit N] [--rpm 10]
"""
import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import llm
from .data import RECORDS_JSONL, ROOT, load_reports
from .schema import DAMAGE_CATEGORIES, EVENT_TYPES, FIELD_ORDER
from .validate import possible_misses, validate_record

LOG_JSONL = ROOT / "validation_log.jsonl"
OVERRIDES_JSON = ROOT / "overrides.json"
PROMPT_VERSION = "v4"  # bump to invalidate cached model answers after prompt changes


def _pair(value_type: str, enum: list[str] | None = None) -> dict:
    value = {"type": value_type, "nullable": True}
    if enum:
        value["enum"] = enum
    return {"type": "OBJECT", "nullable": False,
            "properties": {"value": value, "quote": {"type": "STRING", "nullable": True}},
            "required": ["value", "quote"]}


RECORD_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "event_type": _pair("STRING", EVENT_TYPES),
        "deaths": _pair("INTEGER"),
        "injuries": _pair("INTEGER"),
        "property_damage_usd": _pair("NUMBER"),
        "hail_size_in": _pair("NUMBER"),
        "wind_speed_mph": _pair("INTEGER"),
        "tornado_rating": _pair("STRING", ["EF0", "EF1", "EF2", "EF3", "EF4", "EF5"]),
        "damaged": {"type": "ARRAY", "items": {
            "type": "OBJECT",
            "properties": {"value": {"type": "STRING", "enum": DAMAGE_CATEGORIES},
                           "quote": {"type": "STRING"}},
            "required": ["value", "quote"]}},
        "summary": {"type": "STRING"},
    },
    "required": FIELD_ORDER[1:],
    "propertyOrdering": FIELD_ORDER[1:],
}

EXAMPLE_TEXT = (
    "Significant wind damage at the Phoenix Zoo in Tempe in the form of approximately a dozen downed "
    "trees and a couple of large zoo light displays blown over. The damage caused the closure of the zoo "
    "for approximately four days with an estimated $300,000 worth of damage. Wind gusts were estimated "
    "upwards of 70 mph. Timing estimated from radar. No injuries reported.")
EXAMPLE_RECORD = {
    "event_type": {"value": "Thunderstorm Wind", "quote": "Significant wind damage at the Phoenix Zoo"},
    "deaths": {"value": None, "quote": None},
    "injuries": {"value": 0, "quote": "No injuries reported."},
    "property_damage_usd": {"value": 300000, "quote": "an estimated $300,000 worth of damage"},
    "hail_size_in": {"value": None, "quote": None},
    "wind_speed_mph": {"value": 70, "quote": "Wind gusts were estimated upwards of 70 mph."},
    "tornado_rating": {"value": None, "quote": None},
    "damaged": [{"value": "trees", "quote": "approximately a dozen downed trees"},
                {"value": "other", "quote": "a couple of large zoo light displays blown over"}],
    "summary": ("Winds of 70 mph or more downed about a dozen trees and light displays at the Phoenix Zoo, "
                "closing it for about four days; damage estimated at $300,000."),
}

RULES = f"""You extract facts from one US storm report (NOAA) into JSON. Use ONLY the report text. Never guess.

Every field except summary is a pair {{"value", "quote"}}.
- "quote" must be copied EXACTLY, character for character, from the report: a short contiguous span (a phrase or one sentence) that states the value. Do not paraphrase, fix typos, or join separate sentences.
- If the report does not state the fact, BOTH value and quote are null. Missing is NOT zero.

Fields:
- event_type: the closest type from this list: {", ".join(EVENT_TYPES)}. Quote the words that show the type.
  Guidance: tornado → Tornado; Thunderstorm Wind when the text mentions a thunderstorm, convection, outflow or downburst, AND for short, localized wind-damage reports (a gust estimate or measurement at one place, radar-estimated timing, a few downed trees/power lines/structures) like the worked example below, whatever the wind speed; High Wind for long-lasting or widespread wind events (e.g. a "severe wind event" across a county, mountain/gradient winds, winds with blowing snow); Strong Wind only for widespread non-thunderstorm wind below 58 mph; rapid flooding from heavy rain, including street/road flooding and high water on roads → Flash Flood; slow river, lake or areal flooding → Flood; snow amounts in a winter storm → Winter Storm or Heavy Snow; dangerously cold temperatures/wind chill → Extreme Cold/Wind Chill.
- deaths: number of people killed, as stated. Number words count ("Three fatalities" → 3). 0 ONLY if the report explicitly says no deaths/fatalities. "No injuries reported" says nothing about deaths → null.
- injuries: number of people injured, as stated. 0 ONLY if the report explicitly says no injuries. Vague amounts ("multiple injuries", "number unknown") → null.
- property_damage_usd: a dollar amount only if the report states one ($ figure), as a plain number ("$2.5 million" → 2500000). "No damage" or no amount → null.
- hail_size_in: LARGEST hail size, in inches. Objects: pea 0.25, penny 0.75, nickel 0.88, quarter 1.00, half dollar 1.25, ping pong 1.50, golf ball 1.75, egg 2.00, tennis ball 2.50, baseball 2.75, softball 4.00, grapefruit 4.00, DVD 4.75. Unknown objects ("giant") → null.
- wind_speed_mph: HIGHEST stated wind speed in mph (gust or sustained, measured or estimated). Knots × 1.15, rounded. Ranges → the highest number. The quote must contain the number and unit.
- tornado_rating: EF0–EF5 only if a rating is stated ("EF-2" → "EF2"). Never infer a rating from damage.
- damaged: list what was damaged, using only these categories: {", ".join(DAMAGE_CATEGORIES)}. One item per category, each with its own exact quote. Barns, grain bins, outbuildings → farm buildings; houses, residences → homes; manufactured homes, trailers, campers used as homes → mobile homes; cars, trucks, trailers → vehicles; power poles/lines → power lines; highways, streets closed or washed out → roads; anything else physical → other. Only PHYSICAL damage the report explicitly states counts. Closures are NOT damage: a road or highway closed because of snow, low visibility or high water → do not list roads. List roads only if the text describes the road itself being damaged (washed out, cracked, covered in debris, collapsed). Empty list if no physical damage is stated.
- summary: one plain-English sentence, at most 30 words.

If the report covers several counties and states figures for each county's portion separately, use the figures for THIS report's county (given below). If several values of the same kind appear for this county, take the highest stated (or the stated total, for deaths/injuries).

Worked example.
Report: {EXAMPLE_TEXT}
Output: {json.dumps(EXAMPLE_RECORD)}
"""


def build_prompt(row: dict) -> str:
    return f"{RULES}\nNow the real report.\nCounty: {row['county']}, State: {row['state']}\nReport: {row['text']}\nOutput:"


def _load_overrides(path) -> dict[str, list[dict]]:
    path = Path(path) if path else None
    if not path or not path.exists():
        return {}
    out: dict[str, list[dict]] = {}
    for o in json.loads(path.read_text(encoding="utf-8")):
        out.setdefault(o["id"], []).append(o)
    return out


def _apply_overrides(draft: dict, overrides: list[dict]) -> dict:
    for o in overrides:
        if o["field"] == "damaged":
            draft["damaged"] = o["value"]  # full list of {value, quote}
        elif o["field"] == "summary":
            draft["summary"] = o["value"]
        else:
            draft[o["field"]] = {"value": o["value"], "quote": o["quote"]}
    return draft


def run(ids=None, limit=None, out_path=RECORDS_JSONL, log_path=LOG_JSONL,
        overrides_path=OVERRIDES_JSON, rpm=10, workers=4) -> list[str]:
    """Extract the chosen reports. Merges into any existing out_path file (CSV order kept).
    Returns the ids that failed (their previous record, if any, is kept)."""
    reports = load_reports()
    wanted = [i for i in reports if (ids is None or i in set(ids))]
    if limit:
        wanted = wanted[:limit]
    overrides = _load_overrides(overrides_path)
    gap = 60.0 / rpm if rpm else 0.0
    lock = threading.Lock()
    next_slot = [time.time()]

    def one(rid: str):
        row = reports[rid]
        key = f"{PROMPT_VERSION}-{rid}"
        if not (llm.CACHE_DIR / f"{key}.json").exists() and gap:
            with lock:  # global pacing across workers
                wait = next_slot[0] - time.time()
                next_slot[0] = max(next_slot[0], time.time()) + gap
            if wait > 0:
                time.sleep(wait)
        draft = llm.call_json(build_prompt(row), RECORD_SCHEMA, cache_key=key, models=llm.extraction_models())
        draft = _apply_overrides(dict(draft), overrides.get(rid, []))
        return validate_record(draft, row["text"], rid)

    old_records = {r["id"]: r for r in _read_jsonl(out_path)}
    old_logs = {r["id"]: r for r in _read_jsonl(log_path)}
    failed = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(one, rid): rid for rid in wanted}
        for n, fut in enumerate(as_completed(futures), 1):
            rid = futures[fut]
            try:
                rec, notes = fut.result()
            except llm.LLMError as e:
                failed.append(rid)
                print(f"[{n}/{len(wanted)}] {rid} FAILED: {str(e)[:120]}", flush=True)
                continue
            old_records[rid] = rec
            misses = possible_misses(rec, reports[rid]["text"])
            old_logs[rid] = {"id": rid, "notes": notes, "possible_misses": misses}
            print(f"[{n}/{len(wanted)}] {rid} {len(notes)} notes, {len(misses)} possible misses", flush=True)

    order = [i for i in reports if i in old_records]
    _write_jsonl(out_path, [old_records[i] for i in order])
    _write_jsonl(log_path, [old_logs[i] for i in order if i in old_logs])
    print(f"wrote {len(order)} records to {out_path}; {len(failed)} failed")
    return sorted(failed, key=list(reports).index)


def _read_jsonl(path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _write_jsonl(path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--rpm", type=float, default=10)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    failed = run(ids=a.ids.split(",") if a.ids else None, limit=a.limit, rpm=a.rpm, workers=a.workers)
    if failed:
        print("failed ids (re-run with --ids):", ",".join(failed))


if __name__ == "__main__":
    main()
