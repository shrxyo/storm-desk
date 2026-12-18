# Storm Desk evaluation

## Records vs hand-checked values (26 reports scored)

| Field | Correct | Wrong | Missed | Extra | Accuracy |
|---|---|---|---|---|---|
| event_type | 22 | 3 | 1 | 0 | 85% |
| deaths | 21 | 2 | 3 | 0 | 81% |
| injuries | 24 | 0 | 2 | 0 | 92% |
| property_damage_usd | 25 | 1 | 0 | 0 | 96% |
| hail_size_in | 25 | 0 | 1 | 0 | 96% |
| wind_speed_mph | 24 | 2 | 0 | 0 | 92% |
| tornado_rating | 26 | 0 | 0 | 0 | 100% |
| damaged (categories) | 22 | – | 2 | 5 | 85% of records exact |

Mismatches:

- SD-0014 deaths: got None, want 1
- SD-0026 hail_size_in: got None, want 5.2
- SD-0040 deaths: got 1, want 2
- SD-0056 property_damage_usd: got 13200000, want 15850000
- SD-0061 damaged: got ['homes', 'vehicles'], want ['homes', 'other', 'vehicles']
- SD-0066 injuries: got None, want 2
- SD-0072 event_type: got 'Heat', want 'Excessive Heat'
- SD-0072 deaths: got 1, want 2
- SD-0079 deaths: got None, want 1
- SD-0097 damaged: got ['other', 'trees', 'vehicles'], want []
- SD-0106 event_type: got 'Flash Flood', want 'Heavy Rain'
- SD-0119 wind_speed_mph: got 60, want 77.05
- SD-0119 damaged: got ['businesses', 'other', 'trees'], want ['businesses', 'trees']
- SD-0122 event_type: got None, want 'Heavy Rain'
- SD-0145 damaged: got ['other', 'power lines'], want ['power lines', 'trees']
- SD-0154 event_type: got 'Winter Storm', want 'Heavy Snow'
- SD-0158 wind_speed_mph: got 266, want 210
- SD-0165 deaths: got None, want 1
- SD-0165 injuries: got None, want 1

## Questions: 13 of 14 give the expected answer

- PASS: Show me storms that damaged schools
- PASS: What was the total property damage from tornadoes?
- PASS: Where was the biggest hail?
- PASS: How much did insurers pay out in claims?
- PASS: How many tornadoes were reported in Mississippi?
- PASS: Which storms killed people?
- PASS: What was the highest wind speed recorded in Texas?
- PASS: How many people were injured in total?
- PASS: Show me storms that damaged bridges
- PASS: How many EF3 or stronger tornadoes were there?
- FAIL: What was the average hail size in Texas?
  - expected: Average hail size: 2.71 inches, across 7 of 46 matching reports (in Texas). 39 reports don't state a hail size, so they aren't included.
  - got: Average hail size: 2.71 inches, across 7 of 9 matching reports (Hail; in Texas). 2 reports don't state a hail size, so they aren't included.
  - model plan: {"intent": "aggregate", "search_terms": [], "event_types": ["Hail"], "states": ["Texas"], "counties": [], "date_from": null, "date_to": null, "damaged": [], "tornado_ratings": [], "has": [], "operation": "avg", "field": "hail_size_in", "reason": null}
- PASS: Which single storm caused the most deaths?
- PASS: How many storm reports were there in March 2025?
- PASS: What will the weather be like next week?
