from copy import deepcopy
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.ai import gemini_client, itinerary_generator as generator
from app.services.ai.openai_client import request_text, _parse
from app.services.ai.gemini_client import GeminiError

SECRET = "test-openai-credential"


def completed(plan):
    return {"status": "completed", "output": [{"type": "message", "content": [
        {"type": "output_text", "text": json.dumps(plan)}]}]}


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "openai")
    for key in ("OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_TIMEOUT_MS"):
        monkeypatch.delenv(key, raising=False)


def test_responses_protocol_schema_auth_and_overrides():
    before = deepcopy(generator.CANDIDATE_PLAN_SCHEMA)
    def handler(r):
        assert str(r.url) == "https://api.openai.com/v1/responses"
        assert r.headers["authorization"] == "Bearer " + SECRET
        assert r.extensions["timeout"]["read"] == 7
        payload = json.loads(r.content)
        assert payload["model"] == "custom-model"
        assert payload["store"] is False
        assert "temperature" not in payload
        assert SECRET not in r.content.decode()
        fmt = payload["text"]["format"]
        assert fmt["strict"] is True and fmt["type"] == "json_schema"
        expected = {k: v for k, v in before.items() if k not in {"$schema", "title", "description"}}
        assert fmt["schema"] == expected
        return httpx.Response(200, json=completed({"planId": "p"}))
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert json.loads(gemini_client.request_text("prompt", before, api_key=SECRET,
                                                   model="custom-model", timeout_s=7, client=client)) == {"planId": "p"}
    assert before == generator.CANDIDATE_PLAN_SCHEMA


def test_default_model_is_the_requested_luna(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    def handler(r):
        payload = json.loads(r.content)
        assert payload["model"] == "gpt-6-luna"
        assert payload["reasoning"]["effort"] == "low"
        return httpx.Response(200, json=completed({"planId": "p"}))
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        request_text("prompt", generator.CANDIDATE_PLAN_SCHEMA, client=client)


@pytest.mark.parametrize("status,reason", [(401, "invalid_api_key"), (429, "insufficient_quota"), (404, "model_not_found"), (500, None)])
def test_upstream_errors_are_safe_and_not_retried(status, reason):
    calls = []
    def handler(r):
        calls.append(r)
        return httpx.Response(status, json={"error": {"code": reason, "message": SECRET}})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(GeminiError) as caught:
            request_text("prompt", {}, api_key=SECRET, max_retries=9, client=client)
    assert len(calls) == 1
    assert caught.value.status == status
    assert SECRET not in str(caught.value.details) + caught.value.message


@pytest.mark.parametrize("body", [None, {}, {"status": "incomplete"}, {"status": "completed", "output": None},
    {"status": "completed", "output": [{"type": "message", "content": [None]}]},
    {"status": "completed", "output": [{"type": "message", "content": [{"type": "refusal"}]}]},
    {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": "NaN"}]}]},
])
def test_invalid_and_incomplete_outputs_are_rejected(body):
    with pytest.raises(GeminiError):
        _parse(body)


def test_provider_reaches_generation_api_and_keeps_grounding(monkeypatch):
    fixtures = Path(__file__).parent / "fixtures"
    dataset = json.loads((fixtures / "sample_dataset.json").read_text())
    plan = json.loads((fixtures / "sample_response.json").read_text())["plan"]
    for place in dataset["attractions"] + dataset["dining"]:
        place["destinationId"] = "DN"
    for day in plan["days"]:
        sightseeing_count = sum(activity["type"] == "sightseeing" for activity in day["activities"])
        for offset in range(4 - sightseeing_count):
            place_id = f"DN-ATT-EXTRA-{day['dayNumber']}-{offset}"
            dataset["attractions"].append({"id": place_id, "name": "Test attraction", "destinationId": "DN"})
            day["activities"].append({
                "activityId": place_id, "placeId": place_id, "type": "sightseeing",
                "startTime": f"{19 + offset}:00", "endTime": f"{19 + offset}:30",
                "estimatedCostVnd": None, "costStatus": "NO_DATA", "reason": "Fixture stop",
            })
    req = {"travelPeriod": {"startDate": plan["days"][0]["date"]}, "durationDays": len(plan["days"]),
           "departureLocation": "Hue", "travelers": {"count": 2},
           "budget": {"amount": 8000000, "currency": "VND", "scope": "group"},
           "preferences": {"destination": "DN"}}
    monkeypatch.setattr(generator, "load_dataset", lambda **kwargs: dataset)
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=completed(plan)))) as client:
        assert generator.generate_candidate(req, api_key=SECRET, client=client) == plan
        bad = deepcopy(plan)
        bad["days"][0]["activities"][0]["placeId"] = "invented"
        with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=completed(bad)))) as other:
            with pytest.raises(GeminiError) as caught:
                generator.generate_candidate(req, api_key=SECRET, client=other)
        assert caught.value.code == "INVALID_PLAN"
    # No key means a safe configuration error, not a fallback provider.
    response = TestClient(app).post("/itineraries/generate", json=req)
    assert response.status_code == 500 and response.json()["error"] == "CONFIG"
