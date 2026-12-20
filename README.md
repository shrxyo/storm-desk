# Storm Desk

Ask plain-English questions about 300 NOAA storm reports (2025) and see the exact report words behind every answer.

## Start it

You need macOS or Linux with Python 3.12 (or `uv`) and an internet connection. Everything else installs itself.

1. In a terminal, go to the project folder and run:
   ```bash
   ./run.sh
   ```
   The first run creates a `.venv`, installs the dependencies, creates a `.env` file and starts the app. It takes a minute or so.
2. Open **http://localhost:8000**. You can already browse the table and map of all 300 reports.
3. To ask questions, get a free Groq key at https://console.groq.com/keys, open `.env` in the project folder and paste it after `GROQ_API_KEY=` (no spaces or quotes). The key stays on your computer; `.env` is git-ignored.
4. Stop the app with `Ctrl+C` and run `./run.sh` again. It reads the key at startup, so this restart is needed.
5. Reload the page and type a question, or click one of the examples.

If port 8000 is busy, use `PORT=8001 ./run.sh` and open http://localhost:8001. Extraction is already done (`records.jsonl` is committed), so there is nothing else to run.

## How it works

1. **Extract** (`storm/extract.py`): a model (Groq `gpt-oss-120b`) drafts a record per report. `storm/validate.py` then checks it in plain Python: every quote must appear word for word in the report, every number is re-derived from its own quote, and anything unverifiable becomes `{"value": null, "quote": null}`.
2. **Review** (`storm/review.py`): lists flagged records for a human check; decisions are saved in `approved.json` and, for one-off fixes, `overrides.json` (each with a reason, still validated).
3. **Ask** (`storm/query.py`): a small model (`gpt-oss-20b`) turns a question into a plan: search, calculate or not-in-the-data. It never does arithmetic.
4. **Answer** (`storm/answer.py`): Python runs the plan over all records (keyword search, counts, totals, averages, highest, lowest), says how many reports stated the value, and lists report ids with the supporting words.
5. **Page** (`static/index.html`): question box, answer, sources (click for the full report with the evidence highlighted), table and map.

```bash
.venv/bin/python -m storm.extract --workers 1 --rpm 2   # extract what isn't cached (Groq's free tier is ~90 reports a day)
.venv/bin/python -m storm.review                        # review.md: flagged records not yet approved
.venv/bin/python -m storm.evaluate                      # writes eval/results.md
.venv/bin/python -m pytest -q                           # tests
```

Restart the server after changing code, the question prompt or `.env`.

## Evaluation

- 26 hand-checked reports match on every field (they were used to settle the rules, so this is not an accuracy estimate).
- 30 random reports checked by hand: 28 right as extracted.
- 16 test questions: 14 give the expected answer; both misses give the right figure but filter to Hail reports, so the report count differs.

## What doesn't work yet

- The first 152 records were drafted mostly by `gpt-oss-120b`, but a small share came from the fallback model `qwen/qwen3.8-27b` (seen in the Groq usage dashboard) after the main model's daily limit ran out. The drafts didn't record which model wrote which, so we can't say which reports. The other 148 are all `gpt-oss-120b`.
- One value per field: a tornado with several ratings keeps the peak one, and a report that is both heavy rain and flash flooding gets one event type.
- Descriptions aren't measurements ("larger than a golf ball" leaves hail size empty).
- Questions depend on a small model's reading; it can pick the wrong calculation.

## What I'd do next

1. Allow several event types and tornado ratings per report.
2. Re-extract the first 152 on the main model and hand-check a larger sample.
3. Host the app with a box where each visitor enters their own Groq key.
