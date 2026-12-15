"""Unified M4 price contract agreed 2026-12-15.

These regression tests explicitly distinguish representative amount from the
published upper bound. Legacy source-status labels are not a budget gate.
"""
from app.algorithms.cost_validator import _verified_activity_cost, _dataset_group_price, validate_cost_budget
from app.algorithms.cost_range import item_range
from app.services.price_evidence import price_evidence_status


def test_legacy_estimated_label_does_not_hide_a_dataset_price():
    place = {"priceType": "RANGE", "priceRangeVnd": {"min": 30000, "max": 70000},
             "priceScope": "perPerson", "priceStatus": "ESTIMATED"}
    activity = {"type": "sightseeing", "estimatedCostVnd": 50000, "costStatus": "KNOWN"}
    assert price_evidence_status(place, dining=False) == "KNOWN"
    assert _verified_activity_cost(activity, place, 2) == 100000
    assert _dataset_group_price(place, 2) == 100000


def test_range_keeps_published_upper_bound_for_warning():
    result = item_range(verified=100000, dataset_price=100000,
                        price_range=(60000, 140000))
    assert result["min"] == 60000
    assert result["max"] == 140000
    assert result["priceStatus"] == "RANGE"


def test_missing_price_remains_unknown_not_free():
    place = {"priceType": "RANGE", "priceRangeVnd": {"min": None, "max": None},
             "priceScope": "group"}
    assert price_evidence_status(place, dining=False) == "NO_DATA"
    assert _dataset_group_price(place, 2) is None


def test_budget_uses_midpoint_not_maximum():
    budget = validate_cost_budget({"budget": 105000}, {"costs": {
        "transport": 0, "accommodation": 0, "dining": 0,
        "activities": [{"name": "a1", "amount": 100000}],
    }})
    assert budget["status"] == "FEASIBLE"
    assert budget["total_cost"] == 100000


def test_m4_uses_dataset_price_when_ai_cost_is_missing():
    place = {"priceVnd": 40000, "priceScope": "group", "priceStatus": "ESTIMATED"}
    activity = {"type": "sightseeing", "estimatedCostVnd": None, "costStatus": "NO_DATA"}
    assert _verified_activity_cost(activity, place, 3) == 40000


def test_m4_does_not_accept_conflicting_ai_price():
    place = {"priceVnd": 40000, "priceScope": "group"}
    activity = {"type": "sightseeing", "estimatedCostVnd": 50000, "costStatus": "KNOWN"}
    assert _verified_activity_cost(activity, place, 3) is None


def test_upper_range_warns_without_downgrading_feasibility(m4_case):
    from app.algorithms.cost_validator import evaluate_candidate_costs

    request, plan, dataset, supplemental = m4_case
    place = dataset["attractions"][0]
    place["priceType"] = "RANGE"
    place["priceRangeVnd"] = {"min": 80, "max": 180, "scope": "perPerson"}
    plan["days"][0]["activities"][0]["estimatedCostVnd"] = 130
    result = evaluate_candidate_costs(request, plan, dataset, supplemental)
    assert result["status"] == "FEASIBLE"
    assert result["total_cost"] == 460
    assert result["costRange"]["max"] == 560
    assert result["budgetWarning"] is not None


def test_hotel_range_uses_midpoint_per_room_night():
    from app.algorithms.cost_estimates import estimated_accommodation

    dataset = {"hotels": [{
        "id": "H1", "priceType": "RANGE",
        "priceRangeVnd": {"min": 100000, "max": 300000},
        "capacityAdults": 2, "priceScope": "group",
    }]}
    request = {"durationDays": 3, "travelers": {"count": 3}}
    item = estimated_accommodation(request, {"hotelId": "H1"}, dataset)
    assert item["unitPriceVnd"] == 200000
    assert item["amountVnd"] == 800000
    assert item["estimated"] is False


def test_transport_range_uses_midpoint_per_person():
    from app.algorithms.cost_estimates import estimated_transport

    dataset = {"transport": [{
        "id": "T1", "from": "Ha Noi", "destinationId": "D",
        "kindOfTransport": "bus", "priceScope": "perPerson",
        "priceType": "RANGE",
        "priceRangeVnd": {"min": 100000, "max": 300000},
    }]}
    request = {"departureLocation": "Ha Noi", "travelers": {"count": 2}}
    item = estimated_transport(request, {"destinationId": "D"}, dataset)
    assert item["amountVnd"] == 800000  # 200k x 2 people x return trip
    assert item["estimated"] is False
