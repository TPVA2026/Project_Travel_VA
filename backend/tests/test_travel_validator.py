"""Kiểm tra chặng có hướng, số đo từ dataset và ba phạm vi giới hạn."""

from copy import deepcopy

import pytest

from app.algorithms.travel_validator import validate_travel


def test_valid_travel_preserves_inputs(m4_case):
    before = deepcopy(m4_case)
    result = validate_travel(*m4_case[:3])
    assert result["status"] == "FEASIBLE"
    assert result["dailyTotals"][0]["durationMin"] == 20
    assert result["dailyTotals"][0]["distanceKm"] == 5
    assert m4_case == before


@pytest.mark.parametrize("case, expected", [
    ("missing_leg", "UNVERIFIED"), ("reverse", "INFEASIBLE"),
    ("duplicate", "INFEASIBLE"), ("duration", "INFEASIBLE"),
    ("distance", "INFEASIBLE"), ("no_reference", "UNVERIFIED"),
    ("reverse_reference", "UNVERIFIED"), ("duplicate_reference", "UNVERIFIED"),
    ("nested_matrix", "UNVERIFIED"), ("unverified_source", "UNVERIFIED"),
    ("unknown_duration", "UNVERIFIED"), ("unknown_distance", "UNVERIFIED"),
])
def test_travel_data_cases(m4_case, case, expected):
    request, plan, dataset, _ = m4_case
    legs = plan["days"][0]["travelLegs"]
    reference = dataset["travel_matrix"][0]
    if case == "missing_leg":
        legs.clear()
    elif case == "reverse":
        legs[0].update(fromPlaceId="r1", toPlaceId="s1")
    elif case == "duplicate":
        legs.append(deepcopy(legs[0]))
    elif case in ("duration", "distance"):
        legs[0]["durationMin" if case == "duration" else "distanceKm"] = 0
    elif case == "no_reference":
        dataset["travel_matrix"] = []
    elif case == "reverse_reference":
        reference.update({"from": "r1", "to": "s1"})
    elif case == "duplicate_reference":
        dataset["travel_matrix"].append(deepcopy(reference))
    elif case == "nested_matrix":
        dataset["travel_matrix"] = {"destinations": {"Hue": {"travel_matrix": []}}}
    elif case == "unverified_source":
        reference["source"] = "UNVERIFIED"
    else:
        reference["durationMin" if case == "unknown_duration" else "distanceKm"] = None
    assert validate_travel(request, plan, dataset)["status"] == expected


@pytest.mark.parametrize("scope", ["betweenActivities", "daily", "fromDeparture"])
@pytest.mark.parametrize("field, boundary", [("maxDistanceKm", 5), ("maxTravelTimeMinutes", 20)])
@pytest.mark.parametrize("offset, expected", [(0, "FEASIBLE"), (-1, "INFEASIBLE")])
def test_limit_boundaries(m4_case, scope, field, boundary, offset, expected):
    request, plan, dataset, _ = m4_case
    request["limits"] = {"appliesTo": scope, field: boundary + offset}
    if scope == "fromDeparture":
        dataset["travel_matrix"].append({"from": "Hue", "to": "HUE", "durationMin": 20, "distanceKm": 5})
    assert validate_travel(request, plan, dataset)["status"] == expected


def test_missing_departure_not_replaced_by_city_center_distance(m4_case):
    request, plan, dataset, _ = m4_case
    request["limits"] = {"appliesTo": "fromDeparture", "maxDistanceKm": 100}
    result = validate_travel(request, plan, dataset)
    assert result["status"] == "UNVERIFIED"
    assert any(item["path"] == "departureLocation" for item in result["reasons"])


def test_daily_known_subtotal_exceeding_limit_beats_unknown_leg(m4_case):
    request, plan, dataset, _ = m4_case
    request["limits"] = {"appliesTo": "daily", "maxDistanceKm": 4}
    day = plan["days"][0]
    last = deepcopy(day["activities"][-1])
    last.update(activityId="a3", placeId="s2", startTime="12:00", endTime="13:00")
    day["activities"].append(last)
    day["travelLegs"].append({"fromPlaceId": "r1", "toPlaceId": "s2", "durationMin": None, "distanceKm": None})
    result = validate_travel(request, plan, dataset)
    assert result["status"] == "INFEASIBLE"
    assert result["dailyTotals"][0]["distanceKm"] is None
    assert result["dailyTotals"][0]["known_distanceKm"] == 5


def test_invalid_reference_value_does_not_crash_limit_check(m4_case):
    request, plan, dataset, _ = m4_case
    request["limits"] = {"appliesTo": "betweenActivities", "maxDistanceKm": 10}
    dataset["travel_matrix"][0]["distanceKm"] = "5 km"
    assert validate_travel(request, plan, dataset)["status"] == "UNVERIFIED"


def _estimated_row(reference):
    reference.update(verificationStatus="estimated",
                      source="ESTIMATED: sample planning model, not a measured road route")


def test_estimated_leg_is_used_and_flagged(m4_case):
    """M4-1: estimated legs are checked like data and carry a user note."""
    request, plan, dataset, _ = m4_case
    _estimated_row(dataset["travel_matrix"][0])
    plan["days"][0]["travelLegs"][0].update(durationMin=None, distanceKm=None)

    result = validate_travel(request, plan, dataset)

    assert result["status"] == "FEASIBLE"
    assert result["estimated"] is True
    assert [note["code"] for note in result["notes"]] == ["ESTIMATED_TRAVEL"]
    assert any(c["code"] == "ESTIMATED_LEG" and c["estimated"] for c in result["checks"])
    assert result["dailyTotals"][0] == {
        "dayNumber": 1, "estimated": True, "durationMin": 20, "known_durationMin": 20,
        "distanceKm": 5, "known_distanceKm": 5,
    }


def test_estimated_leg_over_limit_is_infeasible_and_flagged(m4_case):
    request, plan, dataset, _ = m4_case
    _estimated_row(dataset["travel_matrix"][0])
    request["limits"] = {"appliesTo": "betweenActivities", "maxTravelTimeMinutes": 10}

    result = validate_travel(request, plan, dataset)

    assert result["status"] == "INFEASIBLE"
    limit = next(c for c in result["reasons"] if c["code"] == "TRAVEL_LIMIT")
    assert limit["estimated"] is True


@pytest.mark.parametrize("marker", [
    {"verificationStatus": "unverified"},
    {"status": "provisional estimated"},
    {"source": "ESTIMATED but needs review"},
])
def test_estimate_with_doubtful_markers_stays_unverified(m4_case, marker):
    request, plan, dataset, _ = m4_case
    reference = dataset["travel_matrix"][0]
    _estimated_row(reference)
    reference.update(marker)

    result = validate_travel(request, plan, dataset)

    assert result["status"] == "UNVERIFIED"
    assert result["estimated"] is False
    assert any(c["code"] == "UNSUPPORTED_LEG" for c in result["reasons"])


def test_verified_leg_has_no_estimate_note(m4_case):
    result = validate_travel(*m4_case[:3])
    assert result["estimated"] is False
    assert result["notes"] == []
