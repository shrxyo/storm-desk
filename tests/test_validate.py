import copy
from storm.schema import FIELD_ORDER
from storm.validate import find_quote, validate_record
from tests.fixtures import ZOO_TEXT, ZOO_RECORD


def draft(**kw):
    d = copy.deepcopy(ZOO_RECORD)
    d.update(kw)
    return d


def test_worked_example_passes_unchanged():
    rec, notes = validate_record(copy.deepcopy(ZOO_RECORD), ZOO_TEXT, "EXAMPLE-1")
    assert rec == ZOO_RECORD and notes == []
    assert list(rec) == FIELD_ORDER


def test_find_quote_whitespace():
    text = "damage reports suggested.\n\nThe highest estimated wind"
    assert find_quote(text, "suggested. The highest") == "suggested.\n\nThe highest"
    assert find_quote(text, "SUGGESTED. the highest") == "suggested.\n\nThe highest"
    assert find_quote(text, "made up words") is None
    assert find_quote(text, None) is None


def test_unverifiable_quote_nulls_field():
    rec, notes = validate_record(draft(wind_speed_mph={"value": 70, "quote": "gusts near 70 mph"}), ZOO_TEXT, "X")
    assert rec["wind_speed_mph"] == {"value": None, "quote": None}
    assert any("wind_speed_mph" in n for n in notes)


def test_value_rederived_from_quote():
    d = draft(wind_speed_mph={"value": 75, "quote": "Wind gusts were estimated upwards of 70 mph."})
    rec, notes = validate_record(d, ZOO_TEXT, "X")
    assert rec["wind_speed_mph"]["value"] == 70
    assert any("overrode" in n for n in notes)


def test_number_not_in_quote_nulls():
    d = draft(property_damage_usd={"value": 300000, "quote": "Significant wind damage at the Phoenix Zoo"})
    assert validate_record(d, ZOO_TEXT, "X")[0]["property_damage_usd"] == {"value": None, "quote": None}


def test_zero_needs_negation():
    d = draft(deaths={"value": 0, "quote": "No injuries reported."})
    assert validate_record(d, ZOO_TEXT, "X")[0]["deaths"] == {"value": None, "quote": None}


def test_half_null_pair_becomes_null():
    d = draft(hail_size_in={"value": 1.75, "quote": None})
    assert validate_record(d, ZOO_TEXT, "X")[0]["hail_size_in"] == {"value": None, "quote": None}


def test_bad_categories_dropped():
    d = draft(event_type={"value": "Windstorm", "quote": "Significant wind damage at the Phoenix Zoo"},
              damaged=[{"value": "zoo", "quote": "a couple of large zoo light displays blown over"},
                       {"value": "trees", "quote": "approximately a dozen downed trees"},
                       {"value": "trees", "quote": "approximately a dozen downed trees"}])
    rec, _ = validate_record(d, ZOO_TEXT, "X")
    assert rec["event_type"] == {"value": None, "quote": None}
    assert rec["damaged"] == [{"value": "trees", "quote": "approximately a dozen downed trees"}]


def test_event_type_case_fixed():
    d = draft(event_type={"value": "thunderstorm wind", "quote": "Significant wind damage at the Phoenix Zoo"})
    assert validate_record(d, ZOO_TEXT, "X")[0]["event_type"]["value"] == "Thunderstorm Wind"


def test_summary_trimmed_to_30_words():
    rec, notes = validate_record(draft(summary=" ".join(["word"] * 40)), ZOO_TEXT, "X")
    assert len(rec["summary"].split()) <= 30


def test_missing_fields_filled_null():
    rec, _ = validate_record({"summary": "x"}, ZOO_TEXT, "X")
    assert list(rec) == FIELD_ORDER and rec["damaged"] == {"value": None, "quote": None} and rec["deaths"] == {"value": None, "quote": None}


CLOSURE_TEXT = ("High winds caused blowing snow and low visibility in the area resulting in the closure of I-25 "
                "from Raton Pass to Raton. Floodwaters washed out a section of Route 9.")


def test_closure_is_not_damage():
    d = {"damaged": [{"value": "roads", "quote": "resulting in the closure of I-25 from Raton Pass to Raton"},
                     {"value": "roads", "quote": "Floodwaters washed out a section of Route 9."}], "summary": "x"}
    rec, notes = validate_record(d, CLOSURE_TEXT, "X")
    assert rec["damaged"] == [{"value": "roads", "quote": "Floodwaters washed out a section of Route 9."}]
    assert any("closure" in n for n in notes)


def test_lanes_closed_due_to_high_water_is_not_damage():
    t = "Portions of lanes were closed on several highways due to high water."
    rec, _ = validate_record({"damaged": [{"value": "roads", "quote": t}], "summary": "x"}, t, "X")
    assert rec["damaged"] == {"value": None, "quote": None}


def test_possible_misses_flags_empty_fields_mentioned_in_text():
    from storm.validate import possible_misses
    rec, _ = validate_record({"summary": "x"}, ZOO_TEXT, "X")
    m = possible_misses(rec, ZOO_TEXT)
    assert "property_damage_usd" in m and "wind_speed_mph" in m and "injuries" in m
    assert "tornado_rating" not in m and "hail_size_in" not in m
    assert possible_misses(copy.deepcopy(ZOO_RECORD), ZOO_TEXT) == []


def test_snow_depth_is_not_hail():
    from storm.normalize import parse_hail_in
    assert parse_hail_in("between 8 and 10 inches of snow") is None
    assert parse_hail_in("9.1 inches of snow was observed") is None
    assert parse_hail_in("2.5 inches of rain fell") is None
    assert parse_hail_in("hail up to 2 inches in diameter") == 2.0


def test_damaged_items_reads_both_shapes():
    from storm.schema import damaged_items
    assert damaged_items({"value": None, "quote": None}) == []
    assert damaged_items([{"value": "trees", "quote": "q"}]) == [{"value": "trees", "quote": "q"}]
