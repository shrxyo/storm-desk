# Storm Desk: project context

Take-home project: extract a structured record from each of 300 NOAA storm reports (2025), then answer plain-English questions about them with the exact report words as evidence. Read this first, and keep the **Status**, **Open decisions** and **Progress log** sections current after each piece of work.

## The assignment

- Sources: `ASSIGNMENT.pdf`, `Storm_Desk_Problem_Statement.docx`, `storm_reports.csv` (id, state, county, date, time, lat, lon, text).
- Deliverables: `records.jsonl` (300 records), a FastAPI app, one web page (question box, answer with sources, table, map), `PLAN.md` (10-20 lines), `agent_prompts.md`, a README with a one-command start, and a 3-minute recording.
- Scoring: records 35 (checked automatically against NOAA's coded figures, which we don't have), answers 25, usability 20, plan and AI workflow 20. Time budget: about 4 hours, stop at 6.
- Rules: free tools only. Use the report text only. No keys or passwords in the repo: keys live in `.env` (git-ignored), and their values are never printed.

## How it works

1. **Extract** (`storm/extract.py`): the model drafts a record per report. Raw drafts are cached in `cache/v4-<id>.json`, so a re-run makes no API call for those reports. `records.jsonl` is written only when the run ends.
2. **Override** (`overrides.json`): one-off human corrections, applied to the draft before validation.
3. **Validate** (`storm/validate.py`, `storm/normalize.py`): plain Python. Quotes must be word for word, and each value is re-derived from its own quote. Anything unverifiable becomes a null pair. Changes are logged in `validation_log.jsonl` (git-ignored).
4. **Review** (`storm/review.py`): writes `review.md` (git-ignored) with flagged records that aren't approved yet. Approvals are in `approved.json`; a report returns only if its values or quotes change.
5. **Answer** (`storm/query.py`, `storm/answer.py`, `storm/api.py`): the model turns a question into a query plan (search / aggregate / unsupported). Python does all searching and arithmetic and returns report ids and quotes. The model never calculates.
6. **Page** (`static/index.html`): React + htm + Leaflet from a CDN, no build step. In htm, `style` must be an object and classes use `className`; a string style crashes the page.
7. **Evaluate** (`storm/evaluate.py`): scores records against `eval/gold_records.json` (26 reports) and question plans against `eval/questions.json` (14 questions).

## Commands

```bash
./run.sh                                             # set up and serve http://localhost:8000
.venv/bin/python -m pytest -q                        # tests
.venv/bin/python -m storm.extract --workers 1 --rpm 2   # extract whatever isn't cached yet
.venv/bin/python -m storm.review                     # rebuild review.md
.venv/bin/python -m storm.review --approve SD-0001,SD-0002   # approve, then rebuild
.venv/bin/python -m storm.review --spot-checks 10    # also list random unflagged records
.venv/bin/python -m storm.evaluate records           # score records, no API calls
.venv/bin/python -m storm.evaluate                   # also questions: 1 request per uncached question
```

Restart the server after extraction: records are loaded at startup.

## User rulings (do not reverse without asking)

Records:
- Every field except `summary` is a `{value, quote}` pair; both are null when the report doesn't say it. That includes `damaged`: a null pair, never `[]`.
- A closure (snow, visibility, high water) is not damage. Trees that fell and blocked a road are damaged trees.
- Short, localized wind-damage reports are Thunderstorm Wind, as in the assignment's example. Widespread or long-lasting wind is High Wind. SD-0007 stays High Wind.
- Street flooding and high water on roads are Flash Flood. Rainfall totals are Heavy Rain (the allowed list has no "Rainfall").
- One death or injury described without a number ("pronounced dead", "was badly injured") counts as 1.
- Heat-caused and heat-contributed deaths both count.
- Property damage is the sum of all costs stated.

Working style:
- Extraction uses `openai/gpt-oss-120b` only, with no fallback model.
- Keep the first 152 records as they are, although some came from another model (see Known gaps).
- `review.md` shows only currently flagged reports that aren't approved.
- `PLAN.md` has no per-step time estimates.
- Build natively in the session, test first. Log user prompts in `agent_prompts.md`.

## Model limits (Groq free tier)

- Per model, read from Groq's own responses on 2026-12-19: 200,000 tokens a day, 100 requests a day, 8,000 tokens a minute. Extraction hits the **token** cap first (92 reports used nearly all of it), so run 1 worker at 2 a minute.
- The daily allowance frees up gradually (about 8,300 tokens an hour), not all at once. A run that hits the cap skips those reports without retrying; run the same command again later.
- Page questions use `openai/gpt-oss-20b` (`GROQ_QUERY_MODEL`), separate from extraction. Plans are cached in `cache/q-*.json`.
- Changing the extraction prompt and bumping `PROMPT_VERSION` discards every cached draft, which costs 300 new requests.
- `cache/` is git-ignored and is the only copy of the raw drafts. Don't delete it.
- Gemini is still supported (`LLM_PROVIDER=gemini`), but its free tier allowed only about 20 requests a day.

## Status (2026-12-19)

- Extraction: 246 of 300 records committed. The last 54 wait on Groq's token allowance.
- Review: 24 reports approved, 12 flagged and waiting.
- Evaluation: the 26 hand-checked reports match fully. They were used to settle the rules, so this is not an accuracy estimate for new reports. Questions: 13 of 14; the miss (average hail in Texas) gave the same average with a different report count.
- App and page work. The report popup has not been click-tested.

## Open decisions (waiting on the user)

- Injuries. Suggested: SD-0112 = 1, SD-0220 = 1, SD-0192 = 3 (three struck, injuries described for two), SD-0096 stays null ("number of injuries was unknown").
- 17 records have no event type, and `review.md` doesn't flag that. Suggested:
  - Thunderstorm Wind (localized wind-damage ruling): SD-0067, 0148, 0203, 0222, 0223
  - Heavy Snow: SD-0036, 0113, 0207. High Wind: SD-0155, 0202. Flood: SD-0288
  - Extreme Cold/Wind Chill: SD-0171. Dust Storm: SD-0096. Heavy Rain: SD-0087
  - Leave null: SD-0091, 0168, 0179
- Whether `review.md` should flag an empty event type.
- Which model answers page questions. The user wants a different API from Groq. Tested on `eval/questions.json` on 2026-12-19 (244 records):
  - Gemini `gemini-3.1-flash-lite`: 8 of 14 with the current plan schema, 9 of 14 with every plan field required. With required fields, 4 of the 5 misses had the right figure but a different report count; the fifth found 1 of 10 bridge reports. About 1 s each, 15 requests a minute.
  - Local Ollama `qwen2.5:3b-instruct`: 8 of 14, and 2 of 14 with required fields. Its misses drop filters and give wrong totals.
  - Current `gpt-oss-20b` on Groq: 13 of 14 (on the first 152 records).

## Known gaps

- The first 152 drafts don't record their model, and some came from the qwen fallback (at least 52 by the 100-a-day cap). Later cache files record it in `_model`.
- Search strips only a trailing "s", so "tornadoes" doesn't match "tornado" in the text.
- SD-0158's wind is 266 mph, a researchers' estimate in the text; the report lists "greater than 210 mph" officially. SD-0119's wind is 60 mph, though a 67 kt gust is also reported. The user accepted both.

## Remaining work

1. Settle the open decisions, finish extraction, and review the new flagged records.
2. Hand-check about 10 unreviewed reports for a fair accuracy estimate.
3. Fix the "tornadoes" search bug.
4. README: Groq setup (it still says Gemini), overrides, the mixed-model note, known gaps, three "what I'd do next" lines. `run.sh` also still asks for a Gemini key.
5. Test from a fresh clone, do a final review of the whole branch, then decide how to merge `build` into `main`.
6. The user records the 3-minute video.

## Progress log

**2026-12-18**
- Design, plan and all the code: parsers, validator, extraction, question planner, search and calculations, API, page, README draft.
- Moved extraction from Gemini to Groq because of Gemini's daily limit. Prompt revised to v4 after the user's first rulings.
- Changed `damaged` to a null pair when nothing is stated. Extracted the first 152 reports. Fixed React error #62, which stopped the page loading.
- Gave page questions their own model and cached their plans. Built the evaluation.

**2026-12-19**
- Applied the user's review: new validator rules plus overrides for SD-0072, SD-0122 and SD-0165.
- Made extraction single-model, recorded the model per draft, and made it stop retrying at the daily cap.
- Extracted 94 more reports (246 total). Added approvals so `review.md` lists only unapproved flags.

More detail: `docs/superpowers/specs/` (design), `docs/superpowers/plans/` (build plan), `agent_prompts.md` (every prompt).
