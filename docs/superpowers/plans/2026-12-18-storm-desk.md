# Storm Desk Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn 300 storm reports into verified, quote-backed records and serve a one-page app that answers plain-English questions with sources, a table and a map.

**Architecture:** Gemini Flash drafts each record. A pure-Python validator checks every quote and re-derives every number, and a human reviews a flagged subset. At question time, Gemini only turns the question into a JSON query plan; Python searches (BM25) or calculates over all records and writes the answer from templates. FastAPI serves the API and one static React+Leaflet page.

**Tech Stack:** Python 3.12, `google-genai`, `fastapi`, `uvicorn`, `rank_bm25`, `python-dotenv`, `pytest`; React 18 + Leaflet from CDN (no build step).

**Spec:** `docs/superpowers/specs/2026-12-18-storm-desk-design.md`

## Global Constraints

- Record keys, in order: `id, event_type, deaths, injuries, property_damage_usd, hail_size_in, wind_speed_mph, tornado_rating, damaged, summary`. Non-summary fields are `{"value","quote"}` and `damaged` is a list of them. Unstated → both null.
- Quotes are exact substrings of the raw CSV text (UTF-8, mojibake kept).
- Knots × 1.15, rounded to an integer. Hail: quarter 1.00, golf ball 1.75, baseball 2.75 (plus the NWS table in the spec). Highest value wins.
- 0 injuries or deaths only when the quote negates that casualty type. `property_damage_usd` only from a stated `$` amount.
- No model arithmetic; aggregates run over *all* matching records and report coverage.
- Never use NOAA coded figures. `GEMINI_API_KEY` only in `.env` (git-ignored). Model id comes from `GEMINI_MODEL` (default `gemini-2.5-flash`).
- `PLAN.md` is 10–20 lines and committed before any code. Every prompt given to the coding agent is appended to `agent_prompts.md`.
- One command starts the app: `./run.sh`.

## Review Focus

1. Aggregate where no matching record states the field (e.g. "total damage from hail") → "None of the N matching reports state a dollar amount", never "$0". *(Test in Task 7.)*
2. Quote that differs only in whitespace or line breaks from the text (SD-0007 has `\n\n`) → `find_quote` returns the exact original span. *(Test in Task 2.)*
3. Gemini unavailable at question time (no key, 429, bad JSON) → the page shows a plain-English error, and the table and map still load. *(Test in Task 8.)*
4. Search with zero hits, or filters naming a state or county not in the data → "No reports match…", with an empty table and no crash. *(Test in Task 7.)*
5. Max/min ties → all tied reports are listed as sources. *(Test in Task 7.)*

## File Structure

```
PLAN.md, agent_prompts.md, README.md, run.sh, requirements.txt, .gitignore, .env.example
storm/schema.py      constants: FIELD_ORDER, SCALAR_FIELDS, EVENT_TYPES, DAMAGE_CATEGORIES, HAIL_SIZES
storm/normalize.py   pure parsers: quote text -> normalized value
storm/validate.py    find_quote, validate_record
storm/llm.py         Gemini JSON call with retry + on-disk cache
storm/extract.py     prompt + CLI producing records.jsonl and validation_log.jsonl
storm/review.py      flags + review.md
storm/data.py        load reports CSV / records JSONL, join
storm/query.py       QueryPlan, interpret(question), clean_plan
storm/answer.py      run_plan -> Answer (search / aggregate / unsupported)
storm/api.py         FastAPI app
static/index.html    the page
tests/test_*.py
records.jsonl, overrides.json (committed outputs)
```

---

### Task 0: Repo, PLAN.md, prompt log

**Files:** Create `.gitignore`, `.env.example`, `requirements.txt`, `PLAN.md`; fill `agent_prompts.md`.

- [ ] **Step 1:** `git init`. `.gitignore`: `.env`, `cache/`, `__pycache__/`, `.venv/`, `.pytest_cache/`. `.env.example`: `GEMINI_API_KEY=` and `GEMINI_MODEL=gemini-2.5-flash`. `requirements.txt` lists the Tech Stack packages.
- [ ] **Step 2:** Write `PLAN.md` exactly as below. It is 15 lines, within the 10–20 limit. Per the user, there are no per-step times; the plan is laid out for execution.

```markdown
# Storm Desk: Plan (written before coding)
Approach: Gemini Flash drafts each record; Python checks every quote and number; Python does all math.
1. Set up the repo, field lists, and parsers for $ / mph / knots / hail / EF, with tests. [Agent; I review tests]
2. Build the validator: quotes must be word for word, values re-derived from quotes, empty when unsupported. [Agent]
3. Gemini extraction prompt with caching; extract report 1 and check every field by hand. [Agent drafts; I check]
4. Extract 10 reports, check them, fix the prompt; then run all 300. [Me + agent]
5. Generate a review list of flagged records; fix causes, keep a few text-based overrides. [Agent builds list; I review]
6. Interpret questions into a plan: search / calculate / can't answer. [Agent]
7. Keyword search and calculations over all records, with coverage and sources. [Agent; I write test cases]
8. FastAPI endpoint that returns the answer, sources and matching reports. [Agent]
9. Web page: question box, answer, sources, table, map. [Agent; I test as a non-technical user]
10. One-command start, README with "what's next", screen recording. [Me + agent]
Stop at 6 hours. All agent prompts are logged in agent_prompts.md.
```

- [ ] **Step 3:** `agent_prompts.md`: a heading plus the prompts from this session so far (the user writes or pastes them; the agent only adds a dated section header per task from here on).
- [ ] **Step 4:** Commit: `git add -A && git commit -m "docs: plan, design, prompt log"`. Verify `git status` is clean and `.env` is not tracked.

### Task 1: Schema constants and parsers

**Files:** Create `storm/__init__.py`, `storm/schema.py`, `storm/normalize.py`, `tests/test_normalize.py`.

**Interfaces — Produces:**
- `schema.FIELD_ORDER: list[str]` (Global Constraints order), `SCALAR_FIELDS` (the 7 between `id` and `damaged`), `EVENT_TYPES: list[str]` (the 23, verbatim), `DAMAGE_CATEGORIES: list[str]` (the 14, verbatim), `HAIL_SIZES: dict[str, float]` (keys lowercase: penny, nickel, quarter, half dollar, ping pong, golf ball, egg, tennis ball, baseball, softball, grapefruit, dvd).
- `normalize.parse_usd(q: str) -> float | None`
- `normalize.parse_wind_mph(q: str) -> int | None` (max of all mph and knot figures in q)
- `normalize.parse_hail_in(q: str) -> float | None` (max of inch figures and HAIL_SIZES objects; also matches "golfball", "ping pongs", "quarters")
- `normalize.parse_ef(q: str) -> str | None` → `"EF0".."EF5"`
- `normalize.parse_count(q: str) -> int | None` (digits or number words one..twenty; "a/an" + singular noun = 1)
- `normalize.negates(q: str, kind: str) -> bool` where kind ∈ {"injuries","deaths"}; deaths words: fatal/fatality/fatalities/death/deaths/killed/died

- [ ] **Step 1: Failing tests** (`tests/test_normalize.py`)

```python
from storm.normalize import *
def test_usd():
    assert parse_usd("an estimated $300,000 worth of damage") == 300000
    assert parse_usd("$29,813.00") == 29813
    assert parse_usd("$2.65 million") == 2650000
    assert parse_usd("$500 thousand in damage") == 500000
    assert parse_usd("$1 million plus in road damage") == 1000000
    assert parse_usd("no damage") is None
def test_wind():
    assert parse_wind_mph("Wind gusts were estimated upwards of 70 mph.") == 70
    assert parse_wind_mph("gusts of 55-60 mph") == 60
    assert parse_wind_mph("up to 39 to 48 knots") == 55   # round(48*1.15)
    assert parse_wind_mph("65 MPH gust") == 65
    assert parse_wind_mph("95 miles per hour") == 95
    assert parse_wind_mph("a length of 6.7 miles") is None
def test_hail():
    assert parse_hail_in("golf ball size hail") == 1.75
    assert parse_hail_in("half dollar size to golfball size") == 1.75
    assert parse_hail_in("quarter-sized") == 1.00
    assert parse_hail_in("measured was 5.20 inches in diameter") == 5.20
    assert parse_hail_in("from two inches in diameter") == 2.0
    assert parse_hail_in("giant size hail") is None
def test_ef():
    assert parse_ef("An EF-2 tornado") == "EF2"
    assert parse_ef("(EF-4)") == "EF4"
    assert parse_ef("a tornado") is None
def test_count_and_negation():
    assert parse_count("Three fatalities were noted") == 3
    assert parse_count("at least 10 injuries") == 10
    assert parse_count("One injury") == 1
    assert negates("No injuries reported.", "injuries")
    assert not negates("No injuries reported.", "deaths")
    assert negates("No reports of injuries, damages, or fatalities", "deaths")
    assert not negates("the number of injuries was unknown", "injuries")
```

- [ ] **Step 2:** `pytest tests/test_normalize.py -v` → FAIL (import error).
- [ ] **Step 3:** Implement `schema.py` and `normalize.py` with regexes.
- [ ] **Step 4:** `pytest tests/test_normalize.py -v` → all PASS.
- [ ] **Step 5:** Commit `feat: schema constants and value parsers`.

### Task 2: Validator

**Files:** Create `storm/validate.py`, `tests/test_validate.py`.

**Interfaces — Consumes:** Task 1. **Produces:**
- `find_quote(text: str, quote: str | None) -> str | None`: exact substring → itself. Otherwise match on whitespace-collapsed, case-insensitive text and return the *original* span. Otherwise None.
- `validate_record(draft: dict, text: str, rid: str) -> tuple[dict, list[str]]` returns a record in FIELD_ORDER, plus notes like `"wind_speed_mph: overrode 75->70"`, `"deaths: nulled, quote not found"`, `"injuries: nulled 0 without negation"`.

Rules (from spec): quote fixed or nulled. Number fields: if a parser yields a value from the quote, that value wins; if it yields None, the field is nulled. Exception: 0 for deaths/injuries is kept only if `negates`. `event_type.value` must be in EVENT_TYPES (case-insensitive match is fixed to canonical spelling, otherwise null). `damaged` items: category in DAMAGE_CATEGORIES, quote verified, `(value, quote)` duplicates dropped. Summary: whitespace collapsed and cut to 30 words if longer (note added). Null value or null quote → both null.

- [ ] **Step 1: Failing tests.** Use the assignment's worked example text and record as a fixture (`ZOO_TEXT`, `ZOO_RECORD`).

```python
def test_worked_example_passes_unchanged():
    rec, notes = validate_record(ZOO_RECORD, ZOO_TEXT, "EXAMPLE-1")
    assert rec == ZOO_RECORD and notes == []
    assert list(rec) == FIELD_ORDER
def test_find_quote_whitespace():
    text = "damage reports suggested.\n\nThe highest estimated wind"
    assert find_quote(text, "suggested. The highest") == "suggested.\n\nThe highest"
    assert find_quote(text, "made up words") is None
def test_unverifiable_quote_nulls_field():
    d = dict(ZOO_RECORD, wind_speed_mph={"value": 70, "quote": "gusts near 70 mph"})
    rec, notes = validate_record(d, ZOO_TEXT, "X")
    assert rec["wind_speed_mph"] == {"value": None, "quote": None}
def test_value_rederived_from_quote():
    d = dict(ZOO_RECORD, wind_speed_mph={"value": 75, "quote": "Wind gusts were estimated upwards of 70 mph."})
    assert validate_record(d, ZOO_TEXT, "X")[0]["wind_speed_mph"]["value"] == 70
def test_zero_needs_negation():
    d = dict(ZOO_RECORD, deaths={"value": 0, "quote": "No injuries reported."})
    assert validate_record(d, ZOO_TEXT, "X")[0]["deaths"] == {"value": None, "quote": None}
def test_bad_categories_dropped():
    d = dict(ZOO_RECORD, event_type={"value": "Windstorm", "quote": "Significant wind damage at the Phoenix Zoo"},
             damaged=[{"value": "zoo", "quote": "a couple of large zoo light displays blown over"}])
    rec, _ = validate_record(d, ZOO_TEXT, "X")
    assert rec["event_type"]["value"] is None and rec["damaged"] == []
```

- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** `pytest -v` → all PASS.
- [ ] **Step 5:** Commit `feat: record validator`.

### Task 3: Gemini client and extraction of report 1 (human checkpoint)

**Files:** Create `storm/llm.py`, `storm/data.py`, `storm/extract.py`, `tests/test_extract.py`.

**Interfaces — Produces:**
- `llm.call_json(prompt: str, schema: dict, cache_key: str | None = None) -> dict`: uses `google-genai` with `response_mime_type="application/json"`, `response_schema=schema`, `temperature=0`. When `cache_key` is set, the result is cached at `cache/<cache_key>.json`. Retries on 429/5xx with exponential backoff (max 5). Raises `LLMError` on failure. Reads `.env` via dotenv.
- `data.load_reports(path="storm_reports.csv") -> dict[str, dict]` (keyed by id, raw text untouched; lat/lon as `float | None`). `data.load_records(path="records.jsonl") -> dict[str, dict]`.
- `extract.build_prompt(row: dict) -> str`: rules from the spec's "Extraction rules" section, the event/damage lists, the worked example as a few-shot, then `County: {county}, State: {state}\nReport: {text}`.
- `extract.RECORD_SCHEMA: dict`: the Gemini response schema (all fields nullable; damaged an array).
- CLI: `python -m storm.extract [--ids SD-0001,...] [--limit N]` writes `records.jsonl` (CSV order, only processed ids) and `validation_log.jsonl` (`{"id", "notes"}`). It applies `overrides.json` if present (list of `{id, field, value, quote}`), and overrides pass through `validate_record` too. It paces calls to stay under the free-tier RPM (`--rpm`, default 10).

- [ ] **Step 1: Failing test** (no network): `test_build_prompt_contains_rules_and_text` asserts that the prompt contains all 23 event types, `"Cass"` for the SD-0214 row, the report text verbatim, and the phrase `"null"`. `test_extract_writes_ordered_records` monkeypatches `llm.call_json` to return `ZOO_RECORD`-shaped drafts and asserts the output line keys == FIELD_ORDER and ids follow CSV order.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Tests PASS.
- [ ] **Step 5:** `python -m storm.extract --ids SD-0001`, then print the record next to its text.
- [ ] **Step 6: HUMAN CHECKPOINT.** The user checks every field of SD-0001 (expected: Tornado, EF2, wind 115, damaged homes + farm buildings, deaths and injuries null). Fix the prompt or validator until it's right. Log the prompt changes in `agent_prompts.md`.
- [ ] **Step 7:** Commit `feat: gemini extraction pipeline`.

### Task 4: Ten-report calibration, then full run (human checkpoint)

- [ ] **Step 1:** `python -m storm.extract --limit 10`. Show all 10 records beside their texts.
- [ ] **Step 2: HUMAN CHECKPOINT.** The user checks every field, and each mistake becomes a prompt or validator change (with a test if it's in the validator). Re-run until all 10 are right. Clear only the changed ids from `cache/`.
- [ ] **Step 3:** Run all 300. Verify: `wc -l records.jsonl` → 300; `python -c` check that each line's keys == FIELD_ORDER and every non-null quote is a substring of its text → 0 failures.
- [ ] **Step 4:** Commit `data: records.jsonl for all 300 reports`.

### Task 5: Review list (human checkpoint)

**Files:** Create `storm/review.py`, `tests/test_review.py`.

**Interfaces — Produces:** `review.flags(rec: dict, text: str, notes: list[str]) -> list[str]` and CLI `python -m storm.review` → `review.md`.

Flags (from spec):
- `"<field> null but text mentions <pattern>"` for each pattern: `$` → property_damage_usd; mph|knot → wind; EF-?\d → tornado_rating; killed|fatal|died → deaths; injur → injuries; hail size words → hail_size_in
- `"validator: <note>"` for each note
- `"long report"` when over 1,500 chars
- `"multi-county"` when the text names another "<X> County portion"
- 10 unflagged ids sampled with seed 0, labelled "spot check"

- [ ] **Step 1: Failing test:** a record with null damage and text containing "$2.5 million" gets the property_damage_usd flag; the worked example with no notes gets no flags.
- [ ] **Step 2–4:** Run → FAIL → implement → PASS. Generate `review.md`; print the flagged count (expect about 40–60).
- [ ] **Step 5: HUMAN CHECKPOINT.** The user reviews `review.md`. Fix causes in the prompt or validator and re-run the affected ids. Remaining one-offs go in `overrides.json`, and the README lists them.
- [ ] **Step 6:** Commit `data: reviewed records, overrides`. (`review.md` is not committed; add it to `.gitignore`.)

### Task 6: Question → query plan

**Files:** Create `storm/query.py`, `tests/test_query.py`.

**Interfaces — Produces:**

```python
@dataclass
class QueryPlan:
    intent: str                      # "search" | "aggregate" | "unsupported"
    search_terms: list[str]
    event_types: list[str]           # canonical EVENT_TYPES only
    states: list[str]; counties: list[str]
    date_from: str | None; date_to: str | None   # YYYY-MM-DD
    damaged: list[str]               # canonical DAMAGE_CATEGORIES only
    operation: str | None            # count|sum|avg|max|min
    field: str | None                # one of SCALAR_FIELDS minus event_type/tornado_rating, or None for count
    tornado_ratings: list[str]
    reason: str | None               # for unsupported
```

- `interpret(question: str) -> QueryPlan`: `llm.call_json` with a prompt that lists the record fields, allowed values and the examples below; no caching.
- `clean_plan(raw: dict, known_states: set[str]) -> QueryPlan`: drops values not in the allowed lists. Aggregate with an invalid operation or field → unsupported. State names are title-cased.

Prompt examples:
- "show me storms that damaged schools" → search, damaged=["schools"]
- "total property damage from tornadoes" → aggregate, sum, property_damage_usd, event_types=["Tornado"]
- "how many hail reports in Texas" → aggregate, count
- "biggest hail" → max hail_size_in
- "how much did insurers pay in claims" → unsupported

- [ ] **Step 1: Failing tests** for `clean_plan` only (no network): unknown event type dropped; `field="claims_paid"` → intent `unsupported`; `operation="median"` → unsupported; a valid sum plan passes through unchanged.
- [ ] **Step 2–4:** FAIL → implement → PASS. Manually run `interpret` on the 5 example questions and check the plans by eye.
- [ ] **Step 5:** Commit `feat: question interpreter`.

### Task 7: Executor (search, aggregate, unsupported)

**Files:** Create `storm/answer.py`, `tests/test_answer.py`.

**Interfaces — Consumes:** QueryPlan, `data.load_*`. **Produces:**
- `run_plan(plan: QueryPlan, records: dict, reports: dict) -> dict` returning `{"answer": str, "intent": str, "plan": dict, "sources": [{"id", "quote"}], "matches": [match_row]}`
- `match_row = {id, state, county, date, event_type, deaths, injuries, property_damage_usd, hail_size_in, wind_speed_mph, tornado_rating, lat, lon, summary, text}` (field values only)

Behaviour:
- Filters apply to all records (AND across filter kinds, OR within a list).
- **Search:** BM25 over the text of the filtered records (lowercased word tokens). With no search terms, return all filtered records. Return the top 25 hits with score > 0. Source quote = the hit's sentence with the most term overlap.
- **Aggregate:** count over the filtered records. sum/avg/max/min run over records where the field is non-null.
- **Answer templates:**
  - sum: `"Total reported property damage: $700,000, from 2 of 3 matching reports. 1 report doesn't state an amount, so the real total may be higher."`
  - max: `"Largest hail: 5.20 inches (SD-0026)."`; ties list all ids.
  - all values null: `"None of the 3 matching reports state …"`
  - no matches: `"No reports match …"`
  - unsupported: `"The storm reports don't contain that: <reason>."`
- Sources for aggregates = the contributing records' field quotes. Matches = all filtered records.

- [ ] **Step 1: Failing tests**, with the spec's fictional fixtures (001 Tornado $500,000; 002 Tornado $200,000; 003 Tornado null; 004 Hail $50,000):

```python
def test_sum_with_coverage():
    r = run_plan(plan(intent="aggregate", operation="sum", field="property_damage_usd", event_types=["Tornado"]), RECS, REPS)
    assert "$700,000" in r["answer"] and "2 of 3" in r["answer"]
    assert {s["id"] for s in r["sources"]} == {"001", "002"}
    assert {m["id"] for m in r["matches"]} == {"001", "002", "003"}
def test_all_null_is_not_zero():
    r = run_plan(plan(intent="aggregate", operation="sum", field="hail_size_in", event_types=["Tornado"]), RECS, REPS)
    assert "None of the 3" in r["answer"] and "$0" not in r["answer"]
def test_max_ties_list_all(): ...      # two records share max wind 70 → both ids in sources
def test_no_matches(): ...             # states=["Atlantis"] → answer starts "No reports match", matches == []
def test_search_returns_excerpt(): ... # search "zoo" → first match is the zoo report, quote is a substring of its text
def test_unsupported(): ...            # intent unsupported → "don't contain", sources == []
```

- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Commit `feat: search and calculation executor`.

### Task 8: API

**Files:** Create `storm/api.py`, `tests/test_api.py`.

**Interfaces — Produces:**
- `POST /api/ask {"question": str}` → `run_plan` output
- `GET /api/records` → all match_rows
- `GET /` → `static/index.html`

Records and reports are loaded once at startup. On `LLMError` or a missing key, `/api/ask` returns HTTP 200 with `{"answer": "Sorry — the question service isn't available right now (<short reason>). You can still browse all reports below.", "intent": "error", "sources": [], "matches": []}`.

- [ ] **Step 1: Failing tests** with FastAPI `TestClient`: `/api/records` returns 300 rows; `/api/ask` with `interpret` monkeypatched to raise `LLMError` returns 200 with intent `"error"`; with `interpret` returning a sum plan, the answer contains "$".
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Commit `feat: api`.

### Task 9: Web page

**Files:** Create `static/index.html`.

Layout per the spec:
- Header: "Storm Desk: ask about 300 US storm reports (2025)"
- Question box + Ask button + 4 example chips:
  - "Show me storms that damaged schools"
  - "What was the total property damage from tornadoes?"
  - "Where was the biggest hail?"
  - "How much did insurers pay out?"
- Loading state and answer card
- Sources: id + quoted words. Clicking opens the full report text with the quote highlighted with `<mark>`.
- Matching-reports table: Id, Date, State, County, Event, Damage $, Wind mph, Hail in, Summary. Empty values show "—", not 0.
- Leaflet map (OpenStreetMap tiles) with pins for matches that have lat/lon; a pin popup shows id + summary. A line below the map: "N of M matching reports have no location and aren't shown on the map."
- Before any question, the table and map show all 300 reports.
- Collapsible "How I worked this out" showing the plan in plain words (not raw JSON).

- [ ] **Step 1:** Build the page. Start with `uvicorn storm.api:app` and open it in a browser.
- [ ] **Step 2:** Verify by hand: each example chip gives an answer. Sources open and the highlight is visible. A no-location report appears in the table but not on the map. Stopping the network to Gemini (blank key) shows the friendly error while the table still loads.
- [ ] **Step 3: HUMAN CHECKPOINT.** The user tries it as a non-technical user and notes friction.
- [ ] **Step 4:** Commit `feat: web page`.

### Task 10: One-command start, README, wrap-up

**Files:** Create `run.sh`, `README.md`.

- [ ] **Step 1:** `run.sh` creates `.venv` if missing, `pip install -r requirements.txt`, warns if `.env` is missing (copy from `.env.example`), starts `uvicorn storm.api:app --port 8000`, and prints `Open http://localhost:8000`. `chmod +x`.
- [ ] **Step 2:** README sections:
  - one command (`./run.sh`)
  - getting a free Gemini key
  - how it works (5 lines)
  - re-running extraction
  - human review and the list of overrides
  - known gaps ("what doesn't work yet")
  - "What I'd do next" (exactly 3 lines)
- [ ] **Step 3:** Fresh-clone test: clone the repo into a temporary folder, copy in the real `.env`, run `./run.sh` → the page loads and one question answers. Then `pytest -q` → all pass.
- [ ] **Step 4:** Commit `docs: readme and run script`. The user pushes to GitHub, records the 3-minute video, and finishes `agent_prompts.md`.
