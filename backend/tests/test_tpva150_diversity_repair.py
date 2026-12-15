"""Regression tests for preserving diversity without relaxing M3/M4 checks."""
from copy import deepcopy
from unittest.mock import patch

from app.algorithms.diversity import too_similar_to_any
from app.services.ai.diversity_repair import diversify_candidate


def plan(ids, *, theme="Culture"):
    return {
        "planId": "p1",
        "theme": theme,
        "differenceSummary": "Original places.",
        "title": "Itinerary",
        "destinationId": "D",
        "hotelId": None,
        "missingData": [],
        "assumptions": [],
        "days": [{
            "dayNumber": 1, "date": "2027-01-01", "travelLegs": [],
            "activities": [
                {
                    "activityId": f"d1-a{i+1}", "placeId": pid,
                    "type": "sightseeing",
                    "startTime": f"{8+i:02d}:00", "endTime": f"{8+i:02d}:40",
                    "reason": "Supported sightseeing.",
                    "estimatedCostVnd": None, "costStatus": "NO_DATA",
                }
                for i, pid in enumerate(ids)
            ],
        }],
    }


def hydrate_like(raw, _context, _start_date):
    rebuilt = deepcopy(raw)
    for day_index, day in enumerate(rebuilt["days"]):
        day["dayNumber"] = day_index + 1
        day["date"] = "2027-01-01"
        for i, activity in enumerate(day["activities"]):
            activity["type"] = "sightseeing"
            activity["activityId"] = f"d1-a{i+1}"
    return rebuilt


def test_diversify_uses_verified_alternative_and_preserves_original():
    original = plan(["A", "B", "C", "D"], theme="Shared Theme")
    earlier = plan(["A", "B", "C", "D"], theme="Shared Theme")
    before = deepcopy(original)
    request = {"travelPeriod": {"startDate": "2027-01-01"}}
    context = {
        "attractions": [
            {"id": pid, "name": pid, "openingHours": "07:00 - 20:00"}
            for pid in ["A", "B", "C", "D", "E", "F", "G"]
        ],
        "dining": [],
    }

    with (
        patch("app.services.ai.diversity_repair.prepare_generation_context",
              return_value=context),
        patch("app.services.ai.diversity_repair.hydrate_plan",
              side_effect=hydrate_like),
        patch("app.services.ai.diversity_repair.check_grounding", return_value=[]),
        patch("app.services.ai.diversity_repair.check_daily_places", return_value=[]),
        patch("app.services.ai.diversity_repair.check_daily_dining", return_value=[]),
        patch("app.services.ai.diversity_repair.check_accommodation", return_value=[]),
        patch("app.services.ai.diversity_repair.check_transfer_gaps", return_value=[]),
        patch("app.services.ai.diversity_repair.evaluate_plan",
              return_value={"status": "FEASIBLE"}),
    ):
        result = diversify_candidate(request, original, [earlier], {}, limit=300)

    assert result is not None
    assert not too_similar_to_any(result, [earlier])
    assert result["theme"] != earlier["theme"]
    assert original == before


def test_diversify_rejects_when_m4_fails():
    original = plan(["A", "B", "C", "D"])
    request = {"travelPeriod": {"startDate": "2027-01-01"}}
    context = {
        "attractions": [{"id": p, "name": p} for p in "ABCDEFGH"],
        "dining": [],
    }

    with (
        patch("app.services.ai.diversity_repair.prepare_generation_context",
              return_value=context),
        patch("app.services.ai.diversity_repair.hydrate_plan",
              side_effect=hydrate_like),
        patch("app.services.ai.diversity_repair.check_grounding", return_value=[]),
        patch("app.services.ai.diversity_repair.check_daily_places", return_value=[]),
        patch("app.services.ai.diversity_repair.check_daily_dining", return_value=[]),
        patch("app.services.ai.diversity_repair.check_accommodation", return_value=[]),
        patch("app.services.ai.diversity_repair.check_transfer_gaps", return_value=[]),
        patch("app.services.ai.diversity_repair.evaluate_plan",
              return_value={"status": "INFEASIBLE"}),
    ):
        assert diversify_candidate(request, original, [original], {}, limit=300) is None
