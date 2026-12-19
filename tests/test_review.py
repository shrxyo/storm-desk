import copy
from storm.review import approve, build_review, flags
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


def test_build_review_includes_spot_checks_when_asked():
    recs = {f"R{i}": dict(copy.deepcopy(ZOO_RECORD), id=f"R{i}") for i in range(20)}
    reps = {k: {"text": ZOO_TEXT, "county": "Maricopa", "state": "Arizona"} for k in recs}
    md, n_flagged = build_review(recs, reps, {}, spot_checks=10)
    assert n_flagged == 0 and md.count("**Why:** spot check") == 10
    assert build_review(recs, reps, {})[0].count("**Why:**") == 0   # flagged records only by default


def test_approved_record_leaves_the_list_until_its_values_change():
    recs = {"R1": dict(copy.deepcopy(ZOO_RECORD), id="R1"), "R2": dict(copy.deepcopy(ZOO_RECORD), id="R2")}
    reps = {k: {"text": ZOO_TEXT, "county": "Maricopa", "state": "Arizona"} for k in recs}
    notes = {"R1": ["deaths: overrode 2->1"], "R2": ["deaths: overrode 2->1"]}
    approved = approve(["R1"], recs, {})
    md, n = build_review(recs, reps, notes, approved)
    assert n == 1 and "## R1 " not in md and "## R2 " in md
    recs["R1"]["summary"] = "Reworded."                       # summary wording alone does not reopen it
    assert build_review(recs, reps, notes, approved)[1] == 1
    recs["R1"]["deaths"] = {"value": 5, "quote": "five"}      # a changed value does
    md, n = build_review(recs, reps, notes, approved)
    assert n == 2 and "## R1 " in md


def test_approving_an_unknown_id_is_an_error():
    import pytest
    with pytest.raises(ValueError, match="R9"):
        approve(["R9"], {}, {})


def test_empty_event_type_is_flagged_unless_settled_by_an_override():
    rec = dict(copy.deepcopy(ZOO_RECORD), id="R1", event_type={"value": None, "quote": None})
    assert flags(rec, ZOO_TEXT, [], county="Maricopa") == ["event_type is empty"]
    assert flags(rec, ZOO_TEXT, [], county="Maricopa", settled={"event_type"}) == []
    reps = {"R1": {"text": ZOO_TEXT, "county": "Maricopa", "state": "Arizona"}}
    assert build_review({"R1": rec}, reps, {})[1] == 1
    assert build_review({"R1": rec}, reps, {}, settled={"R1": {"event_type"}})[1] == 0


def test_settled_field_is_not_reported_as_missed():
    rec = dict(copy.deepcopy(ZOO_RECORD), property_damage_usd={"value": None, "quote": None})
    assert flags(rec, ZOO_TEXT, [], county="Maricopa") != []
    assert flags(rec, ZOO_TEXT, [], county="Maricopa", settled={"property_damage_usd"}) == []
