"""Dataset prices count toward the trip total; ESTIMATED ones are flagged, none are guessed."""

from copy import deepcopy

from app.algorithms.cost_estimates import (estimated_accommodation, estimated_place_cost,
                                           estimated_transport)
from app.algorithms.cost_validator import evaluate_candidate_costs
from app.algorithms.feasibility import evaluate_feasibility
from app.services.ai.planning_price import planning_price
from app.services.data_service import load_dataset

SOURCED = {"priceStatus": "ESTIMATED", "priceSourceType": "assistant_estimate",
           "priceBasis": "Typical ticket."}


def test_sourced_estimate_counts_per_person():
    place = {"priceVnd": 50000, "priceScope": "perPerson", **SOURCED}
    assert estimated_place_cost(place, 3) is None
    assert planning_price(place) == 50000


def test_estimate_without_a_source_is_never_used():
    place = {"priceVnd": 50000, "priceScope": "perPerson", "priceStatus": "ESTIMATED"}
    assert estimated_place_cost(place, 2) is None


def test_a_price_range_alone_is_not_turned_into_a_price():
    place = {"priceVnd": None, "priceRangeVnd": {"min": 100000, "max": 150000, "scope": "perPerson"},
             "sourceUrl": "https://example.test", "priceStatus": "ESTIMATED"}
    assert estimated_place_cost(place, 2) is None
    assert planning_price(place) == 125000


def test_unpriced_places_are_never_guessed_from_their_kind():
    assert estimated_place_cost({"priceVnd": None, "kinds": "religion,buddhist_temples"}, 2) is None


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


def test_known_hotel_price_counts_as_a_normal_price():
    dataset = {"hotels": [{"id": "h1", "pricePerRoomNightVnd": 500000, "capacityAdults": 2,
                           "priceStatus": "KNOWN"}]}
    item = estimated_accommodation({"durationDays": 2, "travelers": {"count": 2}}, {"hotelId": "h1"}, dataset)
    assert item["amountVnd"] == 500000 and item["estimated"] is False


def test_free_hotel_counts_as_zero_not_missing():
    dataset = {"hotels": [{"id": "h1", "pricePerRoomNightVnd": 0, "capacityAdults": 2,
                           "priceStatus": "KNOWN"}]}
    item = estimated_accommodation({"durationDays": 2, "travelers": {"count": 2}}, {"hotelId": "h1"}, dataset)
    assert item["amountVnd"] == 0 and item["estimated"] is False


def test_hotel_without_a_price_stays_missing():
    dataset = {"hotels": [{"id": "h1", "pricePerRoomNightVnd": None, "priceStatus": "KNOWN"}]}
    assert estimated_accommodation({"durationDays": 2, "travelers": {"count": 2}},
                                   {"hotelId": "h1"}, dataset) is None


def test_free_fare_counts_as_zero_not_missing():
    dataset = {"transport": [{"id": "t1", "from": "Hà Nội", "to": "Huế", "destinationId": "H",
                              "price": 0, "priceScope": "perPerson", "priceStatus": "KNOWN",
                              "kindOfTransport": "bus"}]}
    request = {"departureLocation": "Hà Nội", "durationDays": 2, "travelers": {"count": 2}}
    item = estimated_transport(request, {"destinationId": "H"}, dataset)
    assert item["referenceId"] == "t1" and item["amountVnd"] == 0


def lam_dong_case(budget):
    dataset = load_dataset("VN_68")
    hotel = next(h for h in dataset["hotels"] if h.get("pricePerRoomNightVnd"))
    places = [a for a in dataset["attractions"] if not a["id"].startswith("OTM_")][:2]
    lunch = dataset["dining"][0]
    request = {"travelPeriod": {"startDate": "2026-12-20", "endDate": "2026-12-21"}, "durationDays": 2,
               "departureLocation": "Hồ Chí Minh", "travelers": {"count": 2},
               "budget": {"amount": budget, "currency": "VND", "scope": "group"},
               "preferences": {"destination": "Lâm Đồng", "transportation": ["bus"]}}
    plan = {"planId": "ld", "title": "Da Lat", "destinationId": "VN_68", "hotelId": hotel["id"],
            "missingData": [], "assumptions": [],
            "days": [{"dayNumber": n + 1, "date": f"2026-12-{20 + n}", "travelLegs": [], "activities": [
                {"activityId": f"a{n}", "placeId": place["id"], "type": "sightseeing",
                 "startTime": "09:00", "endTime": "10:00", "estimatedCostVnd": place["priceVnd"],
                 "costStatus": "KNOWN", "reason": "Visit"},
                {"activityId": f"m{n}", "placeId": lunch["id"], "type": "dining",
                 "startTime": "11:30", "endTime": "12:30", "estimatedCostVnd": planning_price(lunch, dining=True),
                 "costStatus": "KNOWN", "reason": "Lunch"}]} for n, place in enumerate(places)]}
    return request, plan, dataset, hotel, places


def test_lam_dong_plan_is_feasible_on_dataset_prices():
    request, plan, dataset, hotel, places = lam_dong_case(10000000)
    lunch = dataset["dining"][0]
    before = deepcopy((request, plan))
    result = evaluate_candidate_costs(request, plan, dataset)
    assert result["status"] == "FEASIBLE" and result["estimated"] is False
    assert result["estimatedItems"] == []
    # Cheapest bus fare from Ho Chi Minh City in the dataset, both ways for 2 people.
    bus = min(r["price"] for r in dataset["transport"]
              if r["fromDestinationId"] == "HCM" and r["kindOfTransport"] == "bus")
    expected = (bus * 2 * 2 + hotel["pricePerRoomNightVnd"] * 1
                + sum(p["priceVnd"] * 2 for p in places) + planning_price(lunch, dining=True) * 2 * 2)
    assert result["total_cost"] == expected
    assert {i["category"] for i in result["pricedItems"]} == {"transport", "accommodation"}
    assert (request, plan) == before


def test_plan_without_meals_still_misses_the_dining_cost():
    request, plan, dataset, *_ = lam_dong_case(10000000)
    for day in plan["days"]:
        day["activities"] = [a for a in day["activities"] if a["type"] != "dining"]
    result = evaluate_candidate_costs(request, plan, dataset)
    assert result["status"] == "UNVERIFIED" and result["missing_costs"] == ["dining"]


def test_total_is_marked_as_a_minimum_estimate():
    """TPVA-95: cheapest fare + "from" room price + no local transport = lower bound."""
    request, plan, dataset, *_ = lam_dong_case(10000000)
    result = evaluate_candidate_costs(request, plan, dataset)
    assert result["minimumEstimate"] is True
    assert [r["code"] for r in result["minimumEstimateReasons"]] == [
        "CHEAPEST_FARE", "ROOM_PRICE_FROM", "LOCAL_TRANSPORT_NOT_INCLUDED"]
    assert all(r["message"] for r in result["minimumEstimateReasons"])


def test_local_transport_is_listed_as_not_counted_not_as_zero():
    request, plan, dataset, *_ = lam_dong_case(10000000)
    result = evaluate_candidate_costs(request, plan, dataset)
    assert result["uncountedCosts"] == [{
        "category": "localTransport", "name": "Local transport in the destination",
        "amountVnd": None,
        "reason": "No taxi or ride-hailing prices in the dataset; this cost is not in the total."}]
    # Informational only: it does not make a fully priced plan UNVERIFIED.
    assert result["status"] == "FEASIBLE" and "localTransport" not in result["missing_costs"]


def test_supplied_quotes_are_not_called_cheapest_fare_or_from_price():
    request, plan, dataset, *_ = lam_dong_case(10000000)
    result = evaluate_candidate_costs(request, plan, dataset,
                                      {"transport": 1000000, "accommodation": 800000})
    assert [r["code"] for r in result["minimumEstimateReasons"]] == ["LOCAL_TRANSPORT_NOT_INCLUDED"]


def test_costs_over_budget_make_the_plan_infeasible():
    request, plan, dataset, *_ = lam_dong_case(300000)
    result = evaluate_feasibility(request, plan, dataset)
    budget = next(c for c in result["checks"] if c["code"] == "BUDGET")
    assert budget["status"] == "INFEASIBLE"
