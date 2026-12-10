"""TPVA-79: end-to-end API flow with Google Sign-In and the LLM faked at their edges.

- Google: `verify_oauth2_token` is replaced, so the real Bearer header,
  `get_current_user` / `get_optional_user` and the audience setting are used.
- LLM: `itinerary_generator.request_text` (the FreeModel call) is replaced, so
  parsing, schema, grounding, M4 evaluation and ranking are the real code.

Flow: sign in -> draft trip A -> generate (stream) -> rank -> save A -> Start New
Trip -> draft/generate/save B -> reopen A. Plus: not signed in, two accounts,
LLM failure after the first plan, and Back on a draft.
"""
import json
from types import SimpleNamespace
from compact_test_helpers import to_compact
from app.services.ai import compact_plan
from copy import deepcopy
from itertools import count

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app
from app.schemas.candidate_plan import CandidatePlan
from app.services import planning_service as planning
from app.services.ai import itinerary_generator as generator
from app.services.ai.freemodel_client import AIError
from app.services.input_service import validate_travel_request

ACCOUNTS = {"token-a": "google-sub-a", "token-b": "google-sub-b"}
VERIFIED = {"evidenceStatus": "VERIFIED", "currency": "VND", "scope": "group",
            "source": "test fare sheet"}


def headers(token):
    return {"Authorization": f"Bearer {token}"}


SLOTS = (("08:00", "08:45"), ("09:00", "09:45"), ("10:00", "10:45"), ("11:00", "11:45"))


def place_ids(index):
    """Plan `index` visits its own four attractions, then its own restaurant."""
    return [f"s{index}-{n}" for n in range(1, 5)] + [f"r{index}", f"r{index}-2"]


def plan_for(index):
    """A grounded one-day plan (the generator needs 4 sightseeing places a day)."""
    ids = place_ids(index)
    activities = [
        {"activityId": f"a{n}", "placeId": ids[n - 1], "type": "sightseeing",
         "startTime": start, "endTime": end, "estimatedCostVnd": 100,
         "costStatus": "KNOWN", "reason": "Visit"}
        for n, (start, end) in enumerate(SLOTS, 1)
    ]
    activities.append({"activityId": "a5", "placeId": ids[4], "type": "dining",
                       "startTime": "12:00", "endTime": "13:00", "estimatedCostVnd": 50,
                       "costStatus": "KNOWN", "reason": "Lunch"})
    activities.append({
        "activityId": "a6",
        "placeId": ids[5],
        "type": "dining",
        "startTime": "18:00",
        "endTime": "19:00",
        "estimatedCostVnd": 50,
        "costStatus": "KNOWN",
        "reason": "Dinner",
    })
    legs = [{"fromPlaceId": a, "toPlaceId": b, "durationMin": 10, "distanceKm": 2}
            for a, b in zip(ids, ids[1:])]
    return {
        "planId": f"plan-{index}", "title": f"Hue option {index}", "destinationId": "HUE",
        "theme": f"Discovery theme {index}",
        "differenceSummary": f"Explore the distinct attractions of option {index}.",
        "missingData": [], "assumptions": [],
        "days": [{"dayNumber": 1, "date": "2026-12-12", "travelLegs": legs, "activities": activities}],
    }


def travel_request(trip_id, name):
    return {
        "travelPeriod": {"startDate": "2026-12-12"}, "durationDays": 1,
        "departureLocation": "Hue", "travelers": {"count": 2},
        "budget": {"amount": 2000, "currency": "VND", "scope": "group"},
        "preferences": {"destination": "HUE"},
        "tripId": trip_id, "tripName": name,
    }


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Isolated trips database, fake Google, synthetic dataset and fake LLM."""
    monkeypatch.setenv("TRIPS_DATABASE_PATH", str(tmp_path / "trips.sqlite3"))
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client.apps.googleusercontent.com")

    def verify(token, request, audience):
        assert audience == "test-client.apps.googleusercontent.com"
        if token not in ACCOUNTS:
            raise ValueError("bad token")
        return {"sub": ACCOUNTS[token], "iss": "https://accounts.google.com",
                "email": f"{ACCOUNTS[token]}@example.test"}

    monkeypatch.setattr(auth.id_token, "verify_oauth2_token", verify)

    dataset = {"destinations": [{"id": "HUE"}], "attractions": [], "dining": [], "travel_matrix": []}
    for i in range(1, 9):
        ids = place_ids(i)
        dataset["attractions"] += [{"id": pid, "destinationId": "HUE", "priceVnd": 100,
                                    "priceScope": "perPerson", "opening_hours": "7:00 - 17:30"}
                                   for pid in ids[:4]]
        dataset["dining"].append({"id": ids[4], "destinationId": "HUE", "avgPricePerPersonVnd": 50,
                                  "openingHours": "08:00 - 22:00"})
        dataset["dining"].append({
            "id": ids[5],
            "destinationId": "HUE",
            "avgPricePerPersonVnd": 50,
            "openingHours": "08:00 - 22:00",
        })
        dataset["travel_matrix"] += [{"from": a, "to": b, "durationMin": 10, "distanceKm": 2}
                                     for a, b in zip(ids, ids[1:])]
    monkeypatch.setattr(planning, "load_dataset", lambda **kwargs: dataset)
    monkeypatch.setattr(generator, "load_dataset", lambda **kwargs: dataset)

    original_hydrate = compact_plan.hydrate_plan

    def hydrate(raw, context, start_date):
        result = original_hydrate(raw, context, start_date)
        index = int(raw["title"].split()[-1])
        result["planId"] = f"plan-{index}"
        return result

    monkeypatch.setattr(generator, "hydrate_plan", hydrate)

    llm = {"calls": count(1), "fail_from": None, "error": None}

    def fake_llm(*args, **kwargs):
        index = next(llm["calls"])
        if llm["fail_from"] is not None and index >= llm["fail_from"]:
            raise llm["error"]
        candidate = plan_for(index)
        if args[1].get("title") == "CompactPlan":
            return json.dumps(to_compact(candidate))
        return json.dumps(candidate)

    monkeypatch.setattr(generator, "request_text", fake_llm)

    def fail_llm_from(call_number, error):
        llm.update(fail_from=call_number, error=error)

    with TestClient(app) as client:
        yield client, dataset, fail_llm_from


def stream(client, request, count_=2, token=None):
    response = client.post("/itineraries/pipeline-stream", json={"request": request, "count": count_},
                           headers=headers(token) if token else {})
    if response.headers.get("content-type", "").startswith("application/json"):
        return response, None
    return response, [json.loads(line) for line in response.text.splitlines()]


def quote_first_plan(dataset, request):
    """Trusted transport/lodging quote for plan-1, so one plan can be FEASIBLE."""
    dataset["supplementalCostQuotes"] = [{
        "request": validate_travel_request(request).model_dump(mode="json", by_alias=True),
        "plan": generator.hydrate_plan(
            to_compact(plan_for(1)),
            generator.prepare_generation_context(request, dataset),
            request["travelPeriod"]["startDate"],
        ),
        "costs": {"transport": {**VERIFIED, "amount": 100}, "accommodation": {**VERIFIED, "amount": 0}},
    }]


def choose(candidate, request):
    """The itinerary the Results page saves when the user picks a plan."""
    return {**candidate["plan"], "id": candidate["planId"], "status": candidate["status"],
            "evaluation": candidate["evaluation"], "request": request, "destination": "Huế"}


def test_full_flow_two_trips_and_reopen(world):
    client, dataset, _ = world
    token = "token-a"
    request_a = travel_request("trip-aaaa0001", "Huế · 12/2026")
    quote_first_plan(dataset, request_a)

    # Plan 2 intentionally lacks verified dining cost.
    for place in dataset["dining"]:
        if place["id"] == "r2":
            place["unverifiedFields"] = ["avgPricePerPersonVnd"]


    # 1. Signed in, the form is saved as a draft under the form's tripId.
    draft = client.put("/api/trips/trip-aaaa0001/draft", headers=headers(token),
                       json={"form": {"destination": "Huế", "startDate": "2026-12-12"}, "step": 4})
    assert draft.status_code == 201

    # 2. Generate: plans stream in one by one and are stored under the trip.
    response, events = stream(client, request_a, 2, token)
    assert response.status_code == 200
    assert [e["type"] for e in events].count("candidate") == 2
    complete = events[-1]
    assert complete["type"] == "complete"
    result = complete["result"]
    assert result["savedTripId"] == "trip-aaaa0001"
    statuses = {c["planId"]: c["status"] for c in result["candidates"]}
    assert statuses == {"plan-1": "FEASIBLE", "plan-2": "UNVERIFIED"}

    # 3. Compare/rank: /rank recomputes the same verdicts from the plans alone.
    plans = [c["plan"] for c in result["candidates"]]
    ranking = client.post("/itineraries/rank", json={"request": request_a, "plans": plans}).json()
    assert [item["planId"] for item in ranking["ranked"]] == ["plan-1"]
    assert {item["planId"]: item["status"] for item in ranking["excluded"]} == {"plan-2": "UNVERIFIED"}
    assert result["ranking"]["ranked"][0]["planId"] == "plan-1"

    # 4. Save A: the chosen plan completes trip A (no duplicate trip).
    chosen = next(c for c in result["candidates"] if c["planId"] == "plan-1")
    saved_a = client.post("/api/trips", headers=headers(token), json={"itinerary": choose(chosen, request_a)})
    assert saved_a.status_code == 201
    assert saved_a.json()["trip"]["id"] == "trip-aaaa0001"
    assert saved_a.json()["trip"]["status"] == "selected"

    # 5. Start New Trip: a new tripId, its own draft, plans and selection.
    request_b = travel_request("trip-bbbb0002", "Second Huế trip")
    client.put("/api/trips/trip-bbbb0002/draft", headers=headers(token),
               json={"form": {"destination": "Huế", "tripName": "Second Huế trip"}, "step": 4})
    _, events_b = stream(client, request_b, 1, token)
    result_b = events_b[-1]["result"]
    assert result_b["savedTripId"] == "trip-bbbb0002"
    saved_b = client.post("/api/trips", headers=headers(token),
                          json={"itinerary": choose(result_b["candidates"][0], request_b)})
    assert saved_b.json()["trip"]["id"] == "trip-bbbb0002"

    # 6. My Trips lists both; reopening A shows A's itinerary, plans and draft.
    listed = client.get("/api/trips", headers=headers(token)).json()["trips"]
    assert {t["id"] for t in listed} == {"trip-aaaa0001", "trip-bbbb0002"}
    trip_a = client.get("/api/trips/trip-aaaa0001", headers=headers(token)).json()["trip"]
    assert trip_a["itinerary"]["planId"] == "plan-1"
    assert trip_a["name"] == "Huế · 12/2026"
    # Two plans are generated in parallel, so their order follows completion.
    assert sorted(c["planId"] for c in trip_a["plans"]["candidates"]) == ["plan-1", "plan-2"]
    assert trip_a["draft"]["step"] == 4
    trip_b = client.get("/api/trips/trip-bbbb0002", headers=headers(token)).json()["trip"]
    assert trip_b["name"] == "Second Huế trip"
    assert trip_b["itinerary"]["planId"] != "plan-1"


def test_not_signed_in_can_generate_but_not_save(world):
    client, _, _ = world
    request = travel_request("trip-anon0001", "Anonymous")
    response, events = stream(client, request, 1)
    assert response.status_code == 200
    assert events[-1]["type"] == "complete"
    assert "savedTripId" not in events[-1]["result"]
    assert client.get("/api/trips").status_code == 401
    assert client.put("/api/trips/trip-anon0001/draft", json={"form": {}, "step": 0}).status_code == 401
    assert client.post("/api/trips", json={"itinerary": {"title": "x"}}).status_code == 401


def test_invalid_token_is_a_clear_401(world):
    client, _, _ = world
    response = client.get("/api/trips", headers=headers("expired-token"))
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired authentication token"}
    # Generation with a bad token is refused too, rather than silently not saving.
    response, _ = stream(client, travel_request("trip-x0000001", "x"), 1, "expired-token")
    assert response.status_code == 401


def test_google_not_configured_is_503(world, monkeypatch):
    client, _, _ = world
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "")
    response = client.get("/api/trips", headers=headers("token-a"))
    assert response.status_code == 503
    assert response.json()["detail"] == "Google Sign-In is not configured"


def test_second_account_cannot_read_or_change_the_first(world):
    client, _, _ = world
    request_a = travel_request("trip-aaaa0001", "Private")
    client.put("/api/trips/trip-aaaa0001/draft", headers=headers("token-a"),
               json={"form": {"destination": "Huế"}, "step": 2})
    _, events = stream(client, request_a, 1, "token-a")
    chosen = events[-1]["result"]["candidates"][0]
    client.post("/api/trips", headers=headers("token-a"), json={"itinerary": choose(chosen, request_a)})
    before = client.get("/api/trips/trip-aaaa0001", headers=headers("token-a")).json()

    b = headers("token-b")
    assert client.get("/api/trips?status=all", headers=b).json() == {"trips": []}
    assert client.get("/api/trips/trip-aaaa0001", headers=b).status_code == 404
    assert client.put("/api/trips/trip-aaaa0001", headers=b, json={"itinerary": {"title": "x"}}).status_code == 404
    assert client.patch("/api/trips/trip-aaaa0001", headers=b, json={"name": "mine"}).status_code == 404
    assert client.put("/api/trips/trip-aaaa0001/draft", headers=b,
                      json={"form": {}, "step": 0}).status_code == 404
    assert client.delete("/api/trips/trip-aaaa0001", headers=b).status_code == 404
    response, _ = stream(client, request_a, 1, "token-b")
    assert response.status_code == 404 and response.json()["error"] == "TRIP_NOT_FOUND"

    after = client.get("/api/trips/trip-aaaa0001", headers=headers("token-a")).json()
    assert after == before


@pytest.mark.parametrize("error, code", [
    (AIError("TIMEOUT", "FreeModel timed out", 504), "TIMEOUT"),
    (AIError("API_ERROR", "FreeModel returned HTTP 503", 503), "API_ERROR"),
])
def test_llm_failure_after_first_plan_keeps_it(world, error, code):
    client, _, fail_llm_from = world
    fail_llm_from(2, error)
    request = travel_request("trip-fail0001", "Partial")
    response, events = stream(client, request, 3, "token-a")
    assert response.status_code == 200
    candidates = [e for e in events if e["type"] == "candidate"]
    assert len(candidates) == 1
    result = events[-1]["result"]
    assert events[-1]["type"] == "complete"
    assert result["pipelineStatus"] == "PARTIAL"
    assert {w["code"] for w in result["warnings"]} >= {code, "INSUFFICIENT_CANDIDATES"}
    assert result["status"] in {"FEASIBLE", "UNVERIFIED", "INFEASIBLE"}
    trip = client.get("/api/trips/trip-fail0001", headers=headers("token-a")).json()["trip"]
    assert [c["planId"] for c in trip["plans"]["candidates"]] == ["plan-1"]
    assert trip["plans"]["complete"] is True


def test_llm_failure_before_any_plan_is_a_clear_error(world):
    client, _, fail_llm_from = world
    fail_llm_from(1, AIError("TIMEOUT", "FreeModel timed out", 504))
    response, events = stream(client, travel_request("trip-fail0002", "None"), 2, "token-a")
    assert response.status_code == 200
    assert events[-1] == {"type": "error", "code": "TIMEOUT", "message": "FreeModel timed out",
                          "details": None}
    trip = client.get("/api/trips/trip-fail0002", headers=headers("token-a"))
    assert trip.status_code == 404, "no empty planned trip is created"


def test_non_stream_pipeline_partial_on_llm_timeout(world):
    client, _, fail_llm_from = world
    fail_llm_from(2, AIError("TIMEOUT", "FreeModel timed out", 504))
    response = client.post("/itineraries/pipeline", headers=headers("token-a"),
                           json={"request": travel_request("trip-pipe0001", "P"), "count": 2})
    assert response.status_code == 200
    body = response.json()
    assert body["pipelineStatus"] == "PARTIAL"
    assert len(body["candidates"]) == 1
    assert body["savedTripId"] == "trip-pipe0001"


def test_non_stream_pipeline_timeout_before_any_plan_is_504(world):
    client, _, fail_llm_from = world
    fail_llm_from(1, AIError("TIMEOUT", "FreeModel timed out", 504))
    response = client.post("/itineraries/pipeline", json={"request": travel_request("t1", "P"), "count": 1})
    assert response.status_code == 504
    assert response.json()["error"] == "TIMEOUT"


def test_back_from_results_and_reopen_draft(world):
    client, _, _ = world
    token = headers("token-a")
    form = {"destination": "Huế", "startDate": "2026-12-12", "budgetAmount": "500"}
    client.put("/api/trips/trip-back0001/draft", headers=token, json={"form": form, "step": 4})
    stream(client, travel_request("trip-back0001", "Back test"), 1, "token-a")

    # Back to the form, change the budget: the draft updates, plans stay.
    edited = {**form, "budgetAmount": "900"}
    client.put("/api/trips/trip-back0001/draft", headers=token, json={"form": edited, "step": 3})
    client.patch("/api/trips/trip-back0001", headers=token, json={"status": "draft"})

    listed = client.get("/api/trips?status=all", headers=token).json()["trips"]
    assert listed[0]["resume"] == {"view": "form", "step": 3}
    trip = client.get("/api/trips/trip-back0001", headers=token).json()["trip"]
    assert trip["draft"] == {"form": edited, "step": 3}
    assert trip["hasPlans"] and len(trip["plans"]["candidates"]) == 1


def test_selected_trip_keeps_history_for_the_next_generation(world):
    """Saved trips feed the AI trip history for the same account only."""
    client, _, _ = world
    request = travel_request("trip-hist0001", "History")
    _, events = stream(client, request, 1, "token-a")
    chosen = events[-1]["result"]["candidates"][0]
    client.post("/api/trips", headers=headers("token-a"), json={"itinerary": choose(chosen, request)})
    # A draft-only trip has no itinerary; it must not break the history lookup.
    client.put("/api/trips/trip-hist0002/draft", headers=headers("token-a"),
               json={"form": {"destination": "Huế"}, "step": 1})
    response, events = stream(client, travel_request("trip-hist0003", "Next"), 1, "token-a")
    assert response.status_code == 200 and events[-1]["type"] == "complete"
    response, events = stream(client, travel_request("trip-hist0004", "Other"), 1, "token-b")
    assert response.status_code == 200 and events[-1]["type"] == "complete"
