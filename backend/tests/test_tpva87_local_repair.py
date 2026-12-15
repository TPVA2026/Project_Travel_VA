from unittest.mock import patch
from copy import deepcopy

from app.services.ai.local_repair import repair_schedule


def make_plan():
    return {
        "days": [{
            "dayNumber": 1,
            "activities": [
                {
                    "placeId": "A",
                    "type": "sightseeing",
                    "startTime": "08:00",
                    "endTime": "09:00",
                },
                {
                    "placeId": "B",
                    "type": "sightseeing",
                    "startTime": "09:15",
                    "endTime": "10:15",
                },
            ],
        }],
    }


def make_context(closing="22:00"):
    return {
        "attractions": [
            {"id": "A", "openingHours": "07:00 - 22:00"},
            {"id": "B", "openingHours": f"08:00 - {closing}"},
        ],
        "dining": [],
    }


def repair(plan, context, travel=45):
    with patch(
        "app.services.ai.local_repair.route_estimate",
        return_value={"durationMin": travel},
    ):
        return repair_schedule(plan, context, {})


def test_repair_transfer_gap():
    result = repair(make_plan(), make_context())
    activity = result["days"][0]["activities"][1]

    assert activity["startTime"] == "09:45"
    assert activity["endTime"] == "10:45"


def test_preserve_original_plan():
    plan = make_plan()
    original = deepcopy(plan)

    repair(plan, make_context())

    assert plan == original


def test_preserve_valid_schedule():
    plan = make_plan()

    assert repair(plan, make_context(), 10) == plan


def test_reject_closing_hour_violation():
    assert repair(
        make_plan(), make_context("09:45")
    ) is None


def test_flexible_repair_avoids_closing_violation():
    result = repair(
        make_plan(), make_context("10:30")
    )

    assert result is not None

    a, b = result["days"][0]["activities"]

    assert a["startTime"] == "07:45"
    assert a["endTime"] == "08:45"

    assert b["startTime"] == "09:30"
    assert b["endTime"] == "10:30"


def test_reject_unknown_place():
    context = make_context()
    context["attractions"].pop()

    assert repair(make_plan(), context) is None


def test_preserve_activity_duration():
    result = repair(make_plan(), make_context(), 60)
    activity = result["days"][0]["activities"][1]

    assert activity["startTime"] == "10:00"
    assert activity["endTime"] == "11:00"


def test_preserve_unknown_opening_hours():
    context = make_context()
    context["attractions"][1].pop("openingHours")

    result = repair(make_plan(), context)

    assert result is not None

    a, b = result["days"][0]["activities"]

    assert a["startTime"] == "07:30"
    assert a["endTime"] == "08:30"
    assert b["startTime"] == "09:15"
    assert b["endTime"] == "10:15"


def test_reject_when_unknown_hours_require_movement():
    context = make_context()
    context["attractions"][0]["openingHours"] = "08:00 - 22:00"
    context["attractions"][1].pop("openingHours")

    assert repair(make_plan(), context) is None


def test_preserve_fixed_dining_activity():
    plan = make_plan()
    plan["days"][0]["activities"][1]["type"] = "dining"

    result = repair(plan, make_context())

    assert result is not None

    a, b = result["days"][0]["activities"]

    assert a["startTime"] == "07:30"
    assert a["endTime"] == "08:30"
    assert b["startTime"] == "09:15"
    assert b["endTime"] == "10:15"


def test_reject_when_fixed_dining_requires_movement():
    plan = make_plan()
    plan["days"][0]["activities"][1]["type"] = "dining"

    context = make_context()
    context["attractions"][0]["openingHours"] = "08:00 - 22:00"

    assert repair(plan, context) is None


def test_reorder_sightseeing_salvages_long_transfer_without_moving_meal():
    plan = {
        "days": [{
            "dayNumber": 1,
            "activities": [
                {"placeId": "A", "type": "sightseeing", "startTime": "08:00", "endTime": "09:00"},
                {"placeId": "B", "type": "sightseeing", "startTime": "09:15", "endTime": "10:15"},
                {"placeId": "C", "type": "sightseeing", "startTime": "10:30", "endTime": "11:30"},
                {"placeId": "D", "type": "dining", "startTime": "12:00", "endTime": "12:45"},
            ],
            "travelLegs": [],
        }],
    }
    original = deepcopy(plan)
    context = {
        "attractions": [
            {"id": pid, "openingHours": "07:00 - 18:00"}
            for pid in ("A", "B", "C")
        ],
        "dining": [{"id": "D", "openingHours": "11:00 - 14:00"}],
    }
    routes = {
        ("A", "B"): 120,
        ("B", "C"): 120,
        ("C", "D"): 20,
        ("A", "C"): 10,
        ("C", "B"): 10,
        ("B", "D"): 10,
    }

    def lookup(_dataset, origin, destination, **_kwargs):
        duration = routes.get((origin, destination))
        if duration is None:
            return None
        return {"durationMin": duration, "distanceKm": 1, "estimated": False}

    with patch("app.services.ai.local_repair.route_estimate", side_effect=lookup):
        result = repair_schedule(plan, context, {})

    assert result is not None
    activities = result["days"][0]["activities"]
    assert [a["placeId"] for a in activities] == ["A", "C", "B", "D"]
    assert activities[-1]["startTime"] == "12:00"
    assert [(leg["fromPlaceId"], leg["toPlaceId"]) for leg in result["days"][0]["travelLegs"]] == [
        ("A", "C"), ("C", "B"), ("B", "D"),
    ]
    assert plan == original


def test_reorder_does_not_invent_missing_route():
    plan = {
        "days": [{
            "dayNumber": 1,
            "activities": [
                {"placeId": "A", "type": "sightseeing", "startTime": "08:00", "endTime": "09:00"},
                {"placeId": "B", "type": "sightseeing", "startTime": "09:15", "endTime": "10:15"},
                {"placeId": "C", "type": "sightseeing", "startTime": "10:30", "endTime": "11:30"},
            ],
            "travelLegs": [],
        }],
    }
    context = {
        "attractions": [
            {"id": pid, "openingHours": "07:00 - 12:00"}
            for pid in ("A", "B", "C")
        ],
        "dining": [],
    }

    def lookup(_dataset, origin, destination, **_kwargs):
        if (origin, destination) in {("A", "B"), ("B", "C")}:
            return {"durationMin": 120, "distanceKm": 10, "estimated": False}
        return None

    with patch("app.services.ai.local_repair.route_estimate", side_effect=lookup):
        assert repair_schedule(plan, context, {}) is None


def test_reorder_keeps_unaffected_valid_day():
    base = {
        "dayNumber": 1,
        "activities": [
            {"placeId": "A", "type": "sightseeing", "startTime": "08:00", "endTime": "09:00"},
            {"placeId": "B", "type": "sightseeing", "startTime": "09:15", "endTime": "10:15"},
            {"placeId": "C", "type": "sightseeing", "startTime": "10:30", "endTime": "11:30"},
            {"placeId": "D", "type": "dining", "startTime": "12:00", "endTime": "12:45"},
        ],
        "travelLegs": [],
    }
    first = deepcopy(base)
    first["dayNumber"] = 1
    second = deepcopy(base)
    second["dayNumber"] = 2
    second["activities"][0]["startTime"] = "07:00"
    second["activities"][0]["endTime"] = "08:00"
    plan = {"days": [first, second]}
    context = {
        "attractions": [
            {"id": pid, "openingHours": "07:00 - 18:00"}
            for pid in ("A", "B", "C")
        ],
        "dining": [{"id": "D", "openingHours": "11:00 - 14:00"}],
    }
    routes = {
        ("A", "B"): 120,
        ("B", "C"): 120,
        ("C", "D"): 20,
        ("A", "C"): 10,
        ("C", "B"): 10,
        ("B", "D"): 10,
    }
    def lookup(_dataset, origin, destination, **_kwargs):
        duration = routes.get((origin, destination))
        if duration is None:
            return None
        return {"durationMin": duration, "distanceKm": 1, "estimated": False}

    # Verify that an unrelated day already repaired with a valid route remains
    # schedulable while the broken day is reordered.
    second["activities"] = [
        deepcopy(second["activities"][0]),
        deepcopy(second["activities"][2]),
        deepcopy(second["activities"][1]),
        deepcopy(second["activities"][3]),
    ]
    for index, pair in enumerate((("A", "C"), ("C", "B"), ("B", "D"))):
        second["travelLegs"].append({
            "fromPlaceId": pair[0], "toPlaceId": pair[1],
            "durationMin": routes[pair], "distanceKm": 1,
        })
    second["activities"][1]["startTime"] = "08:15"
    second["activities"][1]["endTime"] = "09:15"
    second["activities"][2]["startTime"] = "09:30"
    second["activities"][2]["endTime"] = "10:30"

    with patch("app.services.ai.local_repair.route_estimate", side_effect=lookup):
        result = repair_schedule(plan, context, {})

    assert result is not None
    assert [a["placeId"] for a in result["days"][0]["activities"]] == ["A", "C", "B", "D"]
    assert [a["placeId"] for a in result["days"][1]["activities"]] == ["A", "C", "B", "D"]
