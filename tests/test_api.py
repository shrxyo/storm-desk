from fastapi.testclient import TestClient

from storm import api, llm
from storm.query import QueryPlan

client = TestClient(api.app)


def test_records_lists_every_report():
    r = client.get("/api/records").json()
    assert len(r) == 300
    assert {"id", "state", "lat", "event_type", "summary", "text"} <= set(r[0])


def test_ask_when_gemini_down_is_friendly(monkeypatch):
    def boom(q, states):
        raise llm.LLMError("no Gemini API key set")
    monkeypatch.setattr(api, "interpret", boom)
    r = client.post("/api/ask", json={"question": "total damage?"})
    assert r.status_code == 200
    body = r.json()
    assert body["intent"] == "error" and "isn't available" in body["answer"] and body["matches"] == []


def test_ask_runs_plan(monkeypatch):
    monkeypatch.setattr(api, "interpret", lambda q, s: QueryPlan(intent="aggregate", operation="count"))
    body = client.post("/api/ask", json={"question": "how many reports?"}).json()
    assert body["intent"] == "aggregate" and body["answer"]


def test_empty_question_rejected_politely():
    body = client.post("/api/ask", json={"question": "   "}).json()
    assert body["intent"] == "error" and "type a question" in body["answer"].lower()


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200 and "Storm Desk" in r.text


def test_page_has_no_string_style_props():
    # React rejects style="..." strings (minified error #62); styles must be objects or classes.
    import re
    html = client.get("/").text
    assert not re.search(r'\sstyle="', html)


def test_unexpected_error_in_ask_gives_a_json_error_not_a_crash(monkeypatch):
    def boom(q, states):
        raise TypeError("model returned something odd")
    monkeypatch.setattr(api, "interpret", boom)
    r = client.post("/api/ask", json={"question": "total damage?"})
    assert r.status_code == 200
    body = r.json()
    assert body["intent"] == "error" and body["matches"] == [] and "try" in body["answer"].lower()
