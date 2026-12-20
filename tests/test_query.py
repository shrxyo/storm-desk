from storm.query import QueryPlan, clean_plan

STATES = {"Texas", "Arizona", "New Mexico"}


def test_valid_sum_plan_passes():
    p = clean_plan({"intent": "aggregate", "operation": "sum", "field": "property_damage_usd",
                    "event_types": ["Tornado"]}, STATES)
    assert isinstance(p, QueryPlan)
    assert (p.intent, p.operation, p.field, p.event_types) == ("aggregate", "sum", "property_damage_usd", ["Tornado"])


def test_unknown_values_dropped_and_canonicalized():
    p = clean_plan({"intent": "search", "event_types": ["tornado", "Windstorm"], "states": ["texas", "Atlantis"],
                    "damaged": ["Schools", "spaceships"]}, STATES)
    assert p.event_types == ["Tornado"] and p.damaged == ["schools"]
    assert p.states == ["Texas", "Atlantis"]  # unknown states kept so the answer can say "no reports match"


def test_bad_field_or_operation_is_unsupported():
    assert clean_plan({"intent": "aggregate", "operation": "sum", "field": "claims_paid"}, STATES).intent == "unsupported"
    assert clean_plan({"intent": "aggregate", "operation": "median", "field": "wind_speed_mph"}, STATES).intent == "unsupported"
    assert clean_plan({"intent": "aggregate", "operation": "sum", "field": None}, STATES).intent == "unsupported"


def test_count_needs_no_field():
    p = clean_plan({"intent": "aggregate", "operation": "count", "field": "anything"}, STATES)
    assert p.intent == "aggregate" and p.field is None


def test_garbage_intent_is_unsupported():
    p = clean_plan({"intent": "dance"}, STATES)
    assert p.intent == "unsupported" and p.reason


def test_has_filter_kept_for_numeric_fields_only():
    p = clean_plan({"intent": "search", "has": ["deaths", "colour"]}, STATES)
    assert p.has == ["deaths"]


def test_interpret_uses_query_model_and_caches_repeat_questions(monkeypatch, tmp_path):
    import json as _json
    from storm import llm, query
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "extract-model")
    monkeypatch.delenv("GROQ_QUERY_MODEL", raising=False)
    monkeypatch.delenv("QUERY_PROVIDER", raising=False)  # .env may point questions elsewhere
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)
    used = []

    class Resp:
        status_code = 200
        text = ""
        def json(self):
            return {"choices": [{"message": {"content": _json.dumps(
                {"intent": "aggregate", "operation": "count", "event_types": ["Hail"]})}}]}

    def post(url, headers, json, timeout):
        used.append(json["model"]); return Resp()
    monkeypatch.setattr(llm.httpx, "post", post)
    a = query.interpret("How many hail reports?", set())
    b = query.interpret("  how many HAIL   reports? ", set())
    assert used == ["openai/gpt-oss-20b"]  # one request, on the query model
    assert a == b and a.operation == "count"


def test_partial_and_odd_dates_are_expanded_or_dropped():
    def dates(**raw):
        p = clean_plan({"intent": "aggregate", "operation": "count", **raw}, STATES)
        return p.date_from, p.date_to
    assert dates(date_from="2025-03", date_to="2025-03") == ("2025-03-01", "2025-03-31")
    assert dates(date_from="2025-02", date_to="2025-02") == ("2025-02-01", "2025-02-28")
    assert dates(date_from="2025", date_to="2025") == ("2025-01-01", "2025-12-31")
    assert dates(date_from="2025-03-05", date_to="2025-03-20") == ("2025-03-05", "2025-03-20")
    assert dates(date_from=2025, date_to="next week") == ("2025-01-01", None)
    assert dates(date_from="2025-13", date_to="2025-02-30") == (None, None)
