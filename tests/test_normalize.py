from storm.normalize import parse_usd, parse_wind_mph, parse_hail_in, parse_ef, parse_count, negates
from storm import schema


def test_schema_lists():
    assert len(schema.EVENT_TYPES) == 23 and "Extreme Cold/Wind Chill" in schema.EVENT_TYPES
    assert len(schema.DAMAGE_CATEGORIES) == 14 and "farm buildings" in schema.DAMAGE_CATEGORIES
    assert schema.FIELD_ORDER[0] == "id" and schema.FIELD_ORDER[-1] == "summary"


def test_usd():
    assert parse_usd("an estimated $300,000 worth of damage") == 300000
    assert parse_usd("$29,813.00") == 29813
    assert parse_usd("$2.65 million") == 2650000
    assert parse_usd("$500 thousand in damage") == 500000
    assert parse_usd("$1 million plus in road damage") == 1000000
    assert parse_usd("$25M") == 25000000
    assert parse_usd("no damage") is None


def test_wind():
    assert parse_wind_mph("Wind gusts were estimated upwards of 70 mph.") == 70
    assert parse_wind_mph("gusts of 55-60 mph") == 60
    assert parse_wind_mph("up to 39 to 48 knots") == 55
    assert parse_wind_mph("65 MPH gust") == 65
    assert parse_wind_mph("95 miles per hour") == 95
    assert parse_wind_mph("a maximum wind of greater than 210 mph (EF-5)") == 210
    assert parse_wind_mph("a gust of 52 kt") == 60
    assert parse_wind_mph("a length of 6.7 miles") is None


def test_hail():
    assert parse_hail_in("golf ball size hail") == 1.75
    assert parse_hail_in("half dollar size to golfball size") == 1.75
    assert parse_hail_in("quarter-sized") == 1.00
    assert parse_hail_in("from quarters to golf ball size") == 1.75
    assert parse_hail_in("up to the size of ping pongs") == 1.50
    assert parse_hail_in("measured was 5.20 inches in diameter") == 5.20
    assert parse_hail_in("from two inches in diameter") == 2.0
    assert parse_hail_in("1.5 inch hail") == 1.5
    assert parse_hail_in("giant size hail") is None


def test_ef():
    assert parse_ef("An EF-2 tornado") == "EF2"
    assert parse_ef("(EF-4)") == "EF4"
    assert parse_ef("This EF2 tornado") == "EF2"
    assert parse_ef("a tornado") is None


def test_count():
    assert parse_count("Three fatalities were noted") == 3
    assert parse_count("at least 10 injuries") == 10
    assert parse_count("One injury") == 1
    assert parse_count("seven people sustained non-life-threatening injuries") == 7
    assert parse_count("leading to one fatality") == 1
    assert parse_count("injuries occurred") is None


def test_negation():
    assert negates("No injuries reported.", "injuries")
    assert not negates("No injuries reported.", "deaths")
    assert negates("No reports of injuries, damages, or fatalities", "deaths")
    assert negates("No reports of injuries, damages, or fatalities", "injuries")
    assert negates("There were no fatalities", "deaths")
    assert negates("All occupants escaped with no injuries.", "injuries")
    assert negates("and 0 fatalities", "deaths")
    assert not negates("the number of injuries was unknown", "injuries")


def test_negation_stops_at_but():
    q = "There were no fatalities, but seven people sustained injuries"
    assert negates(q, "deaths") and not negates(q, "injuries")


def test_usd_without_dollar_sign_needs_a_magnitude_word_and_damage_context():
    assert parse_usd("Damage estimates may have exceeded 5 million") == 5000000
    assert parse_usd("losses of 2.5 billion") == 2500000000
    assert parse_usd("5 million people live in the county") is None   # not about money
    assert parse_usd("damage to 5 homes") is None                      # no magnitude word
    assert parse_usd("$300,000 worth of damage") == 300000             # the $ form is unchanged


def test_counts_ignore_ages_times_and_dates():
    assert parse_count("A 62-year-old man drowned") == 1
    assert parse_count("A 45 year old man was found dead") == 1
    assert parse_count("At 3:45 pm two people died") == 2
    assert parse_count("On May 16, 2025, three people died") == 3
    assert parse_count("a 10-year-old boy and two adults were injured") == 2
    assert parse_count("7 people were killed") == 7
