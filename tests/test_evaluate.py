import json

from storm.data import ROOT, load_reports
from storm.evaluate import GOLD_FILE, QUESTIONS_FILE, eval_questions, score_records
from storm.query import QueryPlan, clean_plan
from storm.schema import DAMAGE_CATEGORIES, EVENT_TYPES, SCALAR_FIELDS


def _f(v=None, q=None):
    return {"value": v, "quote": q}


def rec(rid, **vals):
    r = {"id": rid, **{f: _f() for f in SCALAR_FIELDS}, "damaged": _f(), "summary": ""}
    for k, v in vals.items():
        r[k] = [_f(c, c) for c in v] if k == "damaged" else _f(v, str(v))
    return r


def gold(**vals):
    g = {f: None for f in SCALAR_FIELDS}
    g["damaged"] = []
    g.update(vals)
    return g


def test_scalar_outcomes_correct_wrong_missed_extra():
    records = {"A": rec("A", event_type="Tornado", deaths=2, injuries=3),
               "B": rec("B", event_type="hail", wind_speed_mph=60)}
    golds = {"A": gold(event_type="Tornado", deaths=1, tornado_rating="EF1", injuries=3),
             "B": gold(event_type="Hail")}
    s = score_records(records, golds)["fields"]
    assert s["event_type"]["correct"] == 2          # case-insensitive match
    assert s["deaths"]["wrong"] == 1
    assert s["tornado_rating"]["missed"] == 1
    assert s["wind_speed_mph"]["extra"] == 1
    assert s["injuries"]["correct"] == 2          # A matches, B rightly empty
    assert s["hail_size_in"]["correct"] == 2        # both null: right to leave empty


def test_numbers_compare_with_tolerance():
    s = score_records({"A": rec("A", wind_speed_mph=69.0, hail_size_in=1.75)},
                      {"A": gold(wind_speed_mph=69, hail_size_in=1.75)})["fields"]
    assert s["wind_speed_mph"]["correct"] == 1 and s["hail_size_in"]["correct"] == 1


def test_damaged_scored_by_category():
    s = score_records({"A": rec("A", damaged=["homes", "trees"]), "B": rec("B")},
                      {"A": gold(damaged=["homes", "power lines"]), "B": gold(damaged=[])})["fields"]["damaged"]
    assert (s["correct"], s["missed"], s["extra"]) == (1, 1, 1)
    assert s["records_exact"] == 1                  # B: null pair vs nothing damaged counts as exact


def test_gold_id_without_record_is_not_extracted():
    out = score_records({}, {"A": gold(event_type="Hail")})
    assert out["not_extracted"] == ["A"] and out["scored"] == 0


def test_mismatches_are_listed_for_review():
    out = score_records({"A": rec("A", deaths=2)}, {"A": gold(deaths=1)})
    assert {"id": "A", "field": "deaths", "got": 2, "want": 1} in out["mismatches"]


def test_gold_file_is_well_formed():
    golds = json.loads(GOLD_FILE.read_text(encoding="utf-8"))["records"]
    reports = load_reports()
    assert len(golds) >= 20
    for rid, g in golds.items():
        assert rid in reports, rid
        for f in SCALAR_FIELDS:
            assert f in g, (rid, f)
        assert g["event_type"] is None or g["event_type"] in EVENT_TYPES, rid
        assert set(g["damaged"]) <= set(DAMAGE_CATEGORIES), rid


def test_question_file_plans_are_valid():
    qs = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    states = {r["state"] for r in load_reports().values()}
    assert len(qs) >= 10
    for q in qs:
        p = clean_plan(q["expect_plan"], states)
        assert p.intent in ("search", "aggregate", "unsupported"), q["question"]


RECS = {"1": rec("1", event_type="Hail", hail_size_in=1.75), "2": rec("2", event_type="Tornado")}
REPS = {k: {"id": k, "state": "Texas", "county": "X", "date": "2025-05-01", "lat": None, "lon": None,
            "text": "Hail fell." if k == "1" else "A tornado touched down."} for k in RECS}


def test_eval_questions_compares_answers_from_both_plans():
    qs = [{"question": "how many hail", "expect_plan": {"intent": "aggregate", "operation": "count", "event_types": ["Hail"]}},
          {"question": "biggest hail", "expect_plan": {"intent": "aggregate", "operation": "max", "field": "hail_size_in"}}]
    plans = {"how many hail": QueryPlan(intent="aggregate", operation="count", event_types=["Hail"]),
             "biggest hail": QueryPlan(intent="aggregate", operation="count", event_types=["Tornado"])}
    out = eval_questions(qs, RECS, REPS, interpret=lambda q: plans[q])
    assert [r["passed"] for r in out] == [True, False]
    assert out[1]["want_answer"] != out[1]["got_answer"]


def test_eval_questions_records_service_errors_as_failures():
    def boom(q):
        from storm.llm import LLMError
        raise LLMError("429")
    out = eval_questions([{"question": "q", "expect_plan": {"intent": "unsupported"}}], RECS, REPS, interpret=boom)
    assert out[0]["passed"] is False and "429" in out[0]["got_answer"]


def test_unsupported_passes_on_intent_whatever_the_reason():
    qs = [{"question": "claims", "expect_plan": {"intent": "unsupported", "reason": "no insurance data"}}]
    out = eval_questions(qs, RECS, REPS, interpret=lambda q: QueryPlan(intent="unsupported", reason="insurers not covered"))
    assert out[0]["passed"] is True


def test_search_passes_on_same_reports_even_with_other_wording():
    qs = [{"question": "tornado reports", "expect_plan": {"intent": "search", "search_terms": ["tornado"]}}]
    out = eval_questions(qs, RECS, REPS, interpret=lambda q: QueryPlan(intent="search", search_terms=["Tornados"]))
    assert out[0]["passed"] is True
    out = eval_questions(qs, RECS, REPS, interpret=lambda q: QueryPlan(intent="search", search_terms=["hail"]))
    assert out[0]["passed"] is False
