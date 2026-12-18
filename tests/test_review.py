import copy
from storm.review import flags, build_review
from tests.fixtures import ZOO_RECORD, ZOO_TEXT


def test_clean_record_has_no_flags():
    assert flags(copy.deepcopy(ZOO_RECORD), ZOO_TEXT, [], county="Maricopa") == []


def test_null_field_but_pattern_in_text():
    rec = copy.deepcopy(ZOO_RECORD)
    rec["property_damage_usd"] = {"value": None, "quote": None}
    f = flags(rec, ZOO_TEXT + " Roads cost $2.5 million.", [], county="Maricopa")
    assert any("property_damage_usd" in x for x in f)


def test_validator_notes_and_long_and_multicounty():
    text = "x " * 800 + "The tornado statistics for the Ransom County portion include EF-5."
    rec = copy.deepcopy(ZOO_RECORD)
    f = flags(rec, text, ["wind_speed_mph: overrode 75->70"], county="Cass")
    assert "validator: wind_speed_mph: overrode 75->70" in f
    assert "long report" in f and "multi-county" in f


def test_build_review_includes_spot_checks():
    recs = {f"R{i}": dict(copy.deepcopy(ZOO_RECORD), id=f"R{i}") for i in range(20)}
    reps = {k: {"text": ZOO_TEXT, "county": "Maricopa", "state": "Arizona"} for k in recs}
    md, n_flagged = build_review(recs, reps, {})
    assert n_flagged == 0 and md.count("**Why:** spot check") == 10
