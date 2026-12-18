"""Check a model-drafted record against its report text.

Every quote must be an exact substring of the text; every value must be derivable from its own
quote. Anything that can't be verified becomes {"value": None, "quote": None}.
"""
import re

from .normalize import negates, parse_count, parse_ef, parse_hail_in, parse_usd, parse_wind_mph
from .schema import DAMAGE_CATEGORIES, EVENT_TYPES, FIELD_ORDER

NULL = {"value": None, "quote": None}
_PARSERS = {
    "property_damage_usd": parse_usd,
    "hail_size_in": parse_hail_in,
    "wind_speed_mph": parse_wind_mph,
    "tornado_rating": parse_ef,
}


def _normalized(s: str) -> tuple[str, list[int]]:
    """Lowercase, collapse whitespace, unify curly quotes; return string + map to original indices."""
    out, idx = [], []
    prev_space = False
    for i, ch in enumerate(s):
        if ch.isspace():
            if prev_space or not out:
                continue
            out.append(" ")
            prev_space = True
        else:
            out.append({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"'}.get(ch, ch).lower())
            prev_space = False
        idx.append(i)
    return "".join(out), idx


def find_quote(text: str, quote: str | None) -> str | None:
    """Return the exact span of `text` that `quote` refers to, or None."""
    if not quote or not quote.strip():
        return None
    if quote in text:
        return quote
    nt, idx = _normalized(text)
    nq, _ = _normalized(quote.strip())
    nq = nq.strip()
    pos = nt.find(nq)
    if pos < 0 or not nq:
        return None
    return text[idx[pos]: idx[pos + len(nq) - 1] + 1]


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-6
    return a == b


def _check_scalar(field: str, pair, text: str, notes: list[str]) -> dict:
    if not isinstance(pair, dict):
        return dict(NULL)
    value, quote = pair.get("value"), pair.get("quote")
    if value is None or quote is None:
        if value is not None or quote is not None:
            notes.append(f"{field}: nulled, half-empty pair")
        return dict(NULL)
    exact = find_quote(text, str(quote))
    if exact is None:
        notes.append(f"{field}: nulled, quote not found")
        return dict(NULL)

    if field == "event_type":
        canon = {e.lower(): e for e in EVENT_TYPES}.get(str(value).strip().lower())
        if canon is None:
            notes.append(f"event_type: nulled, '{value}' not an allowed type")
            return dict(NULL)
        return {"value": canon, "quote": exact}

    if field in ("deaths", "injuries"):
        derived = 0 if negates(exact, field) else parse_count(exact)
    else:
        derived = _PARSERS[field](exact)

    if derived is None:
        notes.append(f"{field}: nulled, value {value!r} not supported by quote")
        return dict(NULL)
    if not _same(derived, value):
        notes.append(f"{field}: overrode {value!r}->{derived!r}")
    if field == "hail_size_in":
        derived = float(derived)
    return {"value": derived, "quote": exact}


_CLOSURE = re.compile(r"\b(clos(ed|ure|ures|ing)|shut down|impassable|blocked)\b", re.I)
_PHYSICAL = re.compile(r"\b(damag\w*|destroy\w*|wash(ed)? out|washed away|collaps\w*|crack\w*|debris|"
                       r"uproot\w*|snapped|down(ed)?|blown|torn|ripped|eroded|buckl\w*)\b", re.I)


def _closure_only(quote: str) -> bool:
    """User ruling: a closure (snow, low visibility, high water) is not physical damage."""
    return bool(_CLOSURE.search(quote)) and not _PHYSICAL.search(quote)


def _check_damaged(items, text: str, notes: list[str]) -> list[dict]:
    out, seen = [], set()
    for it in items or []:
        if not isinstance(it, dict):
            continue
        cat = str(it.get("value") or "").strip().lower()
        if cat not in DAMAGE_CATEGORIES:
            notes.append(f"damaged: dropped category '{it.get('value')}'")
            continue
        exact = find_quote(text, it.get("quote"))
        if exact is None:
            notes.append(f"damaged: dropped '{cat}', quote not found")
            continue
        if _closure_only(exact):
            notes.append(f"damaged: dropped '{cat}', a closure is not physical damage")
            continue
        if (cat, exact) in seen:
            continue
        seen.add((cat, exact))
        out.append({"value": cat, "quote": exact})
    return out


def _check_summary(s, notes: list[str]) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    words = s.split(" ")
    if len(words) > 30:
        notes.append(f"summary: trimmed from {len(words)} words")
        s = " ".join(words[:30]).rstrip(",;:") + ("" if words[29].endswith(".") else ".")
    return s


def validate_record(draft: dict, text: str, rid: str) -> tuple[dict, list[str]]:
    notes: list[str] = []
    rec: dict = {"id": rid}
    for field in FIELD_ORDER[1:]:
        if field == "damaged":
            items = draft.get("damaged")
            items = _check_damaged(items if isinstance(items, list) else [], text, notes)
            rec[field] = items or {"value": None, "quote": None}
        elif field == "summary":
            rec[field] = _check_summary(draft.get("summary"), notes)
        else:
            rec[field] = _check_scalar(field, draft.get(field), text, notes)
    return rec, notes


# Text patterns that suggest a field is stated; used to flag possible misses for human review.
MENTION_PATTERNS = {
    "deaths": r"\b(killed|fatal\w*|died|deaths?)\b",
    "injuries": r"\binjur\w*",
    "property_damage_usd": r"\$\s?\d",
    "hail_size_in": (r"(\d+(\.\d+)?\s*inch\w*\s*(in\s+)?(diameter|hail)|\bhail\b[^.]{0,60}\b(penny|nickel|quarter|"
                     r"half dollar|ping ?pong|golf ?ball|egg|tennis ball|baseball|softball|grapefruit|dvd)s?)"),
    "wind_speed_mph": r"\d\s*(mph|miles per hour|knots?|kts?)\b",
    "tornado_rating": r"\bEF[-\s]?[0-5]\b",
}


def possible_misses(rec: dict, text: str) -> list[str]:
    """Fields left empty although the text mentions something of that kind."""
    return [f for f, pat in MENTION_PATTERNS.items()
            if rec[f]["value"] is None and re.search(pat, text, re.I)]
