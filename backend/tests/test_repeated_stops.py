"""M4-13: repeated stops. Consecutive A -> A is INFEASIBLE; coming back later is only a warning."""

from copy import deepcopy

from app.algorithms.feasibility import evaluate_feasibility
from app.algorithms.schedule_validator import validate_schedule


def _codes(result, status=None):
    return [c["code"] for c in result["checks"] if status is None or c["status"] == status]


def _with_activities(m4_case, activities, legs=()):
    request, plan, dataset, _ = deepcopy(m4_case)
    plan["days"][0]["activities"] = activities
    plan["days"][0]["travelLegs"] = list(legs)
    return request, plan, dataset


def _act(activity_id, place_id, kind, start, end):
    return {"activityId": activity_id, "placeId": place_id, "type": kind,
            "startTime": start, "endTime": end, "estimatedCostVnd": 0,
            "costStatus": "KNOWN", "reason": "Visit"}


def test_consecutive_same_place_is_infeasible_with_fix(m4_case):
    request, plan, dataset = _with_activities(m4_case, [
        _act("a1", "s1", "sightseeing", "08:00", "09:00"),
        _act("a2", "s1", "sightseeing", "09:30", "10:30"),
    ], [{"fromPlaceId": "s1", "toPlaceId": "s1", "durationMin": None, "distanceKm": None}])
    result = validate_schedule(request, plan, dataset)
    assert result["status"] == "INFEASIBLE"
    check = next(c for c in result["checks"] if c["code"] == "REPEATED_STOP")
    assert check["path"] == "days.0.activities.1"
    assert "twice in a row" in check["userMessage"]
    assert "Remove one visit" in check["fixSuggestion"]
    # The consecutive repeat is already an error, so it is not warned again.
    assert result["warnings"] == []


def test_same_id_but_different_type_is_not_a_repeat(m4_case):
    request, plan, dataset = _with_activities(m4_case, [
        _act("a1", "s1", "sightseeing", "08:00", "09:00"),
        _act("a2", "s1", "dining", "09:30", "10:30"),
    ])
    result = validate_schedule(request, plan, dataset)
    assert "REPEATED_STOP" not in _codes(result)


def test_returning_later_is_only_a_warning(m4_case):
    request, plan, dataset = deepcopy(m4_case)[:3]
    dataset["travel_matrix"].append({"from": "r1", "to": "s1", "durationMin": 20, "distanceKm": 5})
    plan["days"][0]["activities"].append(_act("a3", "s1", "sightseeing", "11:00", "12:00"))
    plan["days"][0]["travelLegs"].append(
        {"fromPlaceId": "r1", "toPlaceId": "s1", "durationMin": 20, "distanceKm": 5})
    result = validate_schedule(request, plan, dataset)
    assert "REPEATED_STOP" not in _codes(result)
    assert result["status"] == "FEASIBLE"
    assert result["warnings"] == [{
        "code": "REPEATED_PLACE", "type": "sightseeing", "placeId": "s1", "visits": 2,
        "activityIds": ["a1", "a3"], "userMessage": "s1 appears 2 times in this plan.",
    }]


def test_evaluate_feasibility_surfaces_warnings(m4_case):
    request, plan, dataset, costs = m4_case
    result = evaluate_feasibility(request, plan, dataset, costs)
    assert result["warnings"] == []
