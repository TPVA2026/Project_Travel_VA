import json
from copy import deepcopy

from app.services.ai.prompt_templates import (
    _compact_records,
    _compact_prompt_dataset,
    _prompt_dataset,
    build_prompt,
)


def decode(table):
    return [
        dict(zip(table["columns"], row))
        for row in table["rows"]
    ]


def sample_dataset():
    return {
        "destinations": [
            {"id": "hue", "name": "Hue"}
        ],
        "attractions": [
            {
                "id": "a1",
                "name": "Dai Noi",
                "durationMin": 120,
                "priceVnd": 200000,
                "openingHours": {
                    "scheduleType": "DAILY",
                    "open": "08:00",
                    "close": "17:00",
                },
            },
            {
                "id": "a2",
                "name": "Thien Mu",
                "durationMin": 60,
                "priceVnd": None,
            },
        ],
        "dining": [
            {
                "id": "r1",
                "name": "Local restaurant",
                "avgPricePerPersonVnd": 100000,
            }
        ],
        "hotels": [
            {
                "id": "h1",
                "name": "Hue Hotel",
                "capacityAdults": 2,
                "pricePerRoomNightVnd": 500000,
            }
        ],
        "travelMatrix": [],
    }


def test_compact_records_preserves_values():
    records = [
        {"id": "a1", "price": 0},
        {"id": "a2", "price": None},
    ]

    assert decode(_compact_records(records)) == records


def test_missing_fields_become_null():
    records = [
        {"id": "a1", "price": 100},
        {"id": "a2"},
    ]

    result = decode(_compact_records(records))

    assert result[1]["price"] is None


def test_empty_records():
    assert _compact_records([]) == {
        "columns": [],
        "rows": [],
    }


def test_compact_dataset_preserves_grounding_values():
    dataset = sample_dataset()

    original = _prompt_dataset(dataset)
    compact = _compact_prompt_dataset(dataset)

    for key in ("attractions", "dining", "hotels"):
        decoded = decode(compact[key])

        assert len(decoded) == len(original[key])

        for before, after in zip(original[key], decoded):
            for field, value in before.items():
                assert after[field] == value

    assert compact["destinations"] == original["destinations"]
    assert compact["travelMatrix"] == original["travelMatrix"]


def test_compact_dataset_does_not_mutate_source():
    dataset = sample_dataset()
    original = deepcopy(dataset)

    _compact_prompt_dataset(dataset)

    assert dataset == original


def test_legacy_prompt_unchanged():
    prompt = build_prompt({}, sample_dataset())

    data = json.loads(prompt.split("DATASET:\n", 1)[1])

    assert isinstance(data["attractions"], list)


def test_compact_prompt_uses_tables():
    prompt = build_prompt(
        {},
        sample_dataset(),
        compact_dataset=True,
    )

    data = json.loads(prompt.split("DATASET:\n", 1)[1])

    assert "columns" in data["attractions"]
    assert "rows" in data["attractions"]


def test_compact_encoding_reduces_repeated_keys():
    dataset = sample_dataset()

    dataset["attractions"] *= 20
    dataset["dining"] *= 20
    dataset["hotels"] *= 20

    original = json.dumps(_prompt_dataset(dataset))
    compact = json.dumps(_compact_prompt_dataset(dataset))

    assert len(compact) < len(original)
