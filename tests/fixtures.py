ZOO_TEXT = ("Significant wind damage at the Phoenix Zoo in Tempe in the form of approximately a dozen "
            "downed trees and a couple of large zoo light displays blown over. The damage caused the closure "
            "of the zoo for approximately four days with an estimated $300,000 worth of damage. Wind gusts "
            "were estimated upwards of 70 mph. Timing estimated from radar. No injuries reported.")

ZOO_RECORD = {
    "id": "EXAMPLE-1",
    "event_type": {"value": "Thunderstorm Wind", "quote": "Significant wind damage at the Phoenix Zoo"},
    "deaths": {"value": None, "quote": None},
    "injuries": {"value": 0, "quote": "No injuries reported."},
    "property_damage_usd": {"value": 300000, "quote": "an estimated $300,000 worth of damage"},
    "hail_size_in": {"value": None, "quote": None},
    "wind_speed_mph": {"value": 70, "quote": "Wind gusts were estimated upwards of 70 mph."},
    "tornado_rating": {"value": None, "quote": None},
    "damaged": [{"value": "trees", "quote": "approximately a dozen downed trees"},
                {"value": "other", "quote": "a couple of large zoo light displays blown over"}],
    "summary": ("Winds of 70 mph or more downed about a dozen trees and light displays at the Phoenix Zoo, "
                "closing it for about four days; damage estimated at $300,000."),
}
