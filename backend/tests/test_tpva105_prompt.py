import json
from copy import deepcopy

from app.services.ai.prompt_templates import (
    _encode_route_place_ids,
    build_prompt,
)


def sample_dataset():
    return {
        "destinations": [],
        "attractions": [],
        "dining": [],
        "hotels": [
            {"id": "hotel1", "name": "Hotel"}
        ],
        "travelMatrix": [
            {
                "from": "a1",
                "to": "a2",
                "durationMin": 15,
                "distanceKm": 3.5,
            },
            {
                "from": "a2",
                "to": "a1",
                "durationMin": 20,
                "distanceKm": None,
            },
        ],
        "planningTravelTimes": {
            "columns": [
                "from", "to",
                "durationMin", "estimated"
            ],
            "rows": [
                ["a1", "a2", 15, True],
                ["a2", "a1", 20, False],
                ["a2", "a3", 25, True],
            ],
        },
    }


def sent_dataset(request, dataset, **kwargs):
    prompt = build_prompt(
        request, dataset, **kwargs
    )

    return json.loads(
        prompt.split("DATASET:\n", 1)[1]
    )


def test_route_encoding_preserves_all_values():
    dataset = sample_dataset()
    original = deepcopy(dataset)

    legacy = sent_dataset({}, dataset)

    compact = sent_dataset(
        {"durationDays": 2},
        dataset,
        compact_dataset=True,
    )

    ids = compact["routePlaceIds"]

    for key in (
        "travelMatrix",
        "planningTravelTimes",
    ):
        table = compact[key]

        restored = [
            [ids[row[0]], ids[row[1]], *row[2:]]
            for row in table["rows"]
        ]

        assert restored == legacy[key]["rows"]
        assert table["columns"] == legacy[key]["columns"]

    assert dataset == original


def test_one_day_compact_prompt_omits_hotels():
    dataset = sample_dataset()

    result = sent_dataset(
        {"durationDays": 1},
        dataset,
        compact_dataset=True,
    )

    assert "hotels" not in result
    assert len(dataset["hotels"]) == 1


def test_multi_day_compact_prompt_keeps_hotels():
    result = sent_dataset(
        {"durationDays": 3},
        sample_dataset(),
        compact_dataset=True,
    )

    assert "hotels" in result


def test_legacy_prompt_keeps_original_ids():
    result = sent_dataset(
        {"durationDays": 1},
        sample_dataset(),
    )

    assert "routePlaceIds" not in result
    assert "hotels" in result
    assert result["travelMatrix"]["rows"][0][0] == "a1"


def test_empty_routes_need_no_dictionary():
    dataset = {
        "travelMatrix": {
            "columns": [
                "from", "to",
                "durationMin", "distanceKm"
            ],
            "rows": [],
        }
    }

    assert _encode_route_place_ids(dataset) == dataset


def test_unsupported_route_format_is_preserved():
    dataset = {
        "travelMatrix": [
            {"from": "a1", "to": "a2"}
        ]
    }

    assert _encode_route_place_ids(dataset) == dataset


def test_initial_generation_prompt_requires_distinct_places_each_day():
    prompt = build_prompt(
        {"durationDays": 3}, sample_dataset(), compact_dataset=True
    )
    assert "DAILY_SCHEDULE_VALIDATION_CHECKLIST" in prompt
    assert "at least 4 DISTINCT sightseeing placeIds" in prompt
    assert "2 DISTINCT dining placeIds per day" in prompt
    assert "including the last day" in prompt
    assert "Repeated visits do not increase these counts" in prompt
    assert "Never fabricate placeIds" in prompt


def test_repair_prompt_restores_meal_and_day_constraints():
    dataset = sample_dataset()
    prompt = build_prompt(
        {"durationDays": 3}, dataset,
        repair_plan={"days": []},
        repair_feedback=[{"code": "INVALID_PLAN", "message": "Wrong meal time"}],
        compact_repair=True,
    )

    assert "Return EXACTLY the number of days" in prompt
    assert "four DISTINCT sightseeing placeIds" in prompt
    assert "two DISTINCT dining placeIds" in prompt
    assert "lunch restaurant opens only after 14:00" in prompt
    assert "zero-minute transfer" in prompt
    assert "reorganize affected" in prompt
