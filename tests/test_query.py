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
