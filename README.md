# Storm Desk

Ask plain-English questions about 300 NOAA storm reports (2025) and see the exact report words behind every answer.

## Start it (one command)

```bash
./run.sh
```

Then open http://localhost:8000. The first run creates `.venv`, installs dependencies, and creates `.env` from `.env.example`. Put a free Gemini API key (https://aistudio.google.com/apikey) in `GEMINI_API_KEY` to ask questions. Without a key, the table and map still work.

Requirements: Python 3.12 (or `uv`), and an internet connection for Gemini, the map tiles and the page's libraries (React, Leaflet, loaded from a CDN).

## How it works

1. **Extraction** (`storm/extract.py`, run once; output committed as `records.jsonl`). Gemini drafts a record for each report. Then `storm/validate.py` checks it in plain Python:
   - every quote must appear word for word in the report;
   - every number is re-derived from its own quote (knots × 1.15, hail objects → inches, "$2.5 million" → 2500000);
   - a 0 for deaths or injuries needs explicit "no …" wording;
   - anything that can't be verified becomes `{"value": null, "quote": null}`.
2. **Human review** (`storm/review.py` → `review.md`) lists records worth a second look: a number in the text but an empty field, values the validator changed, long or multi-county reports. Approved records (`approved.json`) drop off the list; `--spot-checks 10` adds random unflagged ones. Fixes go into the prompt or validator. Remaining one-off fixes go in `overrides.json`, taken only from the report text, and pass the same validator.
3. **Questions** (`storm/query.py`). Gemini only turns the question into a query plan: *search*, *calculate* (count / total / average / highest / lowest, with filters) or *not in the data*.
4. **Answers** (`storm/answer.py`). Python runs the plan over **all** records:
   - "show me" questions use BM25 keyword search over the report texts;
   - calculations skip unknown values and say how many reports stated the value ("from 2 of 3 matching reports");
   - every answer lists report ids and the exact supporting words.
5. **Page** (`static/index.html`): question box, answer, sources (click to read the full report with the evidence highlighted), a table, and a map. Reports without coordinates have no pin but stay in the table.

## Re-running extraction

```bash
.venv/bin/python -m storm.extract                      # all 300; cached per report in cache/, resumable
.venv/bin/python -m storm.extract --ids SD-0001,SD-0007 # just some reports
.venv/bin/python -m storm.review                       # writes review.md: flagged records not yet approved
.venv/bin/python -m storm.review --approve SD-0001     # approve a record; it returns only if its values change
.venv/bin/python -m pytest -q                          # tests
```

Model settings live in `.env`: `GEMINI_MODEL`, `GEMINI_FALLBACK_MODELS`, `GEMINI_THINKING`. With Groq, questions use `GROQ_QUERY_MODEL` (default `openai/gpt-oss-20b`), separate from the extraction model, and each question's plan is cached in `cache/q-*.json`, so asking the same question again costs no request.

## Overrides

None yet.

## Evaluation

`.venv/bin/python -m storm.evaluate` writes `eval/results.md`:

- **Records:** `records.jsonl` scored against 26 hand-checked reports in `eval/gold_records.json` (values read from the report text, not from the model). Per field: correct, wrong, missed, extra. No model calls.
- **Questions:** each question in `eval/questions.json` has a hand-written plan. The model's plan and the hand-written one run through the same Python code and must give the same answer and reports. One request per new question, none once its plan is cached.

## What doesn't work yet

- To be filled in after the full extraction run and review.

## What I'd do next

1. To be filled in.
2.
3.
