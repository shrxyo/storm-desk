# Storm Desk: project context

Take-home project: extract a structured record from each of 300 NOAA storm reports (2025), then answer plain-English questions about them with the exact report words as evidence. Read this first, and keep the **Status**, **Open decisions** and **Progress log** sections current after each piece of work.

## The assignment

- Sources: `ASSIGNMENT.pdf`, `Storm_Desk_Problem_Statement.docx`, `storm_reports.csv` (id, state, county, date, time, lat, lon, text).
- Deliverables: `records.jsonl` (300 records), a FastAPI app, one web page (question box, answer with sources, table, map), `PLAN.md` (10-20 lines), `agent_prompts.md`, a README with a one-command start, and a 3-minute recording.
- Scoring: records 35 (checked automatically against NOAA's coded figures, which we don't have), answers 25, usability 20, plan and AI workflow 20. Time budget: about 4 hours, stop at 6.
- Rules: free tools only. Use the report text only. No keys or passwords in the repo: keys live in `.env` (git-ignored), and their values are never printed.

## How it works

1. **Extract** (`storm/extract.py`): the model drafts a record per report. Raw drafts are cached in `cache/v4-<id>.json`, so a re-run makes no API call for those reports. `records.jsonl` is written only when the run ends.
2. **Override** (`overrides.json`): one-off human decisions, applied to the draft before validation. A null override means "leave it empty", and `review.md` stops flagging that field.
3. **Validate** (`storm/validate.py`, `storm/normalize.py`): plain Python. Quotes must be word for word, and each value is re-derived from its own quote. Anything unverifiable becomes a null pair. Changes are logged in `validation_log.jsonl` (git-ignored).
4. **Review** (`storm/review.py`): writes `review.md` (git-ignored) with flagged records that aren't approved yet, including any with no event type. Approvals are in `approved.json`; a report returns only if its values or quotes change.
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

Restart the server after extraction or after any change to code, the question prompt or `.env`: all of them are read once at startup, so a running server keeps the old behavior.

## User rulings (do not reverse without asking)

Records:
- Every field except `summary` is a `{value, quote}` pair; both are null when the report doesn't say it. That includes `damaged`: a null pair, never `[]`.
- A closure (snow, visibility, high water) is not damage. Trees that fell and blocked a road are damaged trees.
- Short, localized wind-damage reports are Thunderstorm Wind, as in the assignment's example. Widespread or long-lasting wind is High Wind. SD-0007 stays High Wind.
- Event type is filled when the text describes the weather or localized wind damage, and left null when neither is stated (SD-0091, 0168, 0179).
- People struck by lightning who survive count as injured (SD-0192 = 3). "Number of injuries was unknown" stays null (SD-0096).
- Street flooding and high water on roads are Flash Flood. Rainfall totals are Heavy Rain (the allowed list has no "Rainfall").
- One death or injury described without a number ("pronounced dead", "was badly injured") counts as 1.
- Heat-caused and heat-contributed deaths both count.
- Property damage is the sum of all costs stated. Wildfire costs ("it had cost $ 0.5M") count too: they cover firefighting, smoke health impacts, disrupted infrastructure and rehabilitation (2026-12-20).

Working style:
- Extraction uses `openai/gpt-oss-120b` only, with no fallback model. Page questions use `openai/gpt-oss-20b` on Groq (`QUERY_PROVIDER=groq` in `.env`; Gemini was used briefly on 2026-12-19).
- Keep the first 152 records as they are, although some came from another model (see Known gaps).
- `review.md` shows only currently flagged reports that aren't approved.
- `PLAN.md` has no per-step time estimates.
- Build natively in the session, test first. Log user prompts in `agent_prompts.md`.

## Model limits (Groq free tier)

- Per model, read from Groq's own responses on 2026-12-19: 200,000 tokens a day, 100 requests a day, 8,000 tokens a minute. Extraction hits the **token** cap first (92 reports used nearly all of it), so run 1 worker at 2 a minute.
- The daily allowance frees up gradually (about 8,300 tokens an hour), not all at once. A run that hits the cap skips those reports without retrying; run the same command again later.
- Page questions use `QUERY_PROVIDER` (now `groq`), separate from extraction; on Groq they use `GROQ_QUERY_MODEL` (`openai/gpt-oss-20b`). Plans are cached in `cache/q-*.json`; the cache key ignores the model, so plans cached from Groq are still reused.
- Changing the extraction prompt and bumping `PROMPT_VERSION` discards every cached draft, which costs 300 new requests.
- `cache/` is git-ignored and is the only copy of the raw drafts. Don't delete it.
- Gemini is still supported (`LLM_PROVIDER=gemini`), but its free tier allowed only about 20 requests a day.

## Status (2026-12-20)

- Extraction: all 300 records are in `records.jsonl`; no failures. The last 54 are not committed yet.
- Review: none waiting. 67 reports approved: the 37 flagged ones plus 30 random spot checks (3 rounds of 10). Only SD-0294 and SD-0280 needed a change (SD-0286 was changed, then restored when the user decided wildfire costs count), so 28 of 30 were right as extracted.
- Evaluation: the 26 hand-checked reports match fully. They were used to settle the rules, so this is not an accuracy estimate for new reports. Questions (on all 300 records, 2026-12-20): 14 of 16; both misses (biggest hail, average hail in Texas) give the right figure but filter to Hail reports, so the report count differs from the expected one.
- App and page work. The report popup has not been click-tested.

## Open decisions (waiting on the user)

- None. Ideas the user wants noted, no change yet: a tornado with several ratings in one incident (SD-0086) might report all of them; more than one event type per report (SD-0280 is both heavy rain and flash flooding). Today each field keeps one value.

## Question model tests (2026-12-19, `eval/questions.json`)

The user considered moving questions off Groq and decided to keep `gpt-oss-20b`.

- Gemini `gemini-3.1-flash-lite`: 8 of 14 with the current plan schema, 9 of 14 with every plan field required. With required fields, 4 of the 5 misses had the right figure but a different report count; the fifth found 1 of 10 bridge reports. About 1 s each, 15 requests a minute.
- Local Ollama `qwen2.5:3b-instruct`: 8 of 14, and 2 of 14 with required fields. Its misses drop filters and give wrong totals.
- Current `gpt-oss-20b` on Groq: 13 of 14 (on the first 152 records).

## Known gaps

- The first 152 drafts don't record their model. Most came from `gpt-oss-120b`, but a small share came from the qwen fallback (`qwen/qwen3.8-27b`), per the user's check of the Groq dashboard on 2026-12-20. Earlier notes said "at least 52" by the 100-a-day cap; that estimate was too high. Which reports is unknown. Later cache files record the model in `_model`.
- "Show me storms that damaged schools" returns 7 reports, but no record has damaged=schools: the rest are text matches for "school" (SD-0125 "High School Hill", SD-0127 schools closed). Chosen as the thing that doesn't work yet for the video. Not fixed.
- SD-0197's summary ends in a dangling "or.": trimming to 30 words cut it mid-sentence. The user looked at it and said it was fine.
- SD-0158's wind is 266 mph, a researchers' estimate in the text; the report lists "greater than 210 mph" officially. SD-0119's wind is 60 mph, though a 67 kt gust is also reported. The user accepted both.

## Remaining work

1. The user records the 3-minute video (3 questions, open one answer's sources, show one thing that doesn't work yet), then replies to the email with the repo link, `records.jsonl`, `PLAN.md` and `agent_prompts.md` (all in the repo).
2. Optional, parked: deploy the app. The submission email does not ask for a hosted site. If done: visitors enter their own Groq key, no key on the server; design not agreed.

## Progress log

**2026-12-18**
- Design, plan and all the code: parsers, validator, extraction, question planner, search and calculations, API, page, README draft.
- Moved extraction from Gemini to Groq because of Gemini's daily limit. Prompt revised to v4 after the user's first rulings.
- Changed `damaged` to a null pair when nothing is stated. Extracted the first 152 reports. Fixed React error #62, which stopped the page loading.
- Gave page questions their own model and cached their plans. Built the evaluation.

**2026-12-19**
- Applied the user's review: new validator rules plus overrides for SD-0072, SD-0122 and SD-0165. Later settled 17 empty event types and 4 injury counts the same way.
- Made extraction single-model, recorded the model per draft, and made it stop retrying at the daily cap.
- Moved page questions to Gemini for now with a new `QUERY_PROVIDER` setting; extraction stays on Groq. Question evaluation not re-run on Gemini.
- Extracted 94 more reports (246 total). Added approvals so `review.md` lists only unapproved flags.

**2026-12-20**
- Extracted the last 54 reports (300 total); the earlier 246 records are unchanged. 97 tests pass.
- Moved page questions back to `openai/gpt-oss-20b` on Groq. Question evaluation on 300 records: 13 of 14.
- Applied the user's review of the 13 flagged records: SD-0229 Heavy Rain; SD-0241, SD-0247 event type empty; SD-0265 hail size empty; summaries rewritten for SD-0112 and SD-0241. All approved.
- Search now matches plurals like "tornadoes", "injuries" and "churches" to their singular.
- Spot-checked 30 random reports with the user; changes: SD-0294 now $5,000,000 with a 'may have exceeded' summary, SD-0280 Flash Flood. The dollar parser now reads "5 million" without a $ when the quote mentions damage, cost or loss.
- Rewrote the README for Groq, kept short for interviewers (the user asked for only the most important details), updated PLAN.md to Groq and the `run.sh` first-run message.
- Whole-branch review (2026-12-20) found and fixed five issues, each with a test first: calculations ignored topic words ("average damage from reports mentioning zoo"), partial dates such as `2025-03` matched nothing, ages ("62-year-old") were read as death counts, unexpected errors in `/api/ask` crashed instead of answering, and `run.sh` didn't check for Python 3.10+ (the Mac's own `python3` is 3.9). Not fixed (minor, from the same review): "quarter mile" in a hail quote reads as a quarter-sized stone; a closure rule can drop a trees category for "Trees blocked the road"; a half-written cache file would stop an extraction run; map popups don't escape text.
- Count answers now quote the words behind the filter (damage, injuries, rating) instead of the event type.
- Fixed the planner for "How many injuries ..." (it counted reports instead of summing injuries): prompt rule and example, two new eval questions. Questions: 14 of 16.
- Fixed a test that let `.env`'s `QUERY_PROVIDER` through and called the real Gemini API.
- Merged `build` into `main` (fast-forward) and published it as a public repo: https://github.com/shrxyo/storm-desk (remote `origin`, branch `main`). A fresh clone from GitHub starts with `./run.sh`, serves 300 records and passes its tests. Before publishing: no keys in history, `.env` never tracked. The repo includes the assignment PDF and problem statement.

More detail: `docs/superpowers/specs/` (design), `docs/superpowers/plans/` (build plan), `agent_prompts.md` (every prompt).
