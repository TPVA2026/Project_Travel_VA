from unittest.mock import patch

from app.services.ai.itinerary_generator import check_transfer_gaps
from app.services.ai.context_builder import planning_travel_times


def make_plan(start="10:15"):
    return {
        "days": [{
            "dayNumber": 1,
            "activities": [
                {
                    "placeId": "A",
                    "startTime": "09:00",
                    "endTime": "10:00",
                },
                {
                    "placeId": "B",
                    "startTime": start,
                    "endTime": "12:00",
                },
            ],
        }],
    }


def check_gap(duration, start="10:15"):
    estimate = (
        {"durationMin": duration, "estimated": True}
        if duration is not None else None
    )

    with patch(
        "app.services.ai.itinerary_generator.route_estimate",
        return_value=estimate,
    ):
        return check_transfer_gaps(make_plan(start), {})


def test_insufficient_transfer_gap():
    errors = check_gap(60)
    assert len(errors) == 1
    assert "TRANSFER_GAP" in errors[0]


def test_sufficient_transfer_gap():
    assert check_gap(10) == []


def test_exact_transfer_gap():
    assert check_gap(15) == []


def test_missing_travel_evidence():
    assert check_gap(None) == []


def test_long_transfer_with_enough_time():
    assert check_gap(90, "11:30") == []


def test_top_k_limits():
    context = {
        "attractions": [
            {"id": f"A{i}"} for i in range(10)
        ],
        "dining": [
            {"id": f"R{i}"} for i in range(6)
        ],
    }

    with patch(
        "app.services.ai.indexed_routes.route_estimate",
        return_value={"durationMin": 10, "estimated": True},
    ):
        result = planning_travel_times(context, {})

    rows = result["rows"]

    assert len(rows) == 16 * 8
    assert all(row[0] != row[1] for row in rows)

    for origin in {row[0] for row in rows}:
        outgoing = [r for r in rows if r[0] == origin]

        assert sum(r[1].startswith("A") for r in outgoing) == 5
        assert sum(r[1].startswith("R") for r in outgoing) == 3


def test_top_k_missing_routes():
    context = {
        "attractions": [{"id": "A"}, {"id": "B"}],
        "dining": [{"id": "R"}],
    }

    with patch(
        "app.services.ai.indexed_routes.route_estimate",
        return_value=None,
    ):
        result = planning_travel_times(context, {})

    assert result["rows"] == []


def test_top_k_selects_shortest_routes():
    context = {
        "attractions": [
            {"id": f"A{i}"} for i in range(10)
        ],
        "dining": [],
    }

    def estimate(dataset, origin, target):
        return {
            "durationMin": int(target[1:]) + 1,
            "estimated": True,
        }

    with patch(
        "app.services.ai.indexed_routes.route_estimate",
        side_effect=estimate,
    ):
        result = planning_travel_times(context, {})

    targets = [
        row[1] for row in result["rows"]
        if row[0] == "A9"
    ]

    assert targets == ["A0", "A1", "A2", "A3", "A4"]
