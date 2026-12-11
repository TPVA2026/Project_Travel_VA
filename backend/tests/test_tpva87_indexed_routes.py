import copy

import pytest

from app.algorithms.validation_common import route_estimate
from app.services.ai.indexed_routes import IndexedRoutes


def make_dataset():
    return {
        "attractions": [
            {
                "id": "A",
                "latitude": 16.46,
                "longitude": 107.58,
            },
            {
                "id": "B",
                "latitude": 16.47,
                "longitude": 107.59,
            },
        ],
        "dining": [
            {
                "id": "R",
                "latitude": 16.48,
                "longitude": 107.60,
            }
        ],
        "travelMatrix": [],
    }


@pytest.mark.parametrize("case", [
    "coordinates",
    "matrix",
    "estimated_matrix",
    "missing_coordinates",
    "duplicate_routes",
    "duplicate_places",
    "reverse_route",
    "snake_case",
    "missing_place",
    "invalid_matrix",
])
def test_indexed_route_equivalence(case):
    data = make_dataset()
    origin, target = "A", "B"

    row = {
        "from": "A",
        "to": "B",
        "durationMin": 15,
        "distanceKm": 3,
    }

    if case == "matrix":
        data["travelMatrix"] = [row]

    elif case == "estimated_matrix":
        row["source"] = "estimated"
        data["travelMatrix"] = [row]

    elif case == "missing_coordinates":
        del data["attractions"][0]["latitude"]

    elif case == "duplicate_routes":
        data["travelMatrix"] = [
            row, copy.deepcopy(row)
        ]

    elif case == "duplicate_places":
        data["dining"].append(
            copy.deepcopy(data["attractions"][0])
        )

    elif case == "reverse_route":
        data["travelMatrix"] = [row]
        origin, target = "B", "A"

    elif case == "snake_case":
        row["source"] = "estimated"
        data.pop("travelMatrix")
        data["travel_matrix"] = [row]

    elif case == "missing_place":
        target = "UNKNOWN"

    elif case == "invalid_matrix":
        data["travelMatrix"] = {}

    original = copy.deepcopy(data)

    expected = route_estimate(data, origin, target)
    actual = IndexedRoutes(data).estimate(origin, target)

    assert actual == expected
    assert data == original


def test_all_directed_pairs():
    data = make_dataset()
    indexed = IndexedRoutes(data)

    for origin in ["A", "B", "R"]:
        for target in ["A", "B", "R"]:
            assert indexed.estimate(
                origin, target
            ) == route_estimate(
                data, origin, target
            )
