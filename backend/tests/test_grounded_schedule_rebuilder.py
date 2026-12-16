"""Regression tests for fast, grounded day reconstruction.

These synthetic catalog records are test fixtures, not production fallback plans.
"""
from copy import deepcopy

from app.services.ai.itinerary_generator import (
    try_grounded_rebuild, check_daily_places, check_daily_dining,
    check_grounding, check_transfer_gaps, validate_schema,
)
from app.services.ai.schedule_rebuilder import rebuild_candidate


def catalog():
    attractions = [
        {"id": f"A{i}", "destinationId": "D", "name": f"Attraction {i}",
         "durationMin": 60, "openingHours": "08:00 - 20:00",
         "priceVnd": None, "latitude": 10.000 + i * 0.001,
         "longitude": 105.000}
        for i in range(7)
    ]
    dining = [
        {"id": "BREAKFAST_ONLY", "destinationId": "D", "name": "Morning food",
         "durationMin": 45, "openingHours": "06:00 - 13:00",
         "avgPricePerPersonVnd": None, "latitude": 10.001,
         "longitude": 105.002},
        {"id": "LUNCH", "destinationId": "D", "name": "Lunch",
         "durationMin": 45, "openingHours": "11:00 - 14:00",
         "avgPricePerPersonVnd": None, "latitude": 10.002,
         "longitude": 105.002},
        {"id": "DINNER", "destinationId": "D", "name": "Dinner",
         "durationMin": 45, "openingHours": "17:00 - 21:00",
         "avgPricePerPersonVnd": None, "latitude": 10.003,
         "longitude": 105.002},
    ]
    return {
        "destinations": [{"id": "D", "name": "Synthetic destination"}],
        "attractions": attractions, "dining": dining,
        "travel_matrix": [],
    }


def broken_plan():
    return {
        "planId": "p1", "title": "Proposed trip",
        "destinationId": "D", "theme": "Nature",
        "differenceSummary": "A local route", "hotelId": None,
        "days": [{
            "dayNumber": 1, "date": "2026-12-16",
            "activities": [
                {"activityId": "d1-a1", "placeId": "A0",
                 "type": "sightseeing", "startTime": "09:00",
                 "endTime": "10:00", "estimatedCostVnd": None,
                 "costStatus": "NO_DATA", "reason": "Original idea."},
                {"activityId": "d1-a2", "placeId": "BREAKFAST_ONLY",
                 "type": "dining", "startTime": "18:00",
                 "endTime": "18:45", "estimatedCostVnd": None,
                 "costStatus": "NO_DATA", "reason": "Wrong dinner."},
            ],
            "travelLegs": [{"fromPlaceId": "A0",
                            "toPlaceId": "BREAKFAST_ONLY",
                            "durationMin": None, "distanceKm": None}],
        }],
        "missingData": [], "assumptions": [],
    }


def test_builder_recovers_underfilled_day_and_closed_dinner():
    data = catalog()
    plan = broken_plan()
    request = {"durationDays": 1, "travelPeriod": {"startDate": "2026-12-16"}}
    original = deepcopy(plan)
    fixed = try_grounded_rebuild(plan, request, data, data)

    assert fixed is not None
    assert plan == original
    assert validate_schema(fixed) == []
    assert check_grounding(fixed, data) == []
    assert check_transfer_gaps(fixed, data) == []
    assert check_daily_places(fixed) == []
    assert check_daily_dining(fixed) == []
    assert len(fixed["days"][0]["activities"]) == 6
    dinner = next(a for a in fixed["days"][0]["activities"] if a["placeId"] == "DINNER")
    assert dinner["startTime"] >= "17:00"
    assert all(a["startTime"] < a["endTime"] for a in fixed["days"][0]["activities"])
    assert all(l["durationMin"] is None for l in fixed["days"][0]["travelLegs"])
    assert all(a["costStatus"] == "NO_DATA" for a in fixed["days"][0]["activities"])


def test_builder_rejects_when_only_one_dining_venue_exists():
    data = catalog()
    data["dining"] = data["dining"][:1]
    result = rebuild_candidate(
        broken_plan(), {"durationDays": 1}, data, data
    )
    assert result is None


def test_builder_does_not_turn_168_minute_transfer_into_zero():
    data = catalog()
    # Two clusters, one with insufficient sightseeing choices.
    for index, attraction in enumerate(data["attractions"]):
        attraction["latitude"] = 10.0 if index < 3 else 12.0
    # Dining locations both near first cluster.
    for restaurant in data["dining"]:
        restaurant["latitude"] = 10.0
    result = try_grounded_rebuild(
        broken_plan(),
        {"durationDays": 1, "travelPeriod": {"startDate": "2026-12-16"}},
        data, data,
    )
    assert result is None


def test_builder_preserves_unknown_prices_and_does_not_invent_dates():
    data = catalog()
    candidate = broken_plan()
    candidate["days"][0]["date"] = "2026-12-17"
    assert try_grounded_rebuild(
        candidate,
        {"durationDays": 1, "travelPeriod": {"startDate": "2026-12-16"}},
        data, data,
    ) is None


def test_real_anggiang_catalog_can_rebuild_three_days():
    """No Gemini call; uses real An Giang places and genuine catalog hours."""
    from app.services.data_service import load_dataset
    from app.services.ai.context_builder import build_context

    request = {
        "durationDays": 3,
        "travelPeriod": {"startDate": "2026-12-16"},
        "preferences": {"destination": "VN_91"},
    }
    dataset = load_dataset(request=request)
    context = build_context(request, dataset, limit_places=False)
    assert len(context["attractions"]) >= 4
    assert len(context["dining"]) >= 2
    plan = broken_plan()
    plan["destinationId"] = "VN_91"
    plan["days"] = [
        {"dayNumber": i + 1, "date": f"2026-12-{16 + i:02d}",
         "activities": [], "travelLegs": []}
        for i in range(3)
    ]
    rebuilt = try_grounded_rebuild(plan, request, context, dataset)

    assert rebuilt is not None
    assert len(rebuilt["days"]) == 3
    assert check_daily_places(rebuilt) == []
    assert check_daily_dining(rebuilt) == []
    assert check_transfer_gaps(rebuilt, dataset) == []
    assert validate_schema(rebuilt) == []
    assert check_grounding(rebuilt, context) == []


def test_duplicate_plan_is_rebuilt_with_distinct_real_stops():
    from app.algorithms.diversity import too_similar_to_any

    data = catalog()
    # Enough real options to form a genuinely different candidate.
    for i in range(7, 24):
        data["attractions"].append({
            "id": f"A{i}", "destinationId": "D",
            "name": f"Attraction {i}", "durationMin": 60,
            "openingHours": "08:00 - 20:00",
            "priceVnd": None, "latitude": 10.001 + (i % 10) * .001,
            "longitude": 105.001,
        })
    previous = try_grounded_rebuild(
        broken_plan(),
        {"durationDays": 1, "travelPeriod": {"startDate": "2026-12-16"}},
        data, data,
    )
    assert previous is not None
    current = try_grounded_rebuild(
        previous,
        {"durationDays": 1, "travelPeriod": {"startDate": "2026-12-16"}},
        data, data,
        previous_plans=[previous], theme_hint="Different local sights",
        force=True,
    )

    assert current is not None
    assert not too_similar_to_any(current, [previous])
    assert check_grounding(current, data) == []
    assert check_daily_places(current) == []
    assert check_daily_dining(current) == []


def test_builder_obeys_hard_between_stop_distance_limit():
    data = catalog()
    result = rebuild_candidate(
        broken_plan(),
        {
            "durationDays": 1,
            "limits": {
                "appliesTo": "betweenActivities",
                "maxDistanceKm": 0.001,
            },
        },
        data, data,
    )
    assert result is None  # Do not silently relax user constraints.


def test_builder_honors_minimum_visit_duration():
    data = catalog()
    data["attractions"][0]["minVisitMinutes"] = 120
    result = rebuild_candidate(
        broken_plan(), {"durationDays": 1}, data, data
    )
    assert result is not None
    for activity in result["days"][0]["activities"]:
        if activity["placeId"] != "A0":
            continue
        from app.algorithms.feasibility import time_to_minutes
        assert (time_to_minutes(activity["endTime"]) -
                time_to_minutes(activity["startTime"])) >= 120
