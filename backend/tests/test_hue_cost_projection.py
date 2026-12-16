from copy import deepcopy

from app.services.hue_cost_projection import project_hue_costs
from app.algorithms.cost_validator import evaluate_candidate_costs
from app.services.data_service import load_dataset
from app.services.price_evidence import price_evidence_status
from app.services.ai.planning_price import planning_price


def projection_case():
    return ({"durationDays": 3, "travelers": {"count": 3}},
            {"destinationId": "H", "days": [{"activities": [
                {"activityId": "meal", "placeId": "r", "type": "dining"}]}]},
            {"demoCostPolicy": {}, "hotels": [], "dining": []},
            {"known_total": 200000, "missing_costs": ["meal", "accommodation", "transport"],
             "breakdown": {"accommodation": None}})


def test_room_and_meal_estimate_is_counted_once():
    request, plan, dataset, cost = projection_case()
    dataset["demoCostPolicy"] = {"status": "ESTIMATED"}
    dataset["hotels"] = [{"destinationId": "H", "demoDefault": True, "capacityAdults": 2,
                           "pricePerRoomNightVnd": 1000000, "name": "Hotel", "roomType": "Double",
                           "sourceUrl": "https://example.org/rooms", "note": "from-price"}]
    dataset["dining"] = [{"id": "r", "name": "Meal", "avgPricePerPersonVnd": 50000,
                          "priceStatus": "ESTIMATED", "diningEstimateEvidence": {"sourceUrl": "https://example.org/menu"}}]
    before = deepcopy((request, plan, dataset, cost))
    result = project_hue_costs(request, plan, dataset, cost)
    assert result["items"][0]["rooms"] == 2
    assert result["items"][0]["nights"] == 2
    assert result["subtotalVnd"] == 4350000
    assert result["totalVnd"] is None
    assert result["uncovered"] == ["transport"]
    assert (request, plan, dataset, cost) == before
    cost.update(missing_costs=["transport"], breakdown={"accommodation": 4000000}, known_total=4350000)
    assert project_hue_costs(request, plan, dataset, cost)["items"] == []


def test_demo_estimates_cannot_become_known_costs(m4_case):
    dataset = load_dataset()
    request, plan, _, _ = m4_case
    plan["destinationId"] = "H"
    activity = plan["days"][0]["activities"][1]
    activity.update(placeId="REST_H_02", estimatedCostVnd=50000, costStatus="KNOWN")
    result = evaluate_candidate_costs(request, plan, dataset)
    # The estimate counts toward the total, but only as an estimate: it is never
    # reported as a known (verified) cost.
    assert result["breakdown"]["dining"] == 100000
    assert result["estimated"] is False
    meal = next(e for e in result["costEvidence"] if e["activityId"] == activity["activityId"])
    assert meal["knownGroupAmountVnd"] == 100000 and "estimatedGroupAmountVnd" not in meal
    assert result["total_cost"] is None
    # The demo projection no longer repeats a meal the estimate already covers.
    assert all(i.get("activityId") != activity["activityId"] for i in result["projection"]["items"])


def test_other_destinations_do_not_receive_hue_hotel():
    request, plan, dataset, cost = projection_case()
    dataset["demoCostPolicy"] = {"status": "ESTIMATED"}
    plan["destinationId"] = "NT"
    assert project_hue_costs(request, plan, dataset, cost) is None


def test_canonical_dataset_evaluate_api_returns_lodging_projection(monkeypatch):
    import json
    from pathlib import Path
    from fastapi.testclient import TestClient
    from app.main import app

    fixture = json.loads((Path(__file__).parent / "fixtures/acceptance/hue_scenarios.json").read_text(encoding="utf-8"))
    body = deepcopy(next(s for s in fixture["scenarios"] if s["id"] == "S03_valid_3day_evaluate")["body"])
    dataset = load_dataset()
    places = {p["id"]: p for key in ("attractions", "dining") for p in dataset[key]}
    for day in body["plan"]["days"]:
        for activity in day["activities"]:
            place = places[activity["placeId"]]
            price = (planning_price(place, dining=True) if activity["type"] == "dining"
                     else place.get("priceVnd"))
            activity.update(
                estimatedCostVnd=price,
                costStatus=price_evidence_status(place, dining=activity["type"] == "dining"),
            )
    response = TestClient(app).post("/itineraries/evaluate", json=body)
    assert response.status_code == 200, response.json()
    projection = response.json()["components"]["cost"]["projection"]
    hotel = next(i for i in projection["items"] if i["category"] == "accommodation")
    assert hotel["nights"] == 2
    assert hotel["amountVnd"] == 2380952
    assert response.json()["status"] != "FEASIBLE"


def test_selected_hotel_overrides_default():
    request, plan, dataset, cost = projection_case()
    dataset["demoCostPolicy"] = {"status": "ESTIMATED"}

    dataset["hotels"] = [
        {
            "id": "HOTEL_DEFAULT",
            "destinationId": "H",
            "demoDefault": True,
            "capacityAdults": 2,
            "pricePerRoomNightVnd": 1000000,
            "name": "Default Hotel",
            "roomType": "Double",
            "priceStatus": "ESTIMATED",
            "currency": "VND",
            "sourceUrl": "https://example.org/default",
            "note": "from-price"
        },
        {
            "id": "HOTEL_SELECTED",
            "destinationId": "H",
            "demoDefault": False,
            "capacityAdults": 4,
            "pricePerRoomNightVnd": 1500000,
            "name": "Selected Hotel",
            "roomType": "Family",
            "priceStatus": "ESTIMATED",
            "currency": "VND",
            "sourceUrl": "https://example.org/selected",
            "note": "from-price"
        }
    ]

    plan["hotelId"] = "HOTEL_SELECTED"

    result = project_hue_costs(request, plan, dataset, cost)

    stays = [
        item for item in result["items"]
        if item["category"] == "accommodation"
    ]

    assert len(stays) == 1
    assert stays[0]["hotelId"] == "HOTEL_SELECTED"
    assert stays[0]["rooms"] == 1
    assert stays[0]["nights"] == 2
    assert stays[0]["amountVnd"] == 3000000
    assert stays[0]["status"] == "KNOWN"


def test_missing_hotel_does_not_use_default():
    request, plan, dataset, cost = projection_case()
    dataset["demoCostPolicy"] = {"status": "ESTIMATED"}

    dataset["hotels"] = [
        {
            "id": "HOTEL_DEFAULT",
            "destinationId": "H",
            "demoDefault": True,
            "capacityAdults": 2,
            "pricePerRoomNightVnd": 1000000,
            "name": "Default Hotel",
            "roomType": "Double",
            "priceStatus": "ESTIMATED",
            "currency": "VND",
            "sourceUrl": "https://example.org/default",
            "note": "from-price"
        }
    ]

    plan["hotelId"] = None
    result = project_hue_costs(request, plan, dataset, cost)

    assert not any(
        i["category"] == "accommodation"
        for i in result["items"]
    )
    assert "accommodation" in result["uncovered"]
