from copy import deepcopy

from app.services.ai.meal_context import (
    classify_meal,
    build_meal_options,
)
from app.services.ai.prompt_templates import (
    _prompt_dataset,
    _compact_prompt_dataset,
)


def restaurant(hours, **extra):
    return {
        "id": "R1",
        "openingHours": hours,
        **extra,
    }


def test_breakfast_only():
    p = restaurant("06:00 - 10:00")

    assert classify_meal(p, "breakfast") == "reported"
    assert classify_meal(p, "lunch") == "incompatible"
    assert classify_meal(p, "dinner") == "incompatible"


def test_lunch_only():
    p = restaurant("11:00 - 14:00")

    assert classify_meal(p, "lunch") == "reported"
    assert classify_meal(p, "dinner") == "incompatible"


def test_late_opening():
    p = restaurant("15:00 - 18:00")

    assert classify_meal(p, "lunch") == "incompatible"
    assert classify_meal(p, "dinner") == "reported"


def test_all_meals():
    p = restaurant("06:00 - 22:00")

    for meal in ("breakfast", "lunch", "dinner"):
        assert classify_meal(p, meal) == "reported"


def test_always_open():
    p = restaurant("24/7")

    assert classify_meal(p, "breakfast") == "reported"


def test_unverified_hours():
    p = restaurant(
        "11:00 - 20:00",
        unverifiedFields=["openingHours"],
    )

    assert classify_meal(p, "lunch") == "unverified"


def test_unknown_hours():
    p = restaurant(None)

    assert classify_meal(p, "lunch") == "unknown"


def test_split_hours():
    p = restaurant("06:30 - 11:00; 15:00 - 03:00")

    assert classify_meal(p, "breakfast") == "unknown"


def test_insufficient_opening_duration():
    p = restaurant("12:00 - 12:30")

    assert classify_meal(p, "lunch") == "incompatible"


def test_exact_duration_boundary():
    p = restaurant("17:00 - 18:00")

    assert classify_meal(p, "dinner") == "reported"


def test_dataset_duration():
    p = restaurant(
        "12:00 - 12:30",
        durationMin=30,
    )

    assert classify_meal(p, "lunch") == "reported"


def test_invalid_daily_hours():
    p = restaurant({
        "status": "REPORTED",
        "scheduleType": "DAILY",
        "open": "invalid",
        "close": "18:00",
    })

    assert classify_meal(p, "lunch") == "unknown"


def test_empty_context():
    result = build_meal_options({})

    for groups in result.values():
        assert all(not ids for ids in groups.values())


def test_groups_and_no_mutation():
    context = {
        "dining": [
            restaurant("11:00 - 14:00", id="R1"),
            restaurant(
                "11:00 - 20:00",
                id="R2",
                unverifiedFields=["openingHours"],
            ),
            restaurant(None, id="R3"),
            restaurant("06:00 - 10:00", id="R4"),
        ]
    }

    before = deepcopy(context)

    result = build_meal_options(context)

    assert result["lunch"] == {
        "reportedIds": ["R1"],
        "unverifiedIds": ["R2"],
        "unknownIds": ["R3"],
    }

    assert context == before


def test_meal_options_preserved_in_prompts():
    context = {
        "destinations": [],
        "attractions": [],
        "dining": [
            restaurant("11:00 - 20:00"),
        ],
        "travelMatrix": [],
    }

    context["mealOptions"] = build_meal_options(context)

    assert (
        _prompt_dataset(context)["mealOptions"]
        == context["mealOptions"]
    )

    assert (
        _compact_prompt_dataset(context)["mealOptions"]
        == context["mealOptions"]
    )
