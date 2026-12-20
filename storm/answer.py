"""Execute a QueryPlan against all records. Python does every calculation; answers come from templates."""
import re

from rank_bm25 import BM25Okapi

from .query import QueryPlan
from .schema import damaged_items

MAX_SEARCH_RESULTS = 25

LABELS = {
    "property_damage_usd": ("property damage", "reported property damage", "doesn't state a dollar amount"),
    "wind_speed_mph": ("wind speed", "wind speed", "doesn't state a wind speed"),
    "hail_size_in": ("hail size", "hail size", "doesn't state a hail size"),
    "deaths": ("deaths", "deaths", "doesn't state a death count"),
    "injuries": ("injuries", "injuries", "doesn't state an injury count"),
}


def fmt(field: str, v) -> str:
    if field == "property_damage_usd":
        return f"${v:,.0f}"
    if field == "wind_speed_mph":
        return f"{v:,.0f} mph"
    if field == "hail_size_in":
        return f"{v:.2f} inches"
    return f"{v:,.1f}".rstrip("0").rstrip(".")


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _tokens(s: str) -> list[str]:
    return [_stem(t) for t in re.findall(r"[a-z0-9]+", s.lower())]


def _stem(t: str) -> str:
    """Cut a plural to its singular: tornadoes -> tornado, injuries -> injury, churches -> church."""
    if len(t) <= 3 or not t.endswith("s") or t.endswith("ss"):
        return t
    if t.endswith("ies"):
        return t[:-3] + "y"
    if (t.endswith("oes") and len(t) > 5) or t.endswith(("ches", "shes", "xes", "sses", "zzes")):  # "shoes" stays shoe
        return t[:-2]
    return t[:-1]


def match_row(rec: dict, rep: dict) -> dict:
    row = {k: rep.get(k) for k in ("id", "state", "county", "date", "lat", "lon", "text")}
    for k, v in rec.items():
        if k in ("id",):
            continue
        if k == "damaged":
            row[k] = sorted({d["value"] for d in damaged_items(v)})
        elif k == "summary":
            row[k] = v
        else:
            row[k] = v["value"]
    return row


def _filter(plan: QueryPlan, records: dict, reports: dict, skip_damaged=False) -> list[str]:
    ids = []
    for rid, rec in records.items():
        rep = reports.get(rid, {})
        if plan.event_types and rec["event_type"]["value"] not in plan.event_types:
            continue
        if plan.states and rep.get("state", "").lower() not in {s.lower() for s in plan.states}:
            continue
        if plan.counties and rep.get("county", "").lower() not in {c.lower() for c in plan.counties}:
            continue
        if plan.date_from and rep.get("date", "") < plan.date_from:
            continue
        if plan.date_to and rep.get("date", "") > plan.date_to:
            continue
        if plan.tornado_ratings and rec["tornado_rating"]["value"] not in plan.tornado_ratings:
            continue
        if plan.has and not all((rec[f]["value"] or 0) > 0 for f in plan.has):
            continue
        if plan.damaged and not skip_damaged and not ({d["value"] for d in damaged_items(rec["damaged"])} & set(plan.damaged)):
            continue
        ids.append(rid)
    return ids


def _describe(plan: QueryPlan) -> str:
    bits = []
    if plan.event_types:
        bits.append(" or ".join(plan.event_types))
    if plan.damaged:
        bits.append("damage to " + " or ".join(plan.damaged))
    if plan.has:
        bits.append("with " + " and ".join(LABELS[f][0] for f in plan.has))
    if plan.tornado_ratings:
        bits.append("rated " + " or ".join(plan.tornado_ratings))
    where = plan.counties + plan.states
    if where:
        bits.append("in " + ", ".join(where))
    if plan.date_from or plan.date_to:
        bits.append(f"between {plan.date_from or 'the start of 2025'} and {plan.date_to or 'the end of 2025'}")
    if plan.search_terms:
        bits.append("mentioning " + ", ".join(f'"{t}"' for t in plan.search_terms))
    return "; ".join(bits)


def _paren(desc: str) -> str:
    return f" ({desc})" if desc else ""


def _best_sentence(text: str, terms: set[str]) -> str:
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if not sentences:
        return text
    best = max(sentences, key=lambda s: len(set(_tokens(s)) & terms))
    return best.strip()


def _result(answer: str, plan: QueryPlan, sources: list[dict], matches: list[dict]) -> dict:
    return {"answer": answer, "intent": plan.intent, "plan": plan.to_dict(), "sources": sources, "matches": matches}


def _search(plan: QueryPlan, records: dict, reports: dict) -> dict:
    terms = [t for term in plan.search_terms for t in _tokens(term)]
    # With topic words, a damage category OR a text mention counts (extraction may have missed a category).
    ids = _filter(plan, records, reports, skip_damaged=bool(terms))
    if not terms:
        hits = ids
    else:
        tokset = set(terms)
        docs = [_tokens(reports[i]["text"]) for i in ids]
        scores = BM25Okapi(docs).get_scores(terms) if docs else []
        ranked = []
        for i, rid, doc, score in zip(range(len(ids)), ids, docs, scores):
            by_text = bool(tokset & set(doc))
            by_cat = bool(plan.damaged) and bool({d["value"] for d in damaged_items(records[rid]["damaged"])} & set(plan.damaged))
            if by_text or by_cat:
                ranked.append((by_text, score, -i, rid))
        ranked.sort(reverse=True)
        hits = [r[-1] for r in ranked]
    if not hits:
        return _result(f"No reports match{_paren(_describe(plan))}.", plan, [], [])
    shown = hits[:MAX_SEARCH_RESULTS]
    sources = []
    for rid in shown:
        rec, text = records[rid], reports[rid]["text"]
        quote = None
        if terms and set(terms) & set(_tokens(text)):
            quote = _best_sentence(text, set(terms))
        if quote is None:
            for f in plan.has:
                quote = rec[f]["quote"]
            for d in damaged_items(rec["damaged"]):
                if d["value"] in plan.damaged:
                    quote = d["quote"]
                    break
        if quote is None:
            quote = _best_sentence(text, set())
        sources.append({"id": rid, "quote": quote})
    more = f" Showing the top {len(shown)}." if len(hits) > len(shown) else ""
    answer = f"Found {_plural(len(hits), 'report')}{_paren(_describe(plan))}.{more}"
    return _result(answer, plan, sources, [match_row(records[r], reports[r]) for r in shown])


def _evidence(plan: QueryPlan, rec: dict, text: str) -> str:
    """The report words behind why this report matched: the most specific filter first."""
    for d in damaged_items(rec["damaged"]):
        if d["value"] in plan.damaged:
            return d["quote"]
    for f in plan.has:
        if rec[f]["quote"]:
            return rec[f]["quote"]
    if plan.tornado_ratings and rec["tornado_rating"]["quote"]:
        return rec["tornado_rating"]["quote"]
    return rec["event_type"]["quote"] or _best_sentence(text, set())


def _mentions(plan: QueryPlan, rec: dict, text: str) -> bool:
    """With topic words, a report counts if its text has one of them or it has a wanted damage category (as in search)."""
    terms = {t for term in plan.search_terms for t in _tokens(term)}
    if not terms or terms & set(_tokens(text)):
        return True
    return bool(plan.damaged) and bool({d["value"] for d in damaged_items(rec["damaged"])} & set(plan.damaged))


def _aggregate(plan: QueryPlan, records: dict, reports: dict) -> dict:
    ids = _filter(plan, records, reports, skip_damaged=bool(plan.search_terms))
    ids = [r for r in ids if _mentions(plan, records[r], reports[r]["text"])]
    matches = [match_row(records[r], reports[r]) for r in ids]
    desc = _describe(plan)
    if not ids:
        return _result(f"No reports match{_paren(desc)}.", plan, [], [])
    if plan.operation == "count":
        sources = [{"id": r, "quote": _evidence(plan, records[r], reports[r]["text"])} for r in ids]
        return _result(f"{_plural(len(ids), 'report')} match{'es' if len(ids) == 1 else ''}{_paren(desc)}.", plan, sources, matches)

    field = plan.field
    short, long_label, missing = LABELS[field]
    known = [r for r in ids if records[r][field]["value"] is not None]
    n_missing = len(ids) - len(known)
    if not known:
        return _result(f"None of the {_plural(len(ids), 'matching report')}{_paren(desc)} state {short}, "
                       f"so this can't be calculated from the data.", plan, [], matches)
    values = {r: records[r][field]["value"] for r in known}
    coverage = f"{len(known)} of {_plural(len(ids), 'matching report')}"
    gap = ""
    if n_missing:
        gap = f" {_plural(n_missing, 'report')} {missing if n_missing == 1 else missing.replace('doesn', 'don')}"

    if plan.operation in ("max", "min"):
        target = max(values.values()) if plan.operation == "max" else min(values.values())
        winners = [r for r in known if values[r] == target]
        word = "Highest" if plan.operation == "max" else "Lowest"
        answer = (f"{word} {long_label}: {fmt(field, target)} ({', '.join(winners)}), "
                  f"out of {coverage} that state it{_paren(desc)}.")
        if gap:
            answer += gap + "."
        sources = [{"id": r, "quote": records[r][field]["quote"]} for r in winners]
        return _result(answer, plan, sources, matches)

    total = sum(values.values())
    sources = [{"id": r, "quote": records[r][field]["quote"]} for r in known]
    if plan.operation == "sum":
        answer = f"Total {long_label}: {fmt(field, total)}, from {coverage}{_paren(desc)}."
        if gap:
            answer += gap + ", so the real total may be higher."
    else:
        answer = f"Average {long_label}: {fmt(field, total / len(known))}, across {coverage}{_paren(desc)}."
        if gap:
            answer += gap + (", so it isn't included." if n_missing == 1 else ", so they aren't included.")
    return _result(answer, plan, sources, matches)


def run_plan(plan: QueryPlan, records: dict, reports: dict) -> dict:
    if plan.intent == "search":
        return _search(plan, records, reports)
    if plan.intent == "aggregate":
        return _aggregate(plan, records, reports)
    return _result(f"The storm reports don't contain that: {plan.reason or 'it is not in the data'}.", plan, [], [])
