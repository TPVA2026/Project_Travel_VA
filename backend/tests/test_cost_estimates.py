"""Estimated dataset prices count toward the trip total, flagged as estimates."""

from copy import deepcopy

from app.algorithms.cost_estimates import (MUSEUM_TICKET_VND, estimated_accommodation,
                                           estimated_place_cost, estimated_transport,
                                           meal_allowance)
from app.algorithms.cost_validator import evaluate_candidate_costs
from app.algorithms.feasibility import evaluate_feasibility
from app.services.data_service import load_dataset

SOURCED = {"priceStatus": "ESTIMATED", "priceSourceType": "assistant_estimate",
           "priceBasis": "Typical ticket."}


def test_sourced_estimate_counts_per_person():
    place = {"priceVnd": 50000, "priceScope": "perPerson", **SOURCED}
    assert estimated_place_cost(place, 3) == (150000, "Typical ticket.")


def test_estimate_without_a_source_is_never_used():
    place = {"priceVnd": 50000, "priceScope": "perPerson", "priceStatus": "ESTIMATED"}
    assert estimated_place_cost(place, 2) is None


def test_price_range_uses_its_midpoint():
    place = {"priceVnd": None, "priceRangeVnd": {"min": 100000, "max": 150000, "scope": "perPerson"},
             "sourceUrl": "https://example.test", "priceStatus": "ESTIMATED"}
    assert estimated_place_cost(place, 2)[0] == 250000


def test_imported_places_follow_their_kind():
    temple = {"priceVnd": None, "kinds": "religion,buddhist_temples,interesting_places"}
    museum = {"priceVnd": None, "kinds": "museums,cultural"}
    theme_park = {"priceVnd": None, "kinds": "amusements,amusement_parks"}
    assert estimated_place_cost(temple, 2)[0] == 0
    assert estimated_place_cost(museum, 2)[0] == 2 * MUSEUM_TICKET_VND
    assert estimated_place_cost(theme_park, 2) is None
    assert estimated_place_cost({"priceVnd": None}, 2) is None


def test_transport_is_a_round_trip_on_the_cheapest_matching_fare():
    dataset = load_dataset("H")
    request = {"departureLocation": "Hà Nội", "durationDays": 3, "travelers": {"count": 2},
               "preferences": {"transportation": ["flight"]}}
    item = estimated_transport(request, {"destinationId": "H"}, dataset)
    assert item["referenceId"] == "TRANSPORT_H_03"
    assert item["amountVnd"] == 949781 * 2 * 2
    request["preferences"] = {}
    assert estimated_transport(request, {"destinationId": "H"}, dataset)["referenceId"] == "TRANSPORT_H_01"


def test_transport_is_free_when_the_trip_starts_in_the_destination():
    dataset = load_dataset("H")
    request = {"departureLocation": "Huế", "durationDays": 2, "travelers": {"count": 2}}
    assert estimated_transport(request, {"destinationId": "H"}, dataset)["amountVnd"] == 0


def test_transport_without_a_fare_stays_missing():
    dataset = load_dataset("H")
    request = {"departureLocation": "Cà Mau", "durationDays": 2, "travelers": {"count": 2}}
    assert estimated_transport(request, {"destinationId": "H"}, dataset) is None


def test_accommodation_counts_rooms_and_nights():
    dataset = {"hotels": [{"id": "h1", "pricePerRoomNightVnd": 500000, "capacityAdults": 2, **SOURCED}]}
    request = {"durationDays": 3, "travelers": {"count": 3}}
    item = estimated_accommodation(request, {"hotelId": "h1"}, dataset)
    assert (item["rooms"], item["nights"], item["amountVnd"]) == (2, 2, 2000000)
    assert estimated_accommodation(request, {"hotelId": None}, dataset) is None


def test_meal_allowance_uses_the_dataset_median_or_a_default():
    request = {"durationDays": 2, "travelers": {"count": 2}}
    dining = [{"avgPricePerPersonVnd": p, "priceStatus": "ESTIMATED"} for p in (40000, 60000, 90000)]
    assert meal_allowance(request, {"dining": dining})["amountVnd"] == 60000 * 4 * 2
    assert meal_allowance(request, {"dining": []})["unitPriceVnd"] == 80000


def lam_dong_case(budget):
    dataset = load_dataset("VN_68")
    hotel = next(h for h in dataset["hotels"] if h.get("pricePerRoomNightVnd"))
    places = [a for a in dataset["attractions"]
              if a.get("priceStatus") == "ESTIMATED" and a.get("priceVnd") is not None][:2]
    request = {"travelPeriod": {"startDate": "2026-12-20", "endDate": "2026-12-21"}, "durationDays": 2,
               "departureLocation": "Hồ Chí Minh", "travelers": {"count": 2},
               "budget": {"amount": budget, "currency": "VND", "scope": "group"},
               "preferences": {"destination": "Lâm Đồng", "transportation": ["bus"]}}
    plan = {"planId": "ld", "title": "Da Lat", "destinationId": "VN_68", "hotelId": hotel["id"],
            "missingData": [], "assumptions": [],
            "days": [{"dayNumber": n + 1, "date": f"2026-12-{20 + n}", "travelLegs": [], "activities": [
                {"activityId": f"a{n}", "placeId": place["id"], "type": "sightseeing",
                 "startTime": "09:00", "endTime": "10:00", "estimatedCostVnd": None,
                 "costStatus": "NO_DATA", "reason": "Visit"}]} for n, place in enumerate(places)]}
    return request, plan, dataset, hotel, places


def test_lam_dong_plan_is_feasible_on_estimates():
    request, plan, dataset, hotel, places = lam_dong_case(10000000)
    before = deepcopy((request, plan))
    result = evaluate_candidate_costs(request, plan, dataset)
    assert result["status"] == "FEASIBLE" and result["estimated"] is True
    expected = (249000 * 2 * 2 + hotel["pricePerRoomNightVnd"] * 1
                + sum(p["priceVnd"] * 2 for p in places) + 80000 * 4 * 2)
    assert result["total_cost"] == expected
    assert {i["category"] for i in result["estimatedItems"]} == {"transport", "accommodation",
                                                                 "activities", "dining"}
    assert all(e["knownGroupAmountVnd"] is None for e in result["costEvidence"])
    assert (request, plan) == before


def test_estimates_over_budget_make_the_plan_infeasible():
    request, plan, dataset, *_ = lam_dong_case(300000)
    result = evaluate_feasibility(request, plan, dataset)
    budget = next(c for c in result["checks"] if c["code"] == "BUDGET")
    assert budget["status"] == "INFEASIBLE" and budget["estimated"] is True
    assert "estimated" in budget["userMessage"]
    assert any(note["code"] == "ESTIMATED_COSTS" for note in result["notes"])
