from storm.answer import run_plan
from storm.query import QueryPlan


def _f(v=None, q=None):
    return {"value": v, "quote": q}


def rec(rid, event, usd=None, wind=None, deaths=None):
    return {"id": rid, "event_type": _f(event, event), "deaths": _f(deaths, f"{deaths} killed" if deaths is not None else None),
            "injuries": _f(), "property_damage_usd": _f(usd, f"${usd:,} in damage" if usd else None),
            "hail_size_in": _f(), "wind_speed_mph": _f(wind, f"{wind} mph" if wind else None),
            "tornado_rating": _f(), "damaged": _f(), "summary": f"{event} report {rid}."}


RECS = {"001": rec("001", "Tornado", usd=500000, wind=70), "002": rec("002", "Tornado", usd=200000, wind=70),
        "003": rec("003", "Tornado", deaths=2), "004": rec("004", "Hail", usd=50000, wind=40)}
REPS = {k: {"id": k, "state": "Texas", "county": "Lubbock", "date": "2025-05-0" + k[-1], "lat": None if k == "003" else 33.5,
            "lon": -101.8, "text": f"Report {k}. A tornado hit the zoo." if k == "001" else f"Report {k}. Storm damage in town."}
        for k in RECS}


def plan(**kw):
    return QueryPlan(**kw)


def test_sum_with_coverage():
    r = run_plan(plan(intent="aggregate", operation="sum", field="property_damage_usd", event_types=["Tornado"]), RECS, REPS)
    assert "$700,000" in r["answer"] and "2 of 3" in r["answer"]
    assert {s["id"] for s in r["sources"]} == {"001", "002"}
    assert {m["id"] for m in r["matches"]} == {"001", "002", "003"}
    assert all(s["quote"] for s in r["sources"])


def test_all_null_is_not_zero():
    r = run_plan(plan(intent="aggregate", operation="sum", field="hail_size_in", event_types=["Tornado"]), RECS, REPS)
    assert "None of the 3 matching reports" in r["answer"] and "$0" not in r["answer"] and " 0 " not in r["answer"]


def test_count():
    r = run_plan(plan(intent="aggregate", operation="count", event_types=["Tornado"]), RECS, REPS)
    assert r["answer"].startswith("3 ") and len(r["matches"]) == 3


def test_max_ties_list_all():
    r = run_plan(plan(intent="aggregate", operation="max", field="wind_speed_mph"), RECS, REPS)
    assert "70 mph" in r["answer"] and {s["id"] for s in r["sources"]} == {"001", "002"}


def test_avg():
    r = run_plan(plan(intent="aggregate", operation="avg", field="wind_speed_mph"), RECS, REPS)
    assert "60 mph" in r["answer"] and "3 of 4" in r["answer"]


def test_no_matches():
    r = run_plan(plan(intent="search", states=["Atlantis"]), RECS, REPS)
    assert r["answer"].startswith("No reports match") and r["matches"] == []


def test_search_returns_excerpt():
    r = run_plan(plan(intent="search", search_terms=["zoo"]), RECS, REPS)
    assert r["matches"][0]["id"] == "001"
    assert r["sources"][0]["quote"] in REPS["001"]["text"] and "zoo" in r["sources"][0]["quote"]


def test_search_with_zero_hits():
    r = run_plan(plan(intent="search", search_terms=["volcano"]), RECS, REPS)
    assert r["answer"].startswith("No reports match") and r["matches"] == []


def test_has_filter():
    r = run_plan(plan(intent="search", has=["deaths"]), RECS, REPS)
    assert [m["id"] for m in r["matches"]] == ["003"] and r["sources"][0]["quote"] == "2 killed"


def test_unsupported():
    r = run_plan(plan(intent="unsupported", reason="the reports don't cover insurance claims"), RECS, REPS)
    assert "don't contain" in r["answer"] and r["sources"] == [] and r["matches"] == []


def test_match_rows_flatten_values():
    r = run_plan(plan(intent="aggregate", operation="count"), RECS, REPS)
    m = {x["id"]: x for x in r["matches"]}["001"]
    assert m["property_damage_usd"] == 500000 and m["event_type"] == "Tornado" and m["lat"] == 33.5


def test_no_empty_parentheses_without_filters():
    for op in ("sum", "avg", "max", "count"):
        r = run_plan(plan(intent="aggregate", operation=op, field=None if op == "count" else "wind_speed_mph"), RECS, REPS)
        assert "()" not in r["answer"], r["answer"]


def test_search_by_damage_category_skips_null_damaged():
    recs = dict(RECS)
    recs["004"] = {**RECS["004"], "damaged": [{"value": "trees", "quote": "Storm damage in town."}]}
    r = run_plan(plan(intent="search", damaged=["trees"]), recs, REPS)
    assert [m["id"] for m in r["matches"]] == ["004"]
    assert r["matches"][0]["damaged"] == ["trees"]


def _rich(rid, event="Tornado", injuries=None, rating=None, damaged=()):
    r = rec(rid, event)
    r["injuries"] = _f(injuries, f"{injuries} hurt" if injuries else None)
    r["tornado_rating"] = _f(rating, f"rated {rating}" if rating else None)
    r["damaged"] = [{"value": v, "quote": f"{v} were damaged"} for v in damaged] or _f()
    return r


def test_count_quotes_show_the_words_behind_each_filter():
    recs = {"001": _rich("001", damaged=["homes", "trees"], injuries=3, rating="EF3"),
            "002": _rich("002", event="Hail", damaged=["homes"]), "003": _rich("003")}
    reps = {k: {"id": k, "state": "Texas", "county": "Lubbock", "date": "2025-05-01", "lat": 1, "lon": 1,
                "text": f"Report {k}."} for k in recs}

    def quotes(**kw):
        r = run_plan(plan(intent="aggregate", operation="count", **kw), recs, reps)
        return {s["id"]: s["quote"] for s in r["sources"]}

    assert quotes(damaged=["homes"]) == {"001": "homes were damaged", "002": "homes were damaged"}
    assert quotes(has=["injuries"]) == {"001": "3 hurt"}
    assert quotes(tornado_ratings=["EF3"]) == {"001": "rated EF3"}
    assert quotes(event_types=["Hail"]) == {"002": "Hail"}
    assert quotes(states=["Texas"]) == {"001": "Tornado", "002": "Hail", "003": "Tornado"}  # nothing narrower to quote


def test_search_matches_plural_forms_with_es_and_ies():
    from storm.answer import _tokens
    for plural, singular in [("tornadoes", "tornado"), ("injuries", "injury"), ("churches", "church"),
                             ("boxes", "box"), ("classes", "class"), ("storms", "storm"), ("trees", "tree"),
                             ("damages", "damage"), ("bridges", "bridge")]:
        assert _tokens(plural) == _tokens(singular), (plural, singular)
    assert _tokens("glass") == ["glass"] and _tokens("gas") == ["gas"] and _tokens("was") == ["was"]


def test_search_for_tornadoes_finds_report_saying_tornado():
    reps = {k: {**v, "text": "A tornado hit the zoo." if k == "001" else v["text"]} for k, v in REPS.items()}
    r = run_plan(plan(intent="search", search_terms=["tornadoes"]), RECS, reps)
    assert [s["id"] for s in r["sources"]] == ["001"]


def test_calculation_with_topic_words_only_uses_reports_that_mention_them():
    reps = {k: {**v, "text": "A tornado hit the zoo." if k == "001" else "Storm damage in town."} for k, v in REPS.items()}
    r = run_plan(plan(intent="aggregate", operation="sum", field="property_damage_usd", search_terms=["zoo"]), RECS, reps)
    assert "$500,000" in r["answer"] and "1 of 1 matching report" in r["answer"] and "mentioning" in r["answer"]
    assert [s["id"] for s in r["sources"]] == ["001"]
    r = run_plan(plan(intent="aggregate", operation="count", search_terms=["zoo"]), RECS, reps)
    assert r["answer"].startswith("1 report matches")
