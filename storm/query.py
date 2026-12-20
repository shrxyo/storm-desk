"""Turn a plain-English question into a structured query plan. The model never does arithmetic."""
import calendar
import datetime
import hashlib
import re
from dataclasses import asdict, dataclass, field

from . import llm
from .schema import DAMAGE_CATEGORIES, EVENT_TYPES, NUMERIC_FIELDS

OPERATIONS = ["count", "sum", "avg", "max", "min"]
EF = ["EF0", "EF1", "EF2", "EF3", "EF4", "EF5"]


@dataclass
class QueryPlan:
    intent: str = "unsupported"          # search | aggregate | unsupported
    search_terms: list[str] = field(default_factory=list)
    event_types: list[str] = field(default_factory=list)
    states: list[str] = field(default_factory=list)
    counties: list[str] = field(default_factory=list)
    date_from: str | None = None
    date_to: str | None = None
    damaged: list[str] = field(default_factory=list)
    tornado_ratings: list[str] = field(default_factory=list)
    has: list[str] = field(default_factory=list)   # numeric fields that must be stated and > 0
    operation: str | None = None
    field: str | None = None
    reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _canon(values, allowed: list[str]) -> list[str]:
    lookup = {a.lower(): a for a in allowed}
    out = []
    for v in values or []:
        c = lookup.get(str(v).strip().lower())
        if c and c not in out:
            out.append(c)
    return out


def _strs(values) -> list[str]:
    return [str(v).strip() for v in values or [] if str(v).strip()]


def _date(value, end: bool) -> str | None:
    """YYYY, YYYY-MM or YYYY-MM-DD -> a full YYYY-MM-DD (start or end of the period); anything else -> None."""
    m = re.fullmatch(r"\s*(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?\s*", str(value or ""))
    if not m:
        return None
    year, month, day = int(m.group(1)), m.group(2), m.group(3)
    try:
        if month is None:
            return f"{year:04d}-12-31" if end else f"{year:04d}-01-01"
        month = int(month)
        if day is None:
            day = calendar.monthrange(year, month)[1] if end else 1
        return datetime.date(year, month, int(day)).isoformat()
    except ValueError:
        return None


def clean_plan(raw: dict, known_states: set[str]) -> QueryPlan:
    state_lookup = {s.lower(): s for s in known_states}
    p = QueryPlan(
        intent=str(raw.get("intent") or "").strip().lower(),
        search_terms=_strs(raw.get("search_terms")),
        event_types=_canon(raw.get("event_types"), EVENT_TYPES),
        states=[state_lookup.get(s.lower(), s.title()) for s in _strs(raw.get("states"))],
        counties=[c.title() for c in _strs(raw.get("counties"))],
        date_from=_date(raw.get("date_from"), end=False),
        date_to=_date(raw.get("date_to"), end=True),
        damaged=_canon(raw.get("damaged"), DAMAGE_CATEGORIES),
        tornado_ratings=_canon(raw.get("tornado_ratings"), EF),
        has=_canon(raw.get("has"), NUMERIC_FIELDS),
        operation=(str(raw["operation"]).lower() if raw.get("operation") else None),
        field=raw.get("field") or None,
        reason=raw.get("reason") or None,
    )
    if p.intent not in ("search", "aggregate", "unsupported"):
        return QueryPlan(intent="unsupported", reason=p.reason or "I couldn't work out what was being asked")
    if p.intent == "aggregate":
        if p.operation not in OPERATIONS:
            return QueryPlan(intent="unsupported", reason=f"the reports don't support a '{p.operation}' calculation")
        if p.operation == "count":
            p.field = None
        elif p.field not in NUMERIC_FIELDS:
            what = p.field or "that"
            return QueryPlan(intent="unsupported", reason=p.reason or f"the reports don't record {what}")
    if p.intent == "unsupported" and not p.reason:
        p.reason = "that information isn't in the storm reports"
    return p


PLAN_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "intent": {"type": "STRING", "enum": ["search", "aggregate", "unsupported"]},
        "search_terms": {"type": "ARRAY", "items": {"type": "STRING"}},
        "event_types": {"type": "ARRAY", "items": {"type": "STRING", "enum": EVENT_TYPES}},
        "states": {"type": "ARRAY", "items": {"type": "STRING"}},
        "counties": {"type": "ARRAY", "items": {"type": "STRING"}},
        "date_from": {"type": "STRING", "nullable": True},
        "date_to": {"type": "STRING", "nullable": True},
        "damaged": {"type": "ARRAY", "items": {"type": "STRING", "enum": DAMAGE_CATEGORIES}},
        "tornado_ratings": {"type": "ARRAY", "items": {"type": "STRING", "enum": EF}},
        "has": {"type": "ARRAY", "items": {"type": "STRING", "enum": NUMERIC_FIELDS}},
        "operation": {"type": "STRING", "nullable": True, "enum": OPERATIONS},
        "field": {"type": "STRING", "nullable": True, "enum": NUMERIC_FIELDS},
        "reason": {"type": "STRING", "nullable": True},
    },
    "required": ["intent"],
}

PROMPT = f"""You translate an insurance underwriter's question about a fixed set of 300 US storm reports (all from 2025) into a JSON query plan. You never answer the question yourself and never do arithmetic.

Each report has: id, state, county, date (YYYY-MM-DD), the report text, and extracted fields:
- event_type (one of: {", ".join(EVENT_TYPES)})
- deaths, injuries, property_damage_usd, hail_size_in, wind_speed_mph (numbers, often missing)
- tornado_rating (EF0-EF5)
- damaged categories: {", ".join(DAMAGE_CATEGORIES)}

intent:
- "aggregate" for how many / total / average / biggest / smallest / most / least questions. operation is count|sum|avg|max|min; field is the numeric field (omit for count).
  "How many reports/storms/events" is a count. "How many people / injuries / deaths / dollars" asks for an amount, so it is a sum of that field (injuries, deaths, property_damage_usd), not a count of reports.
- "search" for show me / find / which / list / describe questions. Put the key topic words in search_terms (e.g. "zoo", "school", "flooding").
- "unsupported" when the reports cannot answer it: insurance claims or payouts, premiums, forecasts, events outside 2025, population, anything not in the fields or text above. Give a short plain reason.

Filters (use only what the question states): event_types, states (full names), counties, date_from/date_to, damaged, tornado_ratings, has (numeric fields that must be stated and above zero, e.g. "storms that injured people" -> has ["injuries"]).

Examples:
"Show me storms that damaged schools" -> {{"intent":"search","search_terms":["school"],"damaged":["schools"]}}
"What was the total property damage from tornadoes?" -> {{"intent":"aggregate","operation":"sum","field":"property_damage_usd","event_types":["Tornado"]}}
"How many injuries happened due to tornadoes?" -> {{"intent":"aggregate","operation":"sum","field":"injuries","event_types":["Tornado"]}}
"How many hail reports were there in Texas?" -> {{"intent":"aggregate","operation":"count","event_types":["Hail"],"states":["Texas"]}}
"Where was the biggest hail?" -> {{"intent":"aggregate","operation":"max","field":"hail_size_in"}}
"Which storms killed people?" -> {{"intent":"search","has":["deaths"]}}
"How much did insurers pay in claims?" -> {{"intent":"unsupported","reason":"the reports describe storm damage, not insurance claims or payouts"}}

Question: """


def interpret(question: str, known_states: set[str]) -> QueryPlan:
    raw = llm.call_json(PROMPT + question.strip(), PLAN_SCHEMA,
                        cache_key=plan_cache_key(question), models=llm.query_models(),
                        provider_name=llm.query_provider())
    return clean_plan(raw, known_states)


def plan_cache_key(question: str) -> str:
    """Same question (ignoring case and spacing) + same prompt -> same cached plan.
    Changing the prompt changes the key, so old plans are never reused."""
    norm = re.sub(r"\s+", " ", question).strip().lower()
    digest = hashlib.sha256((PROMPT + "\n" + norm).encode("utf-8")).hexdigest()[:16]
    return f"q-{digest}"
