"""Focused tests for structural fixes without relying on a live LLM."""

from unittest.mock import patch

from app.services.ai.structural_repair import repair_structure


def _activity(place_id, start, end, kind):
    return {
        "placeId": place_id, "startTime": start,
        "endTime": end, "type": kind, "reason": "Original",
        "activityId": "test-id", "estimatedCostVnd": None, "costStatus": "NO_DATA",
    }


def _plan():
    return {
        "planId": "p", "title": "Trip", "theme": "Culture",
        "differenceSummary": "Distinct", "destinationId": "D", "hotelId": None,
        "missingData": [], "assumptions": [],
        "days": [{"dayNumber": 1, "date": "2027-01-01", "travelLegs": [],
                  "activities": [
                      _activity("A", "08:00", "09:00", "sightseeing"),
                      _activity("B", "09:15", "10:15", "sightseeing"),
                      _activity("C", "10:30", "11:30", "sightseeing"),
                      _activity("LATE", "12:30", "13:15", "dining"),
                      _activity("DINNER", "18:00", "19:00", "dining"),
                  ]}],
    }


def _context():
    attractions = [
        {"id": p, "openingHours": "07:00 - 18:00", "durationMin": 30}
        for p in "ABCD"
    ]
    dining = [
        {"id": "LATE", "openingHours": "15:00 - 23:00"},
        {"id": "LUNCH", "openingHours": "11:00 - 14:00"},
        {"id": "DINNER", "openingHours": "17:00 - 22:00"},
    ]
    return {"attractions": attractions, "dining": dining}


def test_replaces_closed_lunch_restaurant_and_inserts_missing_sightseeing():
    # Every leg is a known 5-minute route; no zero-distance assumption.
    with patch(
        "app.services.ai.structural_repair._travel", return_value=5
    ), patch(
        "app.services.ai.structural_repair._candidate",
        side_effect=lambda compact, _ctx, _date: compact,
    ):
        repaired = repair_structure(_plan(), _context(), {}, "2027-01-01")

    assert repaired is not None
    activities = repaired["days"][0]["activities"]
    ids = [a["placeId"] for a in activities]
    assert "LUNCH" in ids and "LATE" not in ids
    assert "D" in ids
    assert len([p for p in ids if p in "ABCD"]) == 4


def test_does_not_invent_missing_transfers():
    with patch(
        "app.services.ai.structural_repair._travel", return_value=None
    ), patch(
        "app.services.ai.structural_repair._candidate",
        side_effect=lambda compact, _ctx, _date: compact,
    ):
        assert repair_structure(_plan(), _context(), {}, "2027-01-01") is None


def test_never_changes_original_candidate():
    original = _plan()
    from copy import deepcopy
    before = deepcopy(original)
    with patch(
        "app.services.ai.structural_repair._travel", return_value=5
    ), patch(
        "app.services.ai.structural_repair._candidate",
        side_effect=lambda compact, _ctx, _date: compact,
    ):
        repair_structure(original, _context(), {}, "2027-01-01")
    assert original == before
