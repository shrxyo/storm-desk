# Storm Desk evaluation

## Records vs hand-checked values (26 reports scored)

| Field | Correct | Wrong | Missed | Extra | Accuracy |
|---|---|---|---|---|---|
| event_type | 26 | 0 | 0 | 0 | 100% |
| deaths | 26 | 0 | 0 | 0 | 100% |
| injuries | 26 | 0 | 0 | 0 | 100% |
| property_damage_usd | 26 | 0 | 0 | 0 | 100% |
| hail_size_in | 26 | 0 | 0 | 0 | 100% |
| wind_speed_mph | 26 | 0 | 0 | 0 | 100% |
| tornado_rating | 26 | 0 | 0 | 0 | 100% |
| damaged (categories) | 28 | – | 0 | 0 | 100% of records exact |

## Questions: 14 of 16 give the expected answer

- PASS: Show me storms that damaged schools
- PASS: What was the total property damage from tornadoes?
- FAIL: Where was the biggest hail?
  - expected: Highest hail size: 5.87 inches (SD-0177), out of 23 of 300 matching reports that state it. 277 reports don't state a hail size.
  - got: Highest hail size: 5.87 inches (SD-0177), out of 22 of 24 matching reports that state it (Hail). 2 reports don't state a hail size.
  - model plan: {"intent": "aggregate", "search_terms": [], "event_types": ["Hail"], "states": [], "counties": [], "date_from": null, "date_to": null, "damaged": [], "tornado_ratings": [], "has": [], "operation": "max", "field": "hail_size_in", "reason": null}
- PASS: How much did insurers pay out in claims?
- PASS: How many tornadoes were reported in Mississippi?
- PASS: Which storms killed people?
- PASS: What was the highest wind speed recorded in Texas?
- PASS: How many people were injured in total?
- PASS: Show me storms that damaged bridges
- PASS: How many EF3 or stronger tornadoes were there?
- FAIL: What was the average hail size in Texas?
  - expected: Average hail size: 2.96 inches, across 12 of 46 matching reports (in Texas). 34 reports don't state a hail size, so they aren't included.
  - got: Average hail size: 2.96 inches, across 12 of 14 matching reports (Hail; in Texas). 2 reports don't state a hail size, so they aren't included.
  - model plan: {"intent": "aggregate", "search_terms": [], "event_types": ["Hail"], "states": ["Texas"], "counties": [], "date_from": null, "date_to": null, "damaged": [], "tornado_ratings": [], "has": [], "operation": "avg", "field": "hail_size_in", "reason": null}
- PASS: Which single storm caused the most deaths?
- PASS: How many storm reports were there in March 2025?
- PASS: What will the weather be like next week?
- PASS: How many injuries happened due to tornadoes?
- PASS: How many people died in Texas?
