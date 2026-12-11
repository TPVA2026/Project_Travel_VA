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
