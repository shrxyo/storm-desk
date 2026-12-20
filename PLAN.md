# Storm Desk: Plan (written before coding)
Approach: a Groq model (gpt-oss-120b) drafts each record; Python checks every quote and number; Python does all math.
1. Set up the repo, field lists, and parsers for $ / mph / knots / hail / EF, with tests. [Agent; I review tests]
2. Build the validator: quotes must be word for word, values re-derived from quotes, empty when unsupported. [Agent]
3. Extraction prompt (Groq) with caching; extract report 1 and check every field by hand. [Agent drafts; I check]
4. Extract 10 reports, check them, fix the prompt; then run all 300. [Me + agent]
5. Generate a review list of flagged records; fix causes, keep a few text-based overrides. [Agent builds list; I review]
6. Interpret questions into a plan: search / calculate / can't answer. [Agent]
7. Keyword search and calculations over all records, with coverage and sources. [Agent; I write test cases]
8. FastAPI endpoint that returns the answer, sources and matching reports. [Agent]
9. Web page: question box, answer, sources, table, map. [Agent; I test as a non-technical user]
10. One-command start, README with "what's next", screen recording. [Me + agent]
Stop at 6 hours. All agent prompts are logged in agent_prompts.md.
