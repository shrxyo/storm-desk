# Storm Desk: Design

Date: 2026-12-18. Source documents: `ASSIGNMENT.pdf`, `Storm_Desk_Problem_Statement.docx`, `storm_reports.csv`.

## Intent

This is a take-home assignment. An insurance underwriter wants to ask plain-English questions about 300 NOAA storm reports and trust the answers. We turn every report into an evidence-backed record (`records.jsonl`), then serve a small app: one question box, an answer with sources, a table of matching reports, and a map.

Scoring: Records 35 (checked automatically against NOAA's own coded figures), Answers 25, Usability for a non-technical user 20, Plan and AI workflow 20. Budget is about 4 hours, with a hard stop at 6. There is a 15-minute follow-up call: run the app, answer 3 new questions, and make one small live change with the AI tool. The code must stay simple enough to change live.

## Goals

- `records.jsonl`: one line per report, in exactly the schema from the assignment's worked example. Every non-summary field is `{"value", "quote"}`, and `damaged` is a list of `{"value", "quote"}` (or `{"value": null, "quote": null}` when no damage is stated). Quotes are verbatim substrings of the report text. Unstated facts are `{"value": null, "quote": null}`.
- An API that takes a question and returns an answer, the report ids used, exact excerpts, and matching reports. Search for "show me…" questions; Python arithmetic for count, total, average, biggest and smallest; an explicit "not in the data" when the data can't answer.
- One web page: question box, answer, sources (report id plus exact words, expandable to the full report), matching-reports table, and a map with pins only for reports that have lat/lon.
- `README.md` that starts the app with one command. `PLAN.md` (10–20 lines, written and saved before any code). `agent_prompts.md` logging the prompts given to the coding agent.

## Non-goals

- No forecasting, pricing or claims estimates. No external data, and never NOAA's coded figures (they are what we're scored against).
- No vector database, no auth, no deployment, no fine-tuning.
- No visual polish beyond clear and readable.

## Anti-goals (failure even if it "works")

- A value with no verbatim quote, or a quote that doesn't support the value.
- Recording 0 where the report is silent (missing ≠ zero).
- The model doing arithmetic, or totals computed over only the top-k search hits rather than every matching record.
- Answering an unsupported question (for example, insurance payouts) with an invented number.
- An API key committed to the repo.

## Constraints

- Free tools only. LLM: **Google Gemini Flash, free tier** (user has a key). The key lives in `.env` (git-ignored) as `GEMINI_API_KEY`, and `.env.example` is committed.
- Machine: 8 GB M2 Mac, Python 3.12, Node 25.
- The folder is not yet a git repo. A repo is needed for submission.

## Data facts (from inspecting the CSV)

- 300 reports. 103 have no lat/lon. Text runs 200–4,495 chars (median about 325). All dates fall in 2025.
- Sparse numbers: about 17 reports contain `$`, about 39 mention an EF rating, 2 mention knots, and about 25 mention hail.
- Tricky phrasings seen:
  - Number words ("Three fatalities", "seven people sustained… injuries").
  - Combined negatives ("No reports of injuries, damages, or fatalities" → injuries 0 and deaths 0).
  - "number of injuries was unknown" → null.
  - Several counts in one report (SD-0214: "a total of 3 fatalities").
  - Dollar forms: `$29,813.00`, `$25 million`, `$2.65 million`, `$500 thousand`, `$1 million plus`.
  - Knot ranges ("39 to 48 knots").
  - Hail by object beyond the assignment's three examples: penny, half dollar, ping pong, golf ball, tennis ball, baseball, DVD, "giant".
  - Multi-segment tornado narratives that mention EF ratings and fatalities for other segments.

## Record schema (copied from ASSIGNMENT.pdf; key names and order are fixed)

One JSON object per line, in CSV order. Keys appear in exactly this order:

```
id                  "SD-0001"  (plain string, copied from CSV; no other CSV columns in the record)
event_type          {"value": <one of the 23 types>, "quote": str}   (or both null)
deaths              {"value": int|null, "quote": str|null}
injuries            {"value": int|null, "quote": str|null}
property_damage_usd {"value": number|null, "quote": str|null}
hail_size_in        {"value": number|null, "quote": str|null}
wind_speed_mph      {"value": int|null, "quote": str|null}
tornado_rating      {"value": "EF0".."EF5"|null, "quote": str|null}
damaged             [{"value": <category>, "quote": str}, ...]   (or {"value": null, "quote": null} if nothing stated)
summary             str (one sentence, ≤30 words)
```

The 23 event types are: Avalanche, Blizzard, Coastal Flood, Debris Flow, Drought, Dust Storm, Excessive Heat, Extreme Cold/Wind Chill, Flash Flood, Flood, Hail, Heat, Heavy Rain, Heavy Snow, High Wind, Ice Storm, Lightning, Rip Current, Strong Wind, Thunderstorm Wind, Tornado, Wildfire, Winter Storm.

The damage categories are: homes, mobile homes, businesses, schools, churches, farm buildings, vehicles, trees, power lines, roads, bridges, crops, boats, other.

The API and page join records to CSV metadata (state, county, date, lat/lon) by `id` at load time.

## Extraction rules for ambiguous cases (calls made during design review)

- **Multi-county tornado narratives** (for example SD-0214 Cass and SD-0158 Ransom share text): use the figures stated for *this row's county* segment when the text breaks them out ("statistics for the Cass County portion… EF-4… a total of 3 fatalities"). Otherwise use what the narrative states overall. The `county` value is passed to the model with the text.
- **Wind speed for tornadoes:** filled when the text states an mph or knot figure ("estimated peak wind was 115 mph"), because the assignment defines the field as the highest stated wind speed. Estimated and measured speeds count equally.
- **Conflicting numbers:** the highest stated value wins for wind and hail, whether measured or estimated. An explicit inch figure and an object size are compared on the same scale. When the text gives both knots and mph, convert and take the max.
- **"No damages" and similar phrases:** `property_damage_usd` stays null; the field needs a stated dollar amount. Only injuries and deaths get 0 from a negation, and only for the casualty type the negation names. "Monetary damage estimates were not available" → null.
- **Casualties:** count people killed or injured as stated, including indirect ones the text attributes to the event. When the text gives a total ("a total of 3 fatalities"), use the total for this county segment; don't add up partial mentions yourself.
- **Encoding:** some texts contain mojibake (`���`). Quotes are matched against the raw CSV text exactly as read (UTF-8, no cleanup), so quotes stay byte-identical substrings.

## Approaches considered

1. **The model drafts each record, and code checks it. (Chosen.)** Gemini returns the full record per report as structured JSON. Python validates and normalizes every field and nulls anything it can't verify. This handles varied wording, and nothing unverifiable gets through.
2. Pattern matching first, the model fills the gaps. It's predictable, but brittle on unusual wording and costs more code inside a 4-hour budget.
3. Trust the model's output as is. It's fastest, but it loses points on non-verbatim quotes and guessed numbers.

The user picked approach 1.

## Design

### Extraction pipeline (`extract.py`, run once, output committed)

1. Read the CSV. For each report, call Gemini Flash with:
   - a prompt that holds the rules (closest event type from the 23-item list, allowed damage categories, null-when-silent, 0 only when the text says none, highest value for ranges or several measurements, verbatim quotes),
   - the worked example from the assignment as a few-shot example,
   - a JSON response schema.

   Temperature 0. Responses are cached per report id in `cache/` so reruns are free and resumable. Rate limiting and retry-on-429 respect free-tier limits.
2. **Validator** (pure Python, unit-tested), applied per field:
   - **Missing pairs.** If either value or quote is null after checks, both become null.
   - **Quote check.** The quote must be an exact substring of the report text. If it isn't, try a whitespace- and case-normalized match and replace it with the exact original span. If that fails, set the field to null and null.
   - **Value re-derivation from the quote.** The value must be derivable from its own quote:
     - `property_damage_usd`: parse `$` amounts, including million/thousand/K/M and `.00`.
     - `wind_speed_mph`: knots × 1.15, rounded to an integer; take the max of a range.
     - `hail_size_in`: an explicit inch figure, or an object name looked up in a size table (assignment values: quarter 1.00, golf ball 1.75, baseball 2.75; plus standard NWS sizes: penny 0.75, nickel 0.88, half dollar 1.25, ping pong 1.50, egg 2.00, tennis ball 2.50, softball 4.00, grapefruit 4.00, DVD 4.75). An unknown object ("giant size") stays null.
     - `tornado_rating`: must match `EF-?[0-5]` in the quote, stored as `EF0`–`EF5`.
     - `deaths` and `injuries`: digits or number words. A value of 0 requires a negation in the quote ("no", "none", "0").
     - If the model's value disagrees with what the quote yields, the derived value wins. If nothing can be derived, null.
   - `event_type` must be one of the 23 allowed strings. `damaged` items must use allowed categories, each with its own verified quote; duplicates are dropped.
   - `summary`: one sentence, ≤30 words. If longer, it is trimmed or the model is re-asked once.
3. Write `records.jsonl` in CSV order, plus a small validation report (how many fields were nulled by each rule) to eyeball problems.
4. Milestones, per the assignment: 1 report hand-checked → 10 hand-checked → all 300.

### Human review step (about 30–40 min of the user's time)

Code checks catch made-up quotes and unsupported numbers. They do **not** catch a wrong reading backed by a real quote (wrong event type, the wrong county's figures, the wrong damage category) or a fact the model missed. A person reviews for those, in a targeted way:

1. **Calibration.** The user checks every field of report 1, then of reports 1–10, before the full run. Mistakes lead to prompt or validator changes, not hand edits.
2. **Review list after the full run.** `review.py` writes `review.md`: each flagged record next to its report text, with the reason it was flagged. Flags:
   - the text contains a pattern for a field (`$`, mph, knots, `EF`, killed/fatal/died, injur, hail size words) but that field is null;
   - the validator nulled or overrode a value the model gave;
   - the report is long (over 1,500 chars) or covers several counties;
   - a random sample of 10 unflagged records, to estimate the error rate of the rest.

   Expected size is about 40–60 records.
3. **Fix the cause, then re-run.** Findings become prompt or validator changes, and a re-run is cheap thanks to the cache. Any remaining one-off fixes go in `overrides.json` (id, field, value, quote), are applied by `extract.py` and pass the same validator. They must come from the report text only, never from NOAA figures. Each override is listed in the README.
4. Prompts and decisions from the review are logged in `agent_prompts.md`.

### Question answering (`api.py`, FastAPI)

`POST /ask {question}` →
1. **Interpret.** Gemini turns the question into a JSON query plan only:
   - `intent`: `search` | `aggregate` | `unsupported`
   - `filters`: event_type, state, county, date range, damaged category, field-present
   - `operation`: count | sum | avg | max | min, plus `field`
   - `search_terms`
   - for unsupported, a reason

   The model never sees numbers it would add up.
2. **Execute in Python.**
   - **Search:** BM25 (`rank_bm25`) over report texts, intersected with any structured filters. Return the top matches with the best-matching sentence as the excerpt.
   - **Aggregate:** filter *all* records, compute over records whose field value is non-null, and report coverage ("$X from 4 of 11 matching reports; 7 don't state an amount"). Sources are the contributing records' field quotes. For max/min, return the record and its quote.
   - **Unsupported:** say plainly that the reports don't contain this, and why. This also applies when the plan is empty or invalid.
3. **Response:** `{answer_text, intent, plan, sources:[{id, quote}], matches:[{id, state, county, date, event_type, lat, lon, key fields, text}]}`. Answer text comes from a Python template, not free model prose, so numbers can't drift.

Other endpoints: `GET /records` (table and map data), `GET /` (the page).

### Web page (`static/index.html`)

- One file served by FastAPI. React plus Leaflet are loaded from a CDN, with no build step.
- Layout, top to bottom:
  - question box with 3–4 clickable example questions
  - answer card (with any coverage or limitation note)
  - "Sources" list (id + quoted words; click to expand the full report with the quote highlighted)
  - matching-reports table
  - map (pins only where lat/lon exist; a note says "N reports have no location")
- Plain language throughout. No JSON shown to the user (an optional "how I got this" toggle shows the query plan).

### Repo and deliverables

- `git init`; `.gitignore` covers `.env`, `cache/` and `__pycache__`.
- `README.md` with one command, for example `./run.sh` (creates a venv, installs requirements, starts uvicorn, prints the URL). The README also covers how to re-run extraction, what doesn't work yet, and 3 lines of "what I'd do next".
- `PLAN.md` is written and committed first. **Hard limit: 10–20 lines** (assignment rule): tasks in order, a time guess for each, and which are delegated to the AI agent. One line per task, no sub-bullets. The detailed step-by-step build plan lives separately in `docs/superpowers/plans/`, and `PLAN.md` is its condensed summary. `agent_prompts.md` is appended to as we go.

## Left to the builder

- File and module layout beyond the names above, prompt wording, BM25 tokenization, and the exact table columns.
- Exact Gemini model id and rate-limit pacing (check the current free tier at build time).
- How many example questions to show and which ones.
- Test framework (pytest), and the depth of tests beyond the validator and aggregations.
