"""Fixed lists and field order from ASSIGNMENT.pdf."""

FIELD_ORDER = [
    "id", "event_type", "deaths", "injuries", "property_damage_usd",
    "hail_size_in", "wind_speed_mph", "tornado_rating", "damaged", "summary",
]
SCALAR_FIELDS = FIELD_ORDER[1:8]
NUMERIC_FIELDS = ["deaths", "injuries", "property_damage_usd", "hail_size_in", "wind_speed_mph"]

EVENT_TYPES = [
    "Avalanche", "Blizzard", "Coastal Flood", "Debris Flow", "Drought", "Dust Storm",
    "Excessive Heat", "Extreme Cold/Wind Chill", "Flash Flood", "Flood", "Hail", "Heat",
    "Heavy Rain", "Heavy Snow", "High Wind", "Ice Storm", "Lightning", "Rip Current",
    "Strong Wind", "Thunderstorm Wind", "Tornado", "Wildfire", "Winter Storm",
]

DAMAGE_CATEGORIES = [
    "homes", "mobile homes", "businesses", "schools", "churches", "farm buildings",
    "vehicles", "trees", "power lines", "roads", "bridges", "crops", "boats", "other",
]

# Assignment values: quarter 1.00, golf ball 1.75, baseball 2.75. Others: NWS hail size chart.
HAIL_SIZES = {
    "pea": 0.25, "penny": 0.75, "nickel": 0.88, "quarter": 1.00, "half dollar": 1.25,
    "ping pong": 1.50, "golf ball": 1.75, "egg": 2.00, "tennis ball": 2.50,
    "baseball": 2.75, "softball": 4.00, "grapefruit": 4.00, "dvd": 4.75,
}


def damaged_items(v) -> list[dict]:
    """`damaged` is a list of {value, quote}, or {"value": null, "quote": null} when nothing was damaged."""
    return v if isinstance(v, list) else []
