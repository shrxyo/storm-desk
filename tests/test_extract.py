import copy, json
from storm import extract, llm
from storm.data import load_reports
from storm.schema import EVENT_TYPES, FIELD_ORDER
from tests.fixtures import ZOO_RECORD


def test_load_reports_keeps_raw_text():
    reps = load_reports()
    assert len(reps) == 300
    assert reps["SD-0003"]["lat"] is None
    assert isinstance(reps["SD-0001"]["lat"], float)
    assert "\n\n" in reps["SD-0007"]["text"]


def test_build_prompt_contains_rules_and_text():
    row = load_reports()["SD-0214"]
    p = extract.build_prompt(row)
    assert all(e in p for e in EVENT_TYPES)
    assert "Cass" in p and row["text"] in p and "null" in p


def test_extract_writes_ordered_records(tmp_path, monkeypatch):
    def fake(prompt, schema, cache_key=None, **kw):
        d = copy.deepcopy(ZOO_RECORD); d.pop("id"); return d
    monkeypatch.setattr(llm, "call_json", fake)
    out, log = tmp_path / "r.jsonl", tmp_path / "v.jsonl"
    extract.run(ids=["SD-0004", "SD-0001"], out_path=out, log_path=log, rpm=0)
    lines = [json.loads(l) for l in out.read_text().splitlines()]
    assert [l["id"] for l in lines] == ["SD-0001", "SD-0004"]
    assert all(list(l) == FIELD_ORDER for l in lines)
    # zoo quotes aren't in these reports, so every field is nulled
    assert lines[0]["wind_speed_mph"] == {"value": None, "quote": None}
    assert len(log.read_text().splitlines()) == 2


def test_overrides_applied_and_validated(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "call_json", lambda p, s, cache_key=None, **kw: {"summary": "x"})
    ov = tmp_path / "o.json"
    ov.write_text(json.dumps([{"id": "SD-0001", "field": "tornado_rating", "value": "EF2", "quote": "An EF-2 tornado"}]))
    out = tmp_path / "r.jsonl"
    extract.run(ids=["SD-0001"], out_path=out, log_path=tmp_path / "v.jsonl", overrides_path=ov, rpm=0)
    rec = json.loads(out.read_text())
    assert rec["tornado_rating"] == {"value": "EF2", "quote": "An EF-2 tornado"}


def test_parallel_workers_keep_csv_order(tmp_path, monkeypatch):
    import random, time as _t
    def fake(prompt, schema, cache_key=None, **kw):
        _t.sleep(random.random() / 50); return {"summary": cache_key}
    monkeypatch.setattr(llm, "call_json", fake)
    ids = ["SD-0005", "SD-0001", "SD-0003", "SD-0002", "SD-0004"]
    out = tmp_path / "r.jsonl"
    extract.run(ids=ids, out_path=out, log_path=tmp_path / "v.jsonl", rpm=0, workers=4)
    assert [json.loads(l)["id"] for l in out.read_text().splitlines()] == sorted(ids)


def test_failed_report_is_skipped_not_fatal(tmp_path, monkeypatch):
    def fake(prompt, schema, cache_key=None, **kw):
        if cache_key.endswith("SD-0002"):
            raise llm.LLMError("503")
        return {"summary": "ok"}
    monkeypatch.setattr(llm, "call_json", fake)
    out = tmp_path / "r.jsonl"
    failed = extract.run(ids=["SD-0001", "SD-0002", "SD-0003"], out_path=out, log_path=tmp_path / "v.jsonl", rpm=0, workers=2)
    assert failed == ["SD-0002"]
    assert [json.loads(l)["id"] for l in out.read_text().splitlines()] == ["SD-0001", "SD-0003"]


def test_log_includes_possible_misses(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "call_json", lambda p, s, cache_key=None, **kw: {"summary": "x"})
    log = tmp_path / "v.jsonl"
    extract.run(ids=["SD-0001"], out_path=tmp_path / "r.jsonl", log_path=log, rpm=0)
    entry = json.loads(log.read_text())
    assert set(entry["possible_misses"]) == {"wind_speed_mph", "tornado_rating"}


def test_extraction_uses_only_the_main_model(tmp_path, monkeypatch):
    # user ruling: one model for every report, never a smaller fallback
    monkeypatch.setenv("GROQ_MODEL", "big-model")
    monkeypatch.setenv("GROQ_FALLBACK_MODELS", "small-model")
    seen = []
    def fake(prompt, schema, cache_key=None, models=None):
        seen.append(models); return {"summary": "x"}
    monkeypatch.setattr(llm, "call_json", fake)
    extract.run(ids=["SD-0001"], out_path=tmp_path / "r.jsonl", log_path=tmp_path / "v.jsonl", rpm=0)
    assert seen == [["big-model"]]
