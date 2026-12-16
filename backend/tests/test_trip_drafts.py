"""TPVA-89: trips with id + name, drafts per trip id, plans kept for Back."""
import itertools
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.api import itineraries
from app.auth import AuthenticatedUser, get_current_user, get_optional_user
from app.main import app
from app.services import trip_store


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("TRIPS_DATABASE_PATH", str(tmp_path / "trips.sqlite3"))
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def sign_in(subject):
    """Google is mocked: the endpoints only consume a verified identity."""
    user = AuthenticatedUser(id=subject, email=f"{subject}@example.test")
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_optional_user] = lambda: user


def form(destination="Huế", start="2026-12-12", **extra):
    return {"tripId": "x", "destination": destination, "startDate": start,
            "durationDays": "2", "travelerCount": "2", "budgetAmount": "4000000", **extra}


def put_draft(api, trip_id, step=1, **values):
    return api.put(f"/api/trips/{trip_id}/draft", json={"form": form(**values), "step": step})


def test_two_drafts_keep_their_own_form_data(api):
    sign_in("account-a")
    first = put_draft(api, "trip-aaaa1111", step=2, destination="Huế", budgetAmount="3000000")
    second = put_draft(api, "trip-bbbb2222", step=3, destination="Đà Nẵng", start="2027-01-05")
    assert first.status_code == second.status_code == 201

    a = api.get("/api/trips/trip-aaaa1111").json()["trip"]
    b = api.get("/api/trips/trip-bbbb2222").json()["trip"]
    assert a["draft"] == {"form": form(destination="Huế", budgetAmount="3000000"), "step": 2}
    assert b["draft"]["form"]["destination"] == "Đà Nẵng"
    assert (a["status"], a["resume"]) == ("draft", {"view": "form", "step": 2})
    assert b["resume"] == {"view": "form", "step": 3}
    assert a["name"] == "Huế · 12/2026"
    assert b["name"] == "Đà Nẵng · 01/2027"
    assert a["itinerary"] is None and a["plans"] is None


def test_updating_a_draft_returns_200_and_keeps_the_name(api):
    sign_in("account-a")
    put_draft(api, "trip-aaaa1111", step=1)
    assert api.patch("/api/trips/trip-aaaa1111", json={"name": "Family trip"}).status_code == 200
    again = put_draft(api, "trip-aaaa1111", step=2, budgetAmount="5000000")
    assert again.status_code == 200
    trip = again.json()["trip"]
    assert trip["name"] == trip["title"] == "Family trip"
    assert trip["draft"]["form"]["budgetAmount"] == "5000000"


def test_tripname_in_the_form_names_a_new_draft(api):
    sign_in("account-a")
    trip = put_draft(api, "trip-aaaa1111", tripName="Honeymoon").json()["trip"]
    assert trip["name"] == "Honeymoon"


def test_rename_trip(api):
    sign_in("account-a")
    put_draft(api, "trip-aaaa1111")
    renamed = api.patch("/api/trips/trip-aaaa1111", json={"name": "  Tết in Huế  "})
    assert renamed.status_code == 200
    assert renamed.json()["trip"]["name"] == "Tết in Huế"
    assert api.patch("/api/trips/trip-aaaa1111", json={"name": ""}).status_code == 422
    assert api.patch("/api/trips/trip-aaaa1111", json={}).status_code == 422
    assert api.patch("/api/trips/trip-aaaa1111", json={"name": "x" * 121}).status_code == 422


def test_status_moves_only_when_the_data_exists(api):
    sign_in("account-a")
    put_draft(api, "trip-aaaa1111")
    response = api.patch("/api/trips/trip-aaaa1111", json={"status": "planned"})
    assert (response.status_code, response.json()["error"]) == (409, "NO_PLANS")
    response = api.patch("/api/trips/trip-aaaa1111", json={"status": "selected"})
    assert (response.status_code, response.json()["error"]) == (409, "NO_ITINERARY")
    assert api.patch("/api/trips/trip-aaaa1111", json={"status": "done"}).status_code == 422

    trip_store.save_plans("account-a", "trip-aaaa1111", {"candidates": [{"planId": "p1"}]})
    trip = api.get("/api/trips/trip-aaaa1111").json()["trip"]
    assert (trip["status"], trip["resume"]["view"]) == ("planned", "results")

    itinerary = {"planId": "p1", "title": "Plan 1", "request": {"tripId": "trip-aaaa1111"}}
    chosen = api.post("/api/trips", json={"itinerary": itinerary})
    assert chosen.status_code == 201
    trip = chosen.json()["trip"]
    assert trip["id"] == "trip-aaaa1111", "choosing a plan completes the same trip"
    assert (trip["status"], trip["resume"]["view"]) == ("selected", "selected")
    assert trip["plans"] == {"candidates": [{"planId": "p1"}]}
    assert trip["name"] == "Huế · 12/2026", "the itinerary title does not overwrite the name"

    back = api.patch("/api/trips/trip-aaaa1111", json={"status": "draft"}).json()["trip"]
    assert back["status"] == "draft"
    assert back["hasPlans"] and back["hasItinerary"], "going back keeps plans and itinerary"
    assert api.patch("/api/trips/trip-aaaa1111", json={"status": "selected"}).status_code == 200


def test_back_and_reopen_draft_keeps_everything(api):
    sign_in("account-a")
    put_draft(api, "trip-aaaa1111", step=4)
    trip_store.save_plans("account-a", "trip-aaaa1111",
                          {"request": {"tripId": "trip-aaaa1111"}, "candidates": [{"planId": "p1"}]})
    # Back from results to the form: the form is saved again at step 3.
    put_draft(api, "trip-aaaa1111", step=3, budgetAmount="4500000")
    trip = api.get("/api/trips/trip-aaaa1111").json()["trip"]
    assert trip["status"] == "planned", "editing the form does not drop the plans"
    assert trip["draft"] == {"form": form(budgetAmount="4500000"), "step": 3}
    assert trip["plans"]["candidates"] == [{"planId": "p1"}]


def test_list_defaults_to_selected_and_can_include_drafts(api):
    sign_in("account-a")
    put_draft(api, "trip-draft001")
    trip_store.save_plans("account-a", "trip-plan0001", {"candidates": []})
    chosen = api.post("/api/trips", json={"itinerary": {"title": "Chosen", "destination": "Hue"}})
    chosen_id = chosen.json()["trip"]["id"]

    assert [t["id"] for t in api.get("/api/trips").json()["trips"]] == [chosen_id]
    every = api.get("/api/trips?status=all").json()["trips"]
    assert {t["id"] for t in every} == {chosen_id, "trip-draft001", "trip-plan0001"}
    assert all("draft" not in t and "plans" not in t and "itinerary" not in t for t in every)
    assert {t["id"]: t["resume"]["view"] for t in every} == {
        chosen_id: "selected", "trip-draft001": "form", "trip-plan0001": "results"}
    drafts = api.get("/api/trips?status=draft,planned").json()["trips"]
    assert {t["id"] for t in drafts} == {"trip-draft001", "trip-plan0001"}
    assert api.get("/api/trips?status=bogus").status_code == 422


def test_another_account_gets_404_everywhere(api):
    sign_in("account-a")
    put_draft(api, "trip-aaaa1111", step=2)
    trip_store.save_plans("account-a", "trip-aaaa1111", {"candidates": [{"planId": "p1"}]})
    before = api.get("/api/trips/trip-aaaa1111").json()["trip"]

    sign_in("account-b")
    assert api.get("/api/trips?status=all").json() == {"trips": []}
    assert api.get("/api/trips/trip-aaaa1111").status_code == 404
    assert put_draft(api, "trip-aaaa1111", step=0, destination="Stolen").status_code == 404
    assert api.patch("/api/trips/trip-aaaa1111", json={"name": "Mine"}).status_code == 404
    assert api.put("/api/trips/trip-aaaa1111", json={"itinerary": {"title": "x"}}).status_code == 404
    stolen = {"title": "x", "request": {"tripId": "trip-aaaa1111"}}
    assert api.post("/api/trips", json={"itinerary": stolen}).status_code == 404
    assert api.delete("/api/trips/trip-aaaa1111").status_code == 404
    assert trip_store.save_plans("account-b", "trip-aaaa1111", {"candidates": []}) is None

    sign_in("account-a")
    after = api.get("/api/trips/trip-aaaa1111").json()["trip"]
    assert after == before


def test_new_endpoints_require_sign_in(api):
    assert api.put("/api/trips/trip-a/draft", json={"form": {}, "step": 0}).status_code == 401
    assert api.patch("/api/trips/trip-a", json={"name": "x"}).status_code == 401
    assert api.get("/api/trips?status=all").status_code == 401


@pytest.mark.parametrize("trip_id", ["has space", "a/b", "x" * 101])
def test_trip_id_must_match_the_form_pattern(api, trip_id):
    sign_in("account-a")
    response = api.put(f"/api/trips/{trip_id}/draft", json={"form": {}, "step": 0})
    assert response.status_code in (404, 422)
    assert api.get("/api/trips?status=all").json() == {"trips": []}


@pytest.mark.parametrize("body", [
    {"form": {}, "step": -1}, {"form": {}, "step": 11}, {"form": [], "step": 0},
    {"step": 0}, {"form": {}, "step": 0, "owner": "account-b"},
])
def test_invalid_draft_body_is_422(api, body):
    sign_in("account-a")
    assert api.put("/api/trips/trip-aaaa1111/draft", json=body).status_code == 422


def test_migration_keeps_rows_saved_before_tpva_89(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite3"
    monkeypatch.setenv("TRIPS_DATABASE_PATH", str(path))
    with sqlite3.connect(path) as old:
        old.execute("""CREATE TABLE saved_trips (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
            title TEXT NOT NULL, destination TEXT, itinerary_json TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        old.execute("INSERT INTO saved_trips VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("legacy-1", "account-a", "Old trip", "Hue",
                     json.dumps({"title": "Old trip", "days": []}), "2026-11-01", "2026-11-01"))

    listed = trip_store.list_trips("account-a")
    assert [(t["id"], t["name"], t["status"]) for t in listed] == [("legacy-1", "Old trip", "selected")]
    trip = trip_store.get_trip("account-a", "legacy-1")
    assert trip["itinerary"] == {"title": "Old trip", "days": []}
    # Opening the database again does not add the columns twice or lose data.
    trip_store.list_trips("account-a")
    with sqlite3.connect(path) as db:
        columns = [row[1] for row in db.execute("PRAGMA table_info(saved_trips)")]
    assert columns.count("status") == 1 and {"name", "draft_json", "plans_json"} <= set(columns)


def test_default_trip_name():
    assert trip_store.default_trip_name({"destination": "Huế", "startDate": "2026-12-01"}) == "Huế · 12/2026"
    assert trip_store.default_trip_name({"departureLocation": "Hà Nội", "travelMonth": "2027-03"}) == \
        "From Hà Nội · 03/2027"
    request = {"request": {"preferences": {"destination": "H"}, "travelPeriod": {"startDate": "2026-05-02"}}}
    assert trip_store.default_trip_name(request) == "H · 05/2026"


# --- Plans returned progressively by /pipeline-stream are saved under the trip id ---

def _fake_stream(monkeypatch, request, fail_after=None):
    from app.services.ai.freemodel_client import AIError
    monkeypatch.setattr(itineraries, "validate_travel_request",
                        lambda x: type("R", (), {"model_dump": lambda self, **kwargs: request})())
    monkeypatch.setattr("app.services.planning_service._load_planning_dataset", lambda req: {})
    monkeypatch.setattr("app.services.ai.itinerary_generator._candidate_signature", lambda plan: plan["planId"])
    calls = itertools.count(1)  # Thread-safe enough under the GIL; plans run 2 at a time.

    def generate(req, ds, previous_plans=None, max_retries=None, repair_invalid=False, **kwargs):
        index = next(calls)
        if fail_after is not None and index > fail_after:
            raise AIError("API_ERROR", "FreeModel returned HTTP 400")
        return {
            "planId": f"p{index}",
            "theme": f"Theme {index}",
            "differenceSummary": f"Distinct option {index}.",
            "days": [{
                "dayNumber": 1,
                "activities": [
                    {
                        "placeId": f"place-{index}-{n}",
                        "type": "sightseeing",
                    }
                    for n in range(1, 5)
                ],
            }],
        }

    monkeypatch.setattr(itineraries, "generate_candidate", generate)
    monkeypatch.setattr(itineraries, "evaluate_plan", lambda req, plan: {"status": "UNVERIFIED"})
    monkeypatch.setattr(itineraries, "rank_candidate_plans",
                        lambda req, plans, **kwargs: {"ranked": [], "unscored": [], "excluded": []})


def _events(response):
    return [json.loads(line) for line in response.text.splitlines()]


def test_stream_saves_each_plan_under_the_trip_id(api, monkeypatch):
    sign_in("account-a")
    put_draft(api, "trip-aaaa1111", step=4)
    request = {"durationDays": 1, "tripId": "trip-aaaa1111", "tripName": "Weekend",
               "preferences": {"destination": "H"}}
    _fake_stream(monkeypatch, request)
    response = api.post("/itineraries/pipeline-stream", json={"request": request, "count": 2})
    events = _events(response)
    candidates = [e for e in events if e["type"] == "candidate"]
    assert [(e["tripId"], e["tripSaved"]) for e in candidates] == [("trip-aaaa1111", True)] * 2
    assert events[-1]["result"]["savedTripId"] == "trip-aaaa1111"

    trip = api.get("/api/trips/trip-aaaa1111").json()["trip"]
    assert trip["status"] == "planned"
    assert trip["draft"]["step"] == 4, "the draft stays for Back"
    # Plans are generated two at a time, so their order follows completion.
    assert sorted(c["planId"] for c in trip["plans"]["candidates"]) == ["p1", "p2"]
    assert trip["plans"]["complete"] is True
    assert trip["plans"]["result"]["pipelineStatus"] == "COMPLETE"
    assert "candidates" not in trip["plans"]["result"]
    assert trip["name"] == "Huế · 12/2026", "the name chosen with the draft is kept"


def test_stream_keeps_the_first_plan_when_the_llm_fails_later(api, monkeypatch):
    sign_in("account-a")
    request = {"durationDays": 1, "tripId": "trip-new00001", "tripName": "Weekend"}
    _fake_stream(monkeypatch, request, fail_after=1)
    events = _events(api.post("/itineraries/pipeline-stream", json={"request": request, "count": 3}))
    assert events[-1]["type"] == "complete"
    assert events[-1]["result"]["pipelineStatus"] == "PARTIAL"
    trip = api.get("/api/trips/trip-new00001").json()["trip"]
    assert (trip["status"], trip["name"]) == ("planned", "Weekend")
    assert [c["planId"] for c in trip["plans"]["candidates"]] == ["p1"]


def test_stream_refuses_another_accounts_trip_id(api, monkeypatch):
    sign_in("account-a")
    put_draft(api, "trip-aaaa1111")
    sign_in("account-b")
    request = {"durationDays": 1, "tripId": "trip-aaaa1111"}
    _fake_stream(monkeypatch, request)
    response = api.post("/itineraries/pipeline-stream", json={"request": request, "count": 1})
    assert response.status_code == 404
    assert response.json()["error"] == "TRIP_NOT_FOUND"
    sign_in("account-a")
    assert api.get("/api/trips/trip-aaaa1111").json()["trip"]["plans"] is None


def test_stream_without_sign_in_saves_nothing(api, monkeypatch):
    request = {"durationDays": 1, "tripId": "trip-anon0001"}
    _fake_stream(monkeypatch, request)
    events = _events(api.post("/itineraries/pipeline-stream", json={"request": request, "count": 1}))
    assert "tripId" not in next(e for e in events if e["type"] == "candidate")
    assert "savedTripId" not in events[-1]["result"]
    assert trip_store.trip_owner("trip-anon0001") is None


def test_stream_still_completes_when_saving_fails(api, monkeypatch):
    sign_in("account-a")
    request = {"durationDays": 1, "tripId": "trip-aaaa1111"}
    _fake_stream(monkeypatch, request)

    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(itineraries, "save_plans", broken)
    events = _events(api.post("/itineraries/pipeline-stream", json={"request": request, "count": 1}))
    assert next(e for e in events if e["type"] == "candidate")["tripSaved"] is False
    result = events[-1]["result"]
    assert result["tripSaveError"] == "TRIP_SAVE_FAILED"
    assert result["pipelineStatus"] == "COMPLETE"
    assert "locked" not in json.dumps(events)


def test_non_stream_pipeline_also_saves_plans(api, monkeypatch, m4_case):
    request, *_ = m4_case
    request["tripId"] = "trip-pipe0001"
    result = {"pipelineStatus": "COMPLETE", "candidates": [{"planId": "p1"}], "request": request,
              "ranking": {"ranked": [], "unscored": [], "excluded": []}, "warnings": []}
    monkeypatch.setattr(itineraries, "run_itinerary_pipeline", lambda req, count, **kwargs: dict(result))
    sign_in("account-a")
    body = api.post("/itineraries/pipeline", json={"request": request, "count": 1}).json()
    assert body["savedTripId"] == "trip-pipe0001"
    trip = api.get("/api/trips/trip-pipe0001").json()["trip"]
    assert trip["status"] == "planned" and trip["plans"]["candidates"] == [{"planId": "p1"}]

    sign_in("account-b")
    refused = api.post("/itineraries/pipeline", json={"request": request, "count": 1})
    assert refused.status_code == 404
