import copy

import pytest
from pydantic import ValidationError

from app.services.ai.compact_plan import (
    CompactPlan,
    hydrate_plan,
)
from app.services.ai.itinerary_generator import (
    validate_schema,
    check_grounding,
)


def make_context():
    return {
        "destinations": [{"id": "DN"}],
        "attractions": [{
            "id": "A",
            "destinationId": "DN",
            "priceVnd": 50000,
            "openingHours": "24/7",
        }],
        "dining": [{
            "id": "B",
            "destinationId": "DN",
            "avgPricePerPersonVnd": 100000,
            "priceStatus": "ESTIMATED",
            "openingHours": "24/7",
        }],
        "travelMatrix": [],
    }


def make_compact():
    return {
        "title": "Culture and food",
        "theme": "Local culture",
        "differenceSummary": "Local experiences",
        "destinationId": "DN",
        "hotelId": None,
        "days": [{
            "activities": [
                {
                    "placeId": "A",
                    "startTime": "09:00",
                    "endTime": "10:00",
                    "reason": "Explore local culture",
                },
                {
                    "placeId": "B",
                    "startTime": "11:30",
                    "endTime": "12:30",
                    "reason": "Enjoy local food",
                },
            ]
        }],
        "missingData": [],
        "assumptions": [],
    }


def hydrate(raw=None, context=None):
    return hydrate_plan(
        make_compact() if raw is None else raw,
        make_context() if context is None else context,
        "2026-12-10",
    )


def test_hydrated_plan_matches_contract():
    result = hydrate()

    assert validate_schema(result) == []
    assert check_grounding(result, make_context()) == []


def test_activity_types_come_from_dataset():
    activities = hydrate()["days"][0]["activities"]

    assert activities[0]["type"] == "sightseeing"
    assert activities[1]["type"] == "dining"


def test_prices_come_from_dataset():
    activities = hydrate()["days"][0]["activities"]

    assert activities[0]["estimatedCostVnd"] == 50000
    assert activities[1]["estimatedCostVnd"] == 100000


def test_numeric_dataset_price_is_known_for_planning():
    activity = hydrate()["days"][0]["activities"][1]

    assert activity["costStatus"] == "KNOWN"


def test_unknown_price_stays_null():
    context = make_context()
    context["attractions"][0].pop("priceVnd")

    activity = hydrate(context=context)["days"][0]["activities"][0]

    assert activity["estimatedCostVnd"] is None
    assert activity["costStatus"] == "NO_DATA"


def test_unknown_place_is_rejected():
    raw = make_compact()
    raw["days"][0]["activities"][0]["placeId"] = "FAKE"

    with pytest.raises(ValueError):
        hydrate(raw)


def test_ai_cannot_inject_verified_status():
    raw = make_compact()
    raw["status"] = "FEASIBLE"

    with pytest.raises(ValidationError):
        CompactPlan.model_validate(raw)


def test_backend_generates_dates_and_unique_ids():
    raw = make_compact()
    raw["days"].append(copy.deepcopy(raw["days"][0]))

    result = hydrate(raw)

    assert result["days"][0]["date"] == "2026-12-10"
    assert result["days"][1]["date"] == "2026-12-11"

    ids = [
        a["activityId"]
        for day in result["days"]
        for a in day["activities"]
    ]

    assert len(ids) == len(set(ids))


def test_unknown_travel_values_remain_null():
    leg = hydrate()["days"][0]["travelLegs"][0]

    assert leg["durationMin"] is None
    assert leg["distanceKm"] is None


def test_hydration_does_not_mutate_inputs():
    raw = make_compact()
    context = make_context()

    original_raw = copy.deepcopy(raw)
    original_context = copy.deepcopy(context)

    hydrate(raw, context)

    assert raw == original_raw
    assert context == original_context
