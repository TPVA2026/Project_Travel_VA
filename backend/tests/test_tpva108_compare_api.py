"""TPVA-108: replacing a stop in Compare must preserve other candidates."""

from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def compare_case(m4_case, monkeypatch):
    request, plan, dataset, _ = deepcopy(m4_case)

    replacement = deepcopy(dataset["attractions"][0])
    replacement.update({
        "id": "s2",
        "destinationId": "HUE",
        "priceVnd": 150,
    })
    dataset["attractions"].append(replacement)

    dataset["travel_matrix"].append({
        "from": "s2",
        "to": "r1",
        "durationMin": 35,
        "distanceKm": 8,
    })

    monkeypatch.setattr(
        "app.services.place_replacement.load_dataset",
        lambda request: dataset,
    )

    plan_a = deepcopy(plan)
    plan_a["planId"] = "candidate-A"

    plan_b = deepcopy(plan)
    plan_b["planId"] = "candidate-B"

    return request, [plan_a, plan_b]


def test_compare_edits_only_selected_candidate(compare_case):
    request, candidates = compare_case
    original = deepcopy(candidates)

    body = {
        "request": request,
        "plan": candidates[0],
        "dayNumber": 1,
        "activityId": "a1",
        "newPlaceId": "s2",
    }

    with TestClient(app) as client:
        response = client.post("/itineraries/replace-place", json=body)

    assert response.status_code == 200, response.text

    updated = response.json()
    assert updated["plan"]["planId"] == "candidate-A"
    assert updated["plan"]["days"][0]["activities"][0]["placeId"] == "s2"

    assert candidates == original
    assert candidates[1]["days"][0]["activities"][0]["placeId"] == "s1"


def test_compare_replacement_keeps_candidate_identity(compare_case):
    request, candidates = compare_case

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/replace-place",
            json={
                "request": request,
                "plan": candidates[1],
                "dayNumber": 1,
                "activityId": "a1",
                "newPlaceId": "s2",
            },
        )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["plan"]["planId"] == "candidate-B"
    assert result["replacedPlace"]["activityId"] == "a1"
    assert result["replacedPlace"]["previousPlaceId"] == "s1"
    assert result["replacedPlace"]["newPlaceId"] == "s2"

    assert result["status"] in {
        "FEASIBLE", "UNVERIFIED", "INFEASIBLE"
    }
    assert "evaluation" in result
    assert "ranking" in result
    assert "warnings" in result


def test_compare_revalidates_all_candidate_plans(compare_case):
    request, candidates = compare_case
    original = deepcopy(candidates)

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/replace-place",
            json={
                "request": request,
                "plan": candidates[0],
                "dayNumber": 1,
                "activityId": "a1",
                "newPlaceId": "s2",
                "candidatePlans": candidates,
            },
        )

    assert response.status_code == 200, response.text

    result = response.json()
    assert result["plan"]["planId"] == "candidate-A"
    assert result["plan"]["days"][0]["activities"][0]["placeId"] == "s2"

    ranking = result["ranking"]
    assert isinstance(ranking, dict)

    ranked_ids = {
        item["planId"]
        for key in ("ranked", "unscored", "excluded")
        for item in ranking.get(key, [])
    }

    assert ranked_ids == {"candidate-A", "candidate-B"}
    assert candidates == original


def test_compare_rejects_duplicate_candidate_ids(compare_case):
    request, candidates = compare_case
    candidates[1]["planId"] = candidates[0]["planId"]

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/replace-place",
            json={
                "request": request,
                "plan": candidates[0],
                "dayNumber": 1,
                "activityId": "a1",
                "newPlaceId": "s2",
                "candidatePlans": candidates,
            },
        )

    assert response.status_code == 422
    assert response.json()["error"] == "INVALID_CANDIDATES"


def test_compare_rejects_missing_selected_candidate(compare_case):
    request, candidates = compare_case

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/replace-place",
            json={
                "request": request,
                "plan": candidates[0],
                "dayNumber": 1,
                "activityId": "a1",
                "newPlaceId": "s2",
                "candidatePlans": [candidates[1]],
            },
        )

    assert response.status_code == 422
    assert response.json()["error"] == "INVALID_CANDIDATES"


def test_compare_rejects_stale_selected_candidate(compare_case):
    request, candidates = compare_case
    stale = deepcopy(candidates)
    stale[0]["title"] = "Outdated candidate"

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/replace-place",
            json={
                "request": request,
                "plan": candidates[0],
                "dayNumber": 1,
                "activityId": "a1",
                "newPlaceId": "s2",
                "candidatePlans": stale,
            },
        )

    assert response.status_code == 422
    assert response.json()["error"] == "INVALID_CANDIDATES"
