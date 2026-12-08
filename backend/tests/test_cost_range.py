"""M4-7: cost range {min, max}; free (0) is not the same as unknown (null)."""

import pytest

from app.algorithms.cost_range import item_range, trip_range
from app.algorithms.cost_validator import evaluate_candidate_costs


@pytest.mark.parametrize("kwargs, expected", [
    ({"verified": 300}, (300, 300, "KNOWN")),
    ({"verified": 0}, (0, 0, "FREE")),
    ({"dataset_price": 0}, (0, 0, "FREE")),  # e.g. Dong Ba Market, priceVnd 0
    ({"price_range": (60, 140)}, (60, 140, "RANGE")),
    ({"price_range": (60, None)}, (60, None, "RANGE")),
    ({"price_range": (140, 60), "dataset_price": 100}, (100, 100, "ESTIMATED")),
    ({"estimate": 250, "dataset_price": 100}, (250, 250, "ESTIMATED")),
    ({"dataset_price": 100}, (100, 100, "ESTIMATED")),
    ({}, (None, None, "UNKNOWN")),
    ({"verified": True}, (None, None, "UNKNOWN")),
])
def test_item_range_picks_strongest_evidence(kwargs, expected):
    result = item_range(**kwargs)
    assert (result["min"], result["max"], result["priceStatus"]) == expected


def test_trip_range_keeps_free_and_unknown_apart():
    items = [
        {"name": "ticket", **item_range(verified=200)},
        {"name": "market", **item_range(dataset_price=0)},
        {"name": "lunch", **item_range(price_range=(60, 140))},
        {"name": "transport", **item_range()},
    ]
    result = trip_range(items)
    assert result["min"] == 260
    assert result["max"] is None  # Unknown transport: no ceiling is invented.
    assert result["complete"] is False
    assert result["free"] == ["market"]
    assert result["unknown"] == ["transport"]


def test_trip_range_with_every_price_known_has_a_max():
    items = [{"name": "a", **item_range(verified=200)}, {"name": "b", **item_range(price_range=(60, 140))}]
    result = trip_range(items)
    assert (result["min"], result["max"], result["complete"]) == (260, 340, True)


def test_cost_evaluation_reports_range(m4_case):
    request, plan, dataset, supplemental = m4_case
    result = evaluate_candidate_costs(request, plan, dataset, supplemental)
    cost_range = result["costRange"]
    # transport 100 + accommodation 0 + 2 x 100 + 2 x 50 (verified group totals).
    assert (cost_range["min"], cost_range["max"], cost_range["complete"]) == (400, 400, True)
    assert cost_range["free"] == ["accommodation"]
    assert cost_range["unknown"] == []


def test_free_place_is_free_but_missing_price_is_unknown(m4_case):
    request, plan, dataset, _ = m4_case
    dataset["attractions"][0].update(priceVnd=0, unverifiedFields=["priceVnd"])
    dataset["dining"][0]["avgPricePerPersonVnd"] = None
    plan["days"][0]["activities"][0]["estimatedCostVnd"] = 0

    result = evaluate_candidate_costs(request, plan, dataset, {})
    items = {item["name"]: item for item in result["costRange"]["items"]}

    # The budget verdict still treats the unverified 0 as missing...
    assert "a1" in result["missing_costs"]
    # ...but the range shows the place as free and the meal as unknown.
    assert items["a1"] == {"name": "a1", "category": "activities", "min": 0, "max": 0, "priceStatus": "FREE"}
    assert items["a2"]["priceStatus"] == "UNKNOWN" and items["a2"]["min"] is None
    assert result["costRange"]["free"] == ["a1"]
    # Departure is the destination itself, so transport is an estimated 0.
    assert items["transport"]["priceStatus"] == "ESTIMATED" and items["transport"]["max"] == 0
    assert result["costRange"]["unknown"] == ["accommodation", "a2"]
    assert result["costRange"]["max"] is None


def test_price_range_scales_per_person(m4_case):
    request, plan, dataset, supplemental = m4_case
    dataset["dining"][0].update(avgPricePerPersonVnd=None, priceRangeVnd={
        "min": 30, "max": 70, "scope": "perPerson", "source": "https://example.test/menu"})
    plan["days"][0]["activities"][1]["costStatus"] = "NO_DATA"
    plan["days"][0]["activities"][1]["estimatedCostVnd"] = None

    result = evaluate_candidate_costs(request, plan, dataset, supplemental)
    items = {item["name"]: item for item in result["costRange"]["items"]}

    assert (items["a2"]["min"], items["a2"]["max"], items["a2"]["priceStatus"]) == (60, 140, "RANGE")
    assert (result["costRange"]["min"], result["costRange"]["max"]) == (360, 440)
