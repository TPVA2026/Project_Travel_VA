from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def api_case(m4_case, monkeypatch):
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

    return {
        "request": request,
        "plan": plan,
        "dayNumber": 1,
        "activityId": "a1",
        "newPlaceId": "s2",
    }


def test_api_replaces_stop(api_case):
    with TestClient(app) as client:
        response = client.post(
            "/itineraries/replace-place",
            json=api_case,
        )

    assert response.status_code == 200, response.text

    data = response.json()
    day = data["plan"]["days"][0]

    assert day["activities"][0]["placeId"] == "s2"
    assert day["travelLegs"][0]["fromPlaceId"] == "s2"
    assert day["travelLegs"][0]["durationMin"] == 35
    assert data["replacedPlace"]["previousPlaceId"] == "s1"

    assert data["status"] in {
        "FEASIBLE",
        "UNVERIFIED",
        "INFEASIBLE",
    }
    assert "evaluation" in data
    assert "ranking" in data
    assert "warnings" in data


def test_api_rejects_unknown_place(api_case):
    api_case["newPlaceId"] = "does-not-exist"

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/replace-place",
            json=api_case,
        )

    assert response.status_code == 404
    assert response.json()["error"] == "PLACE_NOT_FOUND"


def test_api_rejects_duplicate_place(api_case):
    api_case["newPlaceId"] = "r1"
    api_case["activityId"] = "a2"

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/replace-place",
            json=api_case,
        )

    assert response.status_code == 422
    assert response.json()["error"] == "SAME_PLACE"


def test_api_rejects_invalid_day(api_case):
    api_case["dayNumber"] = 99

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/replace-place",
            json=api_case,
        )

    assert response.status_code == 404
    assert response.json()["error"] == "DAY_NOT_FOUND"


def test_api_rejects_invalid_request_shape(api_case):
    api_case["dayNumber"] = "one"

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/replace-place",
            json=api_case,
        )

    assert response.status_code == 422
