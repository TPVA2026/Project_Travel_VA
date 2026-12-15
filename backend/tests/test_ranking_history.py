"""TPVA-140: a signed-in user's saved trips personalize ranking (alpha > 0).

Unit tests pin how a saved itinerary becomes a `selected_history` record. API
tests reuse the TPVA-79 world (fake Google sign-in, temporary SQLite, fake LLM at
`itinerary_generator.request_text`) and check that /itineraries/rank and the
pipeline stream score a user the same way.
"""
from copy import deepcopy

import pytest

from app.algorithms.ranking import build_history_profile
from app.services import planning_service as planning
from app.services.input_service import validate_travel_request
from app.services.ranking_history import build_selected_history, itinerary_interest_tags
from app.services.trip_store import create_trip
from test_e2e_flow import (  # noqa: F401  (`world` is a pytest fixture)
    VERIFIED, choose, generator, headers, place_ids, plan_for, stream, to_compact,
    travel_request, world,
)

RANK = "/itineraries/rank"


# ---------------------------------------------------------------- conversion


def tag_dataset():
    return {
        "destinations": [{"id": "HUE"}],
        "attractions": [
            {"id": "a-culture", "interestTags": ["culture"]},
            {"id": "a-nature", "interestTags": ["nature", "relaxation"]},
            {"id": "a-plain", "interestTags": []},
            {"id": "a-no-tags"},
            {"id": "a-bad-tag", "interestTags": ["shopping"]},
            {"id": "a-unverified", "interestTags": ["culture"], "source": "UNVERIFIED import"},
            {"id": "a-dup", "interestTags": ["nature"]},
            {"id": "a-dup", "interestTags": ["nature"]},
        ],
        "dining": [{"id": "r-1", "interestTags": ["culture"]}],
    }


def itinerary(*place_ids_, destination="HUE", kind="sightseeing"):
    return {"destinationId": destination, "days": [{"activities": [
        {"placeId": pid, "type": kind} for pid in place_ids_
    ]}]}


@pytest.fixture
def trips_db(tmp_path, monkeypatch):
    monkeypatch.setenv("TRIPS_DATABASE_PATH", str(tmp_path / "history.sqlite3"))


def test_tags_come_from_tagged_verified_attractions_only():
    tags = itinerary_interest_tags(
        itinerary("a-culture", "a-nature", "a-no-tags", "a-bad-tag", "a-unverified",
                  "a-dup", "missing-place"),
        tag_dataset(),
    )
    assert tags == ["culture", "nature", "relaxation", "sightseeing"]


def test_attraction_with_empty_tag_list_counts_as_sightseeing():
    assert itinerary_interest_tags(itinerary("a-plain"), tag_dataset()) == ["sightseeing"]


def test_dining_stops_never_add_tags():
    plan = itinerary("a-culture")
    plan["days"][0]["activities"].append({"placeId": "r-1", "type": "dining"})
    plan["days"][0]["activities"].append({"placeId": "a-nature", "type": "dining"})
    assert itinerary_interest_tags(plan, tag_dataset()) == ["culture", "sightseeing"]


@pytest.mark.parametrize("places", [
    ("a-no-tags",), ("a-bad-tag",), ("a-unverified",), ("a-dup",), ("missing-place",), (),
])
def test_trip_without_any_usable_tag_gives_no_record(trips_db, places):
    create_trip("user-1", itinerary(*places))
    assert build_selected_history("user-1", "HUE", tag_dataset()) == []


def test_record_shape_uses_the_trip_id(trips_db):
    trip = create_trip("user-1", itinerary("a-culture"))
    assert build_selected_history("user-1", "HUE", tag_dataset()) == [
        {"planId": trip["id"], "interestTags": ["culture", "sightseeing"], "source": "saved_trip"},
    ]


def test_only_this_owner_and_destination(trips_db):
    create_trip("user-1", itinerary("a-culture", destination="DN"))
    create_trip("user-2", itinerary("a-culture"))
    assert build_selected_history("user-1", "HUE", tag_dataset()) == []
    assert build_selected_history(None, "HUE", tag_dataset()) == []
    assert build_selected_history("user-1", None, tag_dataset()) == []


@pytest.mark.parametrize("trips, alpha", [(0, 0.0), (1, 0.1), (2, 0.1), (3, 0.2), (5, 0.2)])
def test_alpha_follows_usable_trip_count(trips_db, trips, alpha):
    for _ in range(trips):
        create_trip("user-1", itinerary("a-culture"))
    history = build_selected_history("user-1", "HUE", tag_dataset())
    assert len(history) == min(trips, 3)
    assert build_history_profile(history)["alpha"] == alpha


def test_untaggable_trips_do_not_use_up_the_limit(trips_db):
    """Newest trips cannot be tagged; the three older tagged trips still reach alpha 0.2."""
    for _ in range(3):
        create_trip("user-1", itinerary("a-culture"))
    for _ in range(3):
        create_trip("user-1", itinerary("a-no-tags"))
    history = build_selected_history("user-1", "HUE", tag_dataset())
    assert len(history) == 3
    assert build_history_profile(history)["alpha"] == 0.2


# ------------------------------------------------------------------ API flow


def quote_plan(dataset, request, index):
    """Trusted fare quote for generated plan `index`, so it can be FEASIBLE and scored."""
    dataset.setdefault("supplementalCostQuotes", []).append({
        "request": validate_travel_request(request).model_dump(mode="json", by_alias=True),
        "plan": generator.hydrate_plan(
            to_compact(plan_for(index)),
            generator.prepare_generation_context(request, dataset),
            request["travelPeriod"]["startDate"],
        ),
        "costs": {"transport": {**VERIFIED, "amount": 100},
                  "accommodation": {**VERIFIED, "amount": 0}},
    })


def tag_places(dataset, index, tags):
    wanted = set(place_ids(index)[:4])
    for place in dataset["attractions"]:
        if place["id"] in wanted:
            place["interestTags"] = list(tags)


def save_history(client, token, trips):
    """Generate and save `trips` chosen itineraries for this account (plans 1..trips)."""
    for n in range(1, trips + 1):
        request = travel_request(f"trip-hist{n:04d}", f"History {n}")
        _, events = stream(client, request, 1, token)
        chosen = events[-1]["result"]["candidates"][0]
        response = client.post("/api/trips", headers=headers(token),
                               json={"itinerary": choose(chosen, request)})
        assert response.status_code == 201


def scores(ranking):
    assert ranking["ranked"], "expected at least one scored plan"
    return [(item["planId"], item["score"], item["components"]) for item in ranking["ranked"]]


@pytest.fixture
def personalized(world):
    """Account A saved 3 culture trips (plans 1-3); then plans 4 (culture) and 5 (nature) stream in."""
    client, dataset, _ = world
    for index in range(1, 6):
        tag_places(dataset, index, ["culture"] if index != 5 else ["nature"])
    save_history(client, "token-a", 3)
    request = travel_request("trip-rank0001", "Ranked")
    request["preferences"]["interests"] = [{"type": "nature"}]
    for index in (4, 5):
        quote_plan(dataset, request, index)
    _, events = stream(client, request, 2, "token-a")
    assert events[-1]["type"] == "complete"
    result = events[-1]["result"]
    plans = [candidate["plan"] for candidate in result["candidates"]]
    return client, dataset, request, plans, result["ranking"]


def test_rank_and_pipeline_stream_agree_for_the_same_user(personalized):
    client, _, request, plans, stream_ranking = personalized
    response = client.post(RANK, headers=headers("token-a"), json={"request": request, "plans": plans})
    assert response.status_code == 200
    ranking = response.json()
    assert {item["planId"] for item in stream_ranking["ranked"]} == {"plan-4", "plan-5"}
    assert scores(ranking) == scores(stream_ranking)  # same order, scores and components
    assert all(item["components"]["alpha"] == 0.2 for item in ranking["ranked"])
    by_id = {item["planId"]: item["components"] for item in ranking["ranked"]}
    assert by_id["plan-4"]["P_history"] == 1.0  # culture matches every saved trip
    assert by_id["plan-5"]["P_history"] < by_id["plan-4"]["P_history"]


def test_history_changes_the_score_only_for_its_owner(personalized):
    client, _, request, plans, _ = personalized
    body = {"request": request, "plans": plans}
    signed_in = client.post(RANK, headers=headers("token-a"), json=body).json()
    other = client.post(RANK, headers=headers("token-b"), json=body).json()
    anonymous = client.post(RANK, json=body).json()

    assert scores(other) == scores(anonymous)
    assert all(item["components"]["alpha"] == 0 for item in other["ranked"])
    assert scores(signed_in) != scores(anonymous)


def test_not_signed_in_ranks_exactly_as_before(personalized):
    """Anonymous /rank equals ranking with no history at all (alpha 0)."""
    client, _, request, plans, _ = personalized
    anonymous = client.post(RANK, json={"request": request, "plans": plans}).json()
    baseline = planning.rank_candidate_plans(deepcopy(request), deepcopy(plans))
    assert scores(anonymous) == scores(baseline)
    for item in anonymous["ranked"]:
        components = item["components"]
        assert components["alpha"] == 0
        assert components["P_personalized"] == components["P_current"]


def test_pipeline_without_sign_in_keeps_alpha_zero(world):
    client, dataset, _ = world
    request = travel_request("trip-anon0001", "Anonymous")
    quote_plan(dataset, request, 1)
    _, events = stream(client, request, 1)
    ranked = events[-1]["result"]["ranking"]["ranked"]
    assert ranked
    assert all(item["components"]["alpha"] == 0 for item in ranked)


def test_non_stream_pipeline_uses_the_same_history(personalized):
    client, dataset, request, _, _ = personalized
    quote_plan(dataset, request, 6)  # the next fake LLM call returns plan-6
    tag_places(dataset, 6, ["culture"])  # untagged plans with interests stay unscored
    response = client.post("/itineraries/pipeline", headers=headers("token-a"),
                           json={"request": request, "count": 1})
    assert response.status_code == 200
    ranking = response.json()["ranking"]
    assert [item["planId"] for item in ranking["ranked"]] == ["plan-6"]
    assert ranking["ranked"][0]["components"]["alpha"] == 0.2
    after = client.post(RANK, headers=headers("token-a"), json={
        "request": request, "plans": [c["plan"] for c in response.json()["candidates"]],
    }).json()
    assert scores(after) == scores(ranking)


@pytest.mark.parametrize("extra", [
    {"selectedHistory": [{"planId": "x", "interestTags": ["culture"]}]},
    {"selected_history": []},
    {"history": []},
    {"alpha": 0.2},
])
def test_rank_body_cannot_carry_history_or_alpha(personalized, extra):
    client, _, request, plans, _ = personalized
    response = client.post(RANK, headers=headers("token-a"),
                           json={"request": request, "plans": plans, **extra})
    assert response.status_code == 422


def test_history_failure_falls_back_to_alpha_zero(personalized, monkeypatch):
    client, _, request, plans, _ = personalized

    def broken(*args, **kwargs):
        raise OSError("trips database unavailable")

    monkeypatch.setattr(planning, "selected_history_for_request", broken)
    response = client.post(RANK, headers=headers("token-a"), json={"request": request, "plans": plans})
    assert response.status_code == 200
    ranked = response.json()["ranked"]
    assert ranked
    assert all(item["components"]["alpha"] == 0 for item in ranked)
