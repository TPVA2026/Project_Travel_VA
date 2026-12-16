"""TPVA-54 regression: replay the Huế acceptance scenarios in-process.

Scenarios and expected results live in tests/fixtures/acceptance/hue_scenarios.json
and are judged by the same code as the live runner (scripts/run_acceptance_scenarios.py).
Known product gaps are xfails with their owner. When the owning team fixes one,
the scenario passes and the entry should be removed from KNOWN_GAPS.
"""
from copy import deepcopy
import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from scripts.run_acceptance_scenarios import judge, load_scenarios

client = TestClient(app)

LIVE_ONLY = {
    "S02_valid_3day_generate": "needs FREEMODEL_API_KEY and network; run scripts/run_acceptance_scenarios.py",
}
KNOWN_GAPS = {
    "S16_no_destination_generate": "M3/M6: skipped destination returns 422 NO_DATA; PR #50 suggest_destinations is not wired into /generate",
    "S19_invalid_transport_type": "M1: input_service drops non-string transportation values instead of returning 422 (fix proposed in TPVA-53)",
}


@pytest.mark.parametrize("scenario", load_scenarios(), ids=lambda s: s["id"])
def test_acceptance_scenario(scenario, monkeypatch):
    if scenario["id"] in LIVE_ONLY:
        pytest.skip(LIVE_ONLY[scenario["id"]])
    monkeypatch.delenv("FREEMODEL_API_KEY", raising=False)
    if scenario["id"] == "S09_missing_food_price":
        # This regression must stay a missing-price case even when M2 later
        # adds a price for REST_H_01 to the shared Huế data.
        from app.services import planning_service

        dataset = deepcopy(
            planning_service.load_dataset(request=scenario["body"]["request"])
        )
        restaurant = next(
            place for place in dataset["dining"]
            if place["id"] == "REST_H_01"
        )
        restaurant["avgPricePerPersonVnd"] = None
        restaurant["priceStatus"] = "UNVERIFIED"
        restaurant.pop("priceRangeVnd", None)
        monkeypatch.setattr(
            planning_service, "load_dataset", lambda **_: dataset
        )
    if "raw" in scenario:
        resp = client.post(scenario["endpoint"], content=scenario["raw"], headers={"Content-Type": "application/json"})
    else:
        resp = client.post(scenario["endpoint"], json=scenario["body"])
    try:
        body = resp.json()
    except ValueError:
        body = resp.text
    verdict, notes = judge(scenario, resp.status_code, body)
    if scenario["id"] in KNOWN_GAPS and verdict == "FAIL":
        pytest.xfail(f"{KNOWN_GAPS[scenario['id']]} ({'; '.join(notes)})")
    assert verdict == "PASS", notes


def test_never_feasible_without_evidence():
    """No scenario in the Huế set may come back FEASIBLE: the dataset has no verified legs or trip costs."""
    for scenario in load_scenarios():
        if scenario["endpoint"] != "/itineraries/evaluate" or scenario.get("server") or "raw" in scenario:
            continue
        resp = client.post(scenario["endpoint"], json=scenario["body"])
        if resp.status_code == 200:
            assert resp.json()["status"] != "FEASIBLE", scenario["id"]


def test_estimated_route_values_must_match_the_dataset_estimate(monkeypatch):
    """The model may copy an estimated leg or leave it null, but not invent values."""
    scenario = next(
        item for item in load_scenarios()
        if item["id"] == "S03_valid_3day_evaluate"
    )
    body = deepcopy(scenario["body"])
    leg = body["plan"]["days"][0]["travelLegs"][0]
    assert leg["durationMin"] is None and leg["distanceKm"] is None

    leg.update(durationMin=7, distanceKm=2.1)  # Same as the dataset estimate.
    assert client.post("/itineraries/evaluate", json=body).status_code == 200

    leg.update(durationMin=3)
    response = client.post("/itineraries/evaluate", json=body)

    assert response.status_code == 422
    result = response.json()
    assert result["error"] == "INVALID_PLAN"
    assert any(
        "ATTR_H_03->ATTR_H_05 durationMin must be 7 per dataset, got 3"
        in detail for detail in result["details"]
    )
