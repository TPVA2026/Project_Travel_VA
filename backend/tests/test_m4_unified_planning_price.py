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
