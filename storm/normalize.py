"""Pure parsers: turn a supporting quote into a normalized value, or None."""
import re

from .schema import HAIL_SIZES

NUMBER_WORDS = {
    "zero": 0, "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "dozen": 12,
}
_NUM = r"(\d+(?:\.\d+)?)"
_MULT = {"million": 1e6, "m": 1e6, "mil": 1e6, "billion": 1e9, "b": 1e9,
         "thousand": 1e3, "k": 1e3}


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def parse_usd(q: str | None) -> float | None:
    if not q:
        return None
    vals = usd_amounts(q)
    if not vals:
        return None
    v = max(vals)
    return int(v) if v == int(v) else v


def usd_amounts(q: str | None) -> list[float]:
    """Every dollar amount in the quote, in order."""
    vals = []
    for m in re.finditer(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s*(million|mil|billion|thousand|[mMkKbB]\b)?", q or ""):
        v = _num(m.group(1))
        if m.group(2):
            v *= _MULT[m.group(2).lower()]
        vals.append(v)
    if not vals and re.search(r"damage|cost|loss", q or "", re.I):
        # no "$": "exceeded 5 million" counts only with a million/billion word and damage words in the quote
        for m in re.finditer(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(million|billion)\b", q, re.I):
            vals.append(_num(m.group(1)) * _MULT[m.group(2).lower()])
    return vals


def parse_wind_mph(q: str | None) -> int | None:
    if not q:
        return None
    vals = []
    # "55-60 mph", "39 to 48 knots": every number directly in a range before the unit counts
    unit = r"(mph|miles per hour|knots?|kts?)\b"
    for m in re.finditer(rf"{_NUM}(?:\s*(?:-|–|to)\s*{_NUM})?\s*{unit}", q, re.I):
        nums = [float(x) for x in (m.group(1), m.group(2)) if x]
        factor = 1.15 if m.group(3).lower().startswith("k") else 1.0
        vals += [n * factor for n in nums]
    return round(max(vals)) if vals else None


def parse_hail_in(q: str | None) -> float | None:
    if not q:
        return None
    vals = []
    word_nums = "|".join(k for k in NUMBER_WORDS if k not in ("a", "an", "zero", "dozen"))
    not_hail = r"(?!\s+of\s+(?:new\s+)?(?:snow|rain|water|ice|sleet|precipitation|accumulation))"
    for m in re.finditer(rf"(\d+(?:\.\d+)?|{word_nums})\s*(?:-|\s)?inch(?:es)?\b{not_hail}", q, re.I):
        t = m.group(1).lower()
        vals.append(float(t) if t[0].isdigit() else float(NUMBER_WORDS[t]))
    low = q.lower()
    for name, size in HAIL_SIZES.items():
        pat = r"\b" + name.replace(" ", r"[\s-]?") + r"s?\b"
        if re.search(pat, low):
            vals.append(size)
    return max(vals) if vals else None


def parse_ef(q: str | None) -> str | None:
    if not q:
        return None
    found = re.findall(r"\bEF[-\s]?([0-5])\b", q, re.I)
    return f"EF{max(int(x) for x in found)}" if found else None


_NOT_A_COUNT = re.compile(
    r"\b\d+[- ]?(?:years?|yrs?)[- ]?(?:old)?\b"            # ages: 62-year-old, 45 year old
    r"|\b\d{1,2}:\d{2}\b(?:\s*[ap]\.?m\.?)?"              # times: 3:45 pm
    r"|\b\d{1,2}\s*[ap]\.?m\b\.?"                         # 5 pm
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?\b"  # May 16
    r"|\b(?:19|20)\d{2}\b",                                 # years: 2025
    re.I)


def _without_non_counts(q: str) -> str:
    return _NOT_A_COUNT.sub(" ", q)


def parse_count(q: str | None) -> int | None:
    if not q:
        return None
    q = _without_non_counts(q)
    m = re.search(r"\b(\d+)\b", q)
    if m:
        return int(m.group(1))
    # real number words first: "a contributing factor ... for two individuals" is 2, not 1
    for group in ([k for k in NUMBER_WORDS if k not in ("a", "an")], ["a", "an"]):
        m = re.search(rf"\b({'|'.join(group)})\b", q, re.I)
        if m:
            return NUMBER_WORDS[m.group(1).lower()]
    return None


def all_counts(q: str | None) -> list[int]:
    """Every count in the quote, digits or number words ('a'/'an' excluded), in order."""
    words = "|".join(k for k in NUMBER_WORDS if k not in ("a", "an"))
    return [int(t) if t.isdigit() else NUMBER_WORDS[t.lower()]
            for t in re.findall(rf"\b(\d+|{words})\b", _without_non_counts(q or ""), re.I)]


_KIND_WORDS = {
    "injuries": r"injur\w*",
    "deaths": r"(?:fatal\w*|deaths?|killed|died|dead)",
}


def negates(q: str | None, kind: str) -> bool:
    """True if the quote states that none of this casualty type occurred."""
    if not q:
        return False
    kw = _KIND_WORDS[kind]
    neg = r"\b(?:no|none|zero|0|without)\b"
    # negation word followed (within the same clause list) by the casualty word
    return bool(re.search(rf"{neg}(?:(?!\bbut\b)[^.;]){{0,60}}?\b{kw}", q, re.I)) and not re.search(r"unknown", q, re.I)
