"""Client flow through generate, evaluate and rank; no external AI."""
from copy import deepcopy
import json
from compact_test_helpers import to_compact
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import planning_service as planning
from app.services.ai.freemodel_client import AIError
from app.services.ai import itinerary_generator as generator

client = TestClient(app)


def _distinct(candidate, suffix):
    """TPVA-88: give a candidate its own places (except the first activity),
    so it does not count as too similar to the others."""
    for activity in candidate["days"][0]["activities"][1:]:
        activity["placeId"] += suffix
    first = candidate["days"][0]["activities"][0]["placeId"]
    for leg in candidate["days"][0]["travelLegs"]:
        for key in ("fromPlaceId", "toPlaceId"):
            if leg[key] != first:
                leg[key] += suffix
    return candidate


@pytest.fixture
def pipeline(m4_case, monkeypatch):
    request, plan, dataset, _ = m4_case
    # Extend the generation fixture without changing shared M4 data.
    day = plan["days"][0]

    for i in range(2, 5):
        place_id = f"s{i}"
        previous = day["activities"][-1]["placeId"]

        dataset["attractions"].append({
            "id": place_id,
            "destinationId": "HUE",
            "priceVnd": 0,
            "priceScope": "perPerson",
            "opening_hours": "07:00 - 17:30",
            "durationMin": 30,
        })

        day["activities"].append({
            "activityId": f"extra-{i}",
            "placeId": place_id,
            "type": "sightseeing",
            "startTime": f"{10 + i}:00",
            "endTime": f"{10 + i}:30",
            "estimatedCostVnd": 0,
            "costStatus": "KNOWN",
            "reason": "Additional test attraction",
        })

        dataset["travel_matrix"].append({
            "from": previous,
            "to": place_id,
            "durationMin": 10,
            "distanceKm": 1,
        })

        day["travelLegs"].append({
            "fromPlaceId": previous,
            "toPlaceId": place_id,
            "durationMin": 10,
            "distanceKm": 1,
        })


    previous = day["activities"][-1]["placeId"]

    dataset["dining"].append({
        "id": "r2",
        "destinationId": "HUE",
        "avgPricePerPersonVnd": 0,
        "openingHours": "08:00 - 22:00",
        "durationMin": 60,
    })

    day["activities"].append({
        "activityId": "extra-dinner",
        "placeId": "r2",
        "type": "dining",
        "startTime": "18:00",
        "endTime": "19:00",
        "estimatedCostVnd": 0,
        "costStatus": "KNOWN",
        "reason": "Test dinner",
    })

    dataset["travel_matrix"].append({
        "from": previous,
        "to": "r2",
        "durationMin": 10,
        "distanceKm": 1,
    })

    day["travelLegs"].append({
        "fromPlaceId": previous,
        "toPlaceId": "r2",
        "durationMin": 10,
        "distanceKm": 1,
    })

    request["departureLocation"] = " Hue "
    request["budget"]["currency"] = " vnd "
    request["preferences"] = {"destination": "HUE"}
    for place in dataset["attractions"] + dataset["dining"]:
        place["destinationId"] = "HUE"
    monkeypatch.setattr(generator, "load_dataset", lambda **kwargs: dataset)
    monkeypatch.setattr(planning, "load_dataset", lambda **kwargs: dataset)
    def fake_llm(*args, **kwargs):
        if args[1].get("title") != "CompactPlan":
            return json.dumps(plan)

        compact = to_compact(plan)

        # Preserve deliberately invalid AI fields.
        if "verified" in plan:
            compact["verified"] = plan["verified"]

        for full_day, compact_day in zip(
            plan["days"], compact["days"]
        ):
            for full_activity, compact_activity in zip(
                full_day["activities"],
                compact_day["activities"],
            ):
                if full_activity["estimatedCostVnd"] == 101:
                    compact_activity["estimatedCostVnd"] = 101

        return json.dumps(compact)

    text = Mock(side_effect=fake_llm)
    monkeypatch.setattr(generator, "request_text", text)
    prompt = Mock(wraps=generator.build_prompt)
    monkeypatch.setattr(generator, "build_prompt", prompt)
    evaluator = Mock(wraps=planning.evaluate_feasibility)
    monkeypatch.setattr(planning, "evaluate_feasibility", evaluator)
    return request, plan, dataset, text, prompt, evaluator


@pytest.mark.parametrize("case", ["valid", "budget", "missing_matrix"])
def test_generate_evaluate_rank_pipeline(pipeline, case):
    request, plan, dataset, text, prompt, evaluator = pipeline
    if case == "budget":
        request["budget"]["amount"] = 1
    elif case == "missing_matrix":
        dataset["travel_matrix"] = []
        for leg in plan["days"][0]["travelLegs"]:
            leg.update(durationMin=None, distanceKm=None)
    if case == "valid":
        for place in dataset["dining"]:
            if place["id"] == "r1":
                place["unverifiedFields"] = ["avgPricePerPersonVnd"]

    if case == "valid":
        for day in plan["days"]:
            for activity in day["activities"]:
                if activity["placeId"] == "r1":
                    activity["costStatus"] = "KNOWN"  # numeric dataset price remains usable

    before = deepcopy((request, plan, dataset))
    generated = client.post("/itineraries/generate", json=request)
    assert generated.status_code == 200
    assert generated.json()["status"] == "UNVERIFIED"

    hydrated = generated.json()["plan"]

    assert generator.validate_schema(hydrated) == []
    assert to_compact(hydrated) == to_compact(plan)

    for actual_day, expected_day in zip(
        hydrated["days"], plan["days"]
    ):
        assert actual_day["date"] == expected_day["date"]
        assert actual_day["travelLegs"] == expected_day["travelLegs"]

        for actual, expected in zip(
            actual_day["activities"],
            expected_day["activities"],
        ):
            for field in (
                "type",
                "estimatedCostVnd",
                "costStatus",
            ):
                assert actual[field] == expected[field]
    text.assert_called_once()
    normalized = prompt.call_args.args[0]
    assert normalized["departureLocation"] == "Hue"
    assert normalized["budget"]["currency"] == "VND"
    evaluated = client.post("/itineraries/evaluate", json={"request": request, "plan": generated.json()["plan"]})
    assert evaluated.status_code == 200
    result = evaluated.json()
    expected_status = {
        "valid": "FEASIBLE",
        "budget": "INFEASIBLE",
        "missing_matrix": "UNVERIFIED",
    }[case]
    assert result["status"] == expected_status
    if case == "missing_matrix":
        assert any(c["code"] == "UNSUPPORTED_LEG" for c in result["reasons"])
        assert plan["days"][0]["travelLegs"][0]["durationMin"] is None

    ranked = client.post(
        "/itineraries/rank", json={"request": request, "plans": [generated.json()["plan"]]}
    )
    assert ranked.status_code == 200
    ranking = ranked.json()
    assert ranking["unscored"] == []
    if case == "valid":
        assert [item["planId"] for item in ranking["ranked"]] == [generated.json()["plan"]["planId"]]
        assert ranking["excluded"] == []
    else:
        assert ranking["ranked"] == []
        assert ranking["excluded"][0]["status"] == expected_status
    # Evaluate and rank use the same planning-service evaluation policy.
    assert evaluator.call_count == 2
    assert (request, plan, dataset) == before


@pytest.mark.parametrize("candidate_count", [0, 1, 2, 3])
def test_pipeline_endpoint_returns_zero_to_three_candidates(
    pipeline, monkeypatch, candidate_count
):
    request, plan, _, _, _, _ = pipeline
    plans = []
    place_ids = ["ATTR_H_01", "ATTR_H_02", "ATTR_H_03"]
    for index, place_id in enumerate(place_ids[:candidate_count]):
        candidate = deepcopy(plan)
        candidate["planId"] = f"pipeline-{index + 1}"
        candidate["days"][0]["activities"][0]["placeId"] = place_id
        plans.append(_distinct(candidate, f"-p{index}"))

    calls = 0

    def generate(_request, _dataset, *, previous_plans):
        nonlocal calls
        if calls < candidate_count:
            result = plans[calls]
            calls += 1
            return result
        calls += 1
        if candidate_count == 0:
            raise AIError("EMPTY", "No candidate was generated.")
        raise AIError("API_ERROR", "Generation stopped.")

    monkeypatch.setattr(planning, "generate_candidate", generate)
    monkeypatch.setattr(
        planning,
        "evaluate_plan",
        lambda _request, candidate, **_kwargs: {
            "planId": candidate["planId"],
            "status": "FEASIBLE",
            "reasons": [],
            "components": {},
        },
    )
    monkeypatch.setattr(
        planning,
        "rank_candidate_plans",
        lambda _request, candidates, **_kwargs: {
            "ranked": [{"planId": item["planId"]} for item in candidates],
            "unscored": [],
            "excluded": [],
        },
    )

    response = client.post(
        "/itineraries/pipeline",
        json={"request": request, "count": 3},
    )
    if candidate_count == 0:
        assert response.status_code == 502
        assert response.json()["error"] == "NO_CANDIDATES"
        return

    assert response.status_code == 200
    result = response.json()
    assert len(result["candidates"]) == candidate_count
    assert result["pipelineStatus"] == (
        "COMPLETE" if candidate_count == 3 else "PARTIAL"
    )
    assert len(result["ranking"]["ranked"]) == candidate_count
    assert all(
        candidate["status"] == "FEASIBLE"
        and candidate["evaluation"]["status"] == "FEASIBLE"
        for candidate in result["candidates"]
    )
    if candidate_count < 3:
        assert any(
            warning["code"] == "INSUFFICIENT_CANDIDATES"
            for warning in result["warnings"]
        )


def test_pipeline_makes_duplicate_candidate_ids_unique(pipeline, monkeypatch):
    request, plan, _, _, _, _ = pipeline
    place_ids = ["ATTR_H_01", "ATTR_H_02", "ATTR_H_03"]
    plans = []
    for index, place_id in enumerate(place_ids):
        candidate = deepcopy(plan)
        candidate["planId"] = "same-id"
        candidate["days"][0]["activities"][0]["placeId"] = place_id
        plans.append(_distinct(candidate, f"-p{index}"))

    calls = {"count": 0}

    def generate(_request, _dataset, *, previous_plans):
        result = plans[calls["count"]]
        calls["count"] += 1
        return result

    monkeypatch.setattr(planning, "generate_candidate", generate)
    monkeypatch.setattr(
        planning,
        "evaluate_plan",
        lambda _request, candidate, **_kwargs: {
            "planId": candidate["planId"],
            "status": "UNVERIFIED",
            "reasons": [],
            "components": {},
        },
    )
    captured = {}

    def rank(_request, candidates, **_kwargs):
        captured["ids"] = [candidate["planId"] for candidate in candidates]
        return {"ranked": [], "unscored": [], "excluded": []}

    monkeypatch.setattr(planning, "rank_candidate_plans", rank)

    response = client.post(
        "/itineraries/pipeline",
        json={"request": request, "count": 3},
    )

    assert response.status_code == 200
    result = response.json()
    ids = [candidate["planId"] for candidate in result["candidates"]]
    assert ids == ["same-id", "same-id-2", "same-id-3"]
    assert captured["ids"] == ids


def test_pipeline_preserves_upstream_rate_limit_status(pipeline, monkeypatch):
    request, _, _, _, _, _ = pipeline
    monkeypatch.setattr(
        planning,
        "generate_candidate",
        Mock(side_effect=AIError("API_ERROR", "FreeModel returned HTTP 429", 429)),
    )

    response = client.post(
        "/itineraries/pipeline",
        json={"request": request, "count": 3},
    )

    assert response.status_code == 429
    assert response.json()["error"] == "RATE_LIMIT"


@pytest.mark.parametrize("case", ["request", "unsupported", "missing_ids", "schema", "place", "mapping", "cost"])
def test_pipeline_rejects_before_downstream(pipeline, case):
    request, plan, dataset, text, _, evaluator = pipeline
    if case == "request":
        request["durationDays"] = 0
    elif case == "unsupported":
        request["preferences"]["destination"] = "unsupported"
    elif case == "missing_ids":
        dataset["destinations"] = []
    elif case == "schema":
        plan["verified"] = True
    elif case == "place":
        plan["days"][0]["activities"][0]["placeId"] = "unknown"
    elif case == "mapping":
        dataset["attractions"][0]["destinationId"] = "unrelated"
    else:
        plan["days"][0]["activities"][0]["estimatedCostVnd"] = 101
    response = client.post("/itineraries/generate", json=request)
    assert response.status_code == 422
    evaluator.assert_not_called()
    if case in ("request", "unsupported", "missing_ids"):
        text.assert_not_called()
    else:
        text.assert_called_once()
    # A client cannot bypass generation's gate by submitting the same pair.
    assert client.post("/itineraries/evaluate", json={"request": request, "plan": plan}).status_code == 422
    evaluator.assert_not_called()


def test_generation_dataset_failure_is_safe(pipeline, monkeypatch):
    request, _, _, text, _, evaluator = pipeline
    monkeypatch.setattr(generator, "load_dataset", Mock(side_effect=OSError("private secret")))
    response = client.post("/itineraries/generate", json=request)
    assert response.status_code == 500
    assert response.json() == {"error": "INTERNAL"}
    text.assert_not_called()
    evaluator.assert_not_called()


def test_ranking_rejects_client_declared_status_and_score(pipeline):
    _, _, _, text, _, evaluator = pipeline
    response = client.post("/itineraries/rank", json={"status": "FEASIBLE", "score": 100})
    assert response.status_code == 422
    assert response.json()["detail"]
    text.assert_not_called()
    evaluator.assert_not_called()


def test_pipeline_hides_infeasible_candidate_and_picks_a_shown_primary(pipeline, monkeypatch):
    """M4-5: an INFEASIBLE candidate is HIDDEN and never becomes the primary plan."""
    request, plan, _, _, _, _ = pipeline
    plans = []
    for index in range(2):
        candidate = deepcopy(plan)
        candidate["planId"] = f"p{index}"
        candidate["days"][0]["activities"][0]["placeId"] = ["s1", "s2"][index]
        plans.append(_distinct(candidate, f"-p{index}"))
    calls = {"count": 0}

    def generate(_request, _dataset, *, previous_plans):
        result = plans[calls["count"]]
        calls["count"] += 1
        return result

    fix = "Move the visit to start at 07:00 or later."

    def evaluate(_request, candidate, **_kwargs):
        if candidate["planId"] == "p0":
            return {"planId": "p0", "status": "INFEASIBLE", "components": {}, "reasons": [{
                "status": "INFEASIBLE", "code": "OUTSIDE_OPENING_HOURS", "path": "days[0]",
                "message": "m", "userMessage": "Too early.", "fixSuggestion": fix,
            }]}
        return {"planId": candidate["planId"], "status": "FEASIBLE", "reasons": [], "components": {}}

    monkeypatch.setattr(planning, "generate_candidate", generate)
    monkeypatch.setattr(planning, "evaluate_plan", evaluate)
    monkeypatch.setattr(planning, "rank_candidate_plans",
                        lambda *_args, **_kwargs: {"ranked": [], "unscored": [], "excluded": []})

    response = client.post("/itineraries/pipeline", json={"request": request, "count": 2})

    assert response.status_code == 200, response.text
    result = response.json()
    shown = {c["planId"]: c["presentation"]["display"] for c in result["candidates"]}
    assert shown == {"p0": "HIDDEN", "p1": "MAIN"}
    hidden = result["candidates"][0]["presentation"]
    assert hidden["repairable"] is True
    assert hidden["fixes"][0]["fixSuggestion"] == fix
    assert result["plan"]["planId"] == "p1"


def test_pipeline_explains_conflict_when_no_plan_is_feasible(pipeline, monkeypatch):
    """M4-10: an over-budget only candidate yields constraintConflict, not a hidden 'main' plan."""
    request, plan, _, _, _, _ = pipeline
    request["budget"]["amount"] = 1
    monkeypatch.setattr(planning, "generate_candidate",
                        lambda _request, _dataset, *, previous_plans: deepcopy(plan))

    response = client.post("/itineraries/pipeline", json={"request": request, "count": 1})

    assert response.status_code == 200
    result = response.json()
    assert result["candidates"][0]["presentation"]["display"] == "HIDDEN"
    assert result["primaryHidden"] is True
    conflict = result["constraintConflict"]
    assert conflict["status"] == "NO_FEASIBLE_PLAN"
    assert conflict["conflicts"][0]["constraint"] == "BUDGET"
    assert conflict["adjustOptions"][0]["changes"][0]["field"] == "budget.amount"


def _copy(plan, plan_id, suffix):
    candidate = deepcopy(plan)
    candidate["planId"] = plan_id
    candidate["days"][0]["activities"][0]["placeId"] += suffix
    return _distinct(candidate, suffix)


def _mock_pipeline(monkeypatch, outputs):
    queue = list(outputs)

    def generate(_request, _dataset, *, previous_plans):
        if not queue:
            raise AIError("API_ERROR", "Generation stopped.")
        return queue.pop(0)

    monkeypatch.setattr(planning, "generate_candidate", generate)
    monkeypatch.setattr(planning, "evaluate_plan", lambda _r, candidate, **_k: {
        "planId": candidate["planId"], "status": "FEASIBLE", "reasons": [], "components": {}})
    monkeypatch.setattr(planning, "rank_candidate_plans", lambda _r, candidates, **_k: {
        "ranked": [{"planId": c["planId"]} for c in candidates], "unscored": [], "excluded": []})


def test_pipeline_regenerates_a_plan_too_similar_to_an_earlier_one(pipeline, monkeypatch):
    """TPVA-88: Jaccard >= 0.6 with an earlier plan -> generate again."""
    request, plan, _, _, _, _ = pipeline
    first = _copy(plan, "A", "-a")
    near_copy = deepcopy(first)
    near_copy["planId"] = "A2"
    near_copy["days"][0]["activities"][0]["placeId"] = "other-place"
    _mock_pipeline(monkeypatch, [first, near_copy, _copy(plan, "B", "-b"), _copy(plan, "C", "-c")])

    result = client.post("/itineraries/pipeline", json={"request": request, "count": 3}).json()

    assert [c["planId"] for c in result["candidates"]] == ["A", "B", "C"]
    assert result["pipelineStatus"] == "COMPLETE"


def test_pipeline_keeps_a_similar_plan_only_when_attempts_run_out(pipeline, monkeypatch):
    request, plan, _, _, _, _ = pipeline
    first = _copy(plan, "A", "-a")
    near_copy = deepcopy(first)
    near_copy["planId"] = "A2"
    near_copy["days"][0]["activities"][0]["placeId"] = "other-place"
    _mock_pipeline(monkeypatch, [first, near_copy])

    result = client.post("/itineraries/pipeline", json={"request": request, "count": 2}).json()

    assert [c["planId"] for c in result["candidates"]] == ["A", "A2"]
    assert [w["code"] for w in result["warnings"] if w.get("planId") == "A2"] == ["TOO_SIMILAR_CANDIDATES"]
    assert result["pipelineStatus"] == "PARTIAL"
