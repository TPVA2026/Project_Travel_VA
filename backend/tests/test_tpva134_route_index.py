"""TPVA-134: indexed routing must preserve original route semantics."""

from copy import deepcopy

import pytest

from app.algorithms.validation_common import route_estimate
from app.services.ai.indexed_routes import IndexedRoutes


@pytest.mark.parametrize("case", [
    "verified",
    "estimated",
    "duplicate",
    "unverified",
    "wrong_profile",
    "reverse_only",
    "missing",
])
def test_index_matches_original_route_estimate(case):
    row = {
        "from": "A",
        "to": "B",
        "durationMin": 25,
        "distanceKm": 6,
    }

    dataset = {
        "attractions": [{"id": "A"}, {"id": "B"}],
        "dining": [],
        "travelMatrix": [row],
    }

    if case == "estimated":
        row["source"] = "estimated"
    elif case == "duplicate":
        dataset["travelMatrix"].append(deepcopy(row))
    elif case == "unverified":
        row["verificationStatus"] = "unverified"
    elif case == "wrong_profile":
        row["profile"] = "walking"
    elif case == "reverse_only":
        row["from"], row["to"] = "B", "A"
    elif case == "missing":
        dataset["travelMatrix"] = []

    original = deepcopy(dataset)

    for mode in (None, "driving", "walking"):
        expected = route_estimate(
            dataset, "A", "B", mode,
            use_coordinates=False,
        )
        actual = IndexedRoutes(dataset).estimate(
            "A", "B", mode,
            use_coordinates=False,
        )

        assert actual == expected

    assert dataset == original


def test_index_preserves_directed_routes():
    dataset = {
        "attractions": [{"id": "A"}, {"id": "B"}],
        "travelMatrix": [{
            "from": "A",
            "to": "B",
            "durationMin": 15,
            "distanceKm": 3,
        }],
    }

    indexed = IndexedRoutes(dataset)

    assert indexed.estimate(
        "A", "B", use_coordinates=False
    ) == route_estimate(
        dataset, "A", "B", use_coordinates=False
    )

    assert indexed.estimate(
        "B", "A", use_coordinates=False
    ) is None


def test_index_limits_rows_examined_per_pair():
    rows = [
        {
            "from": f"A{i}",
            "to": f"B{i}",
            "durationMin": i + 1,
            "distanceKm": i + 1,
        }
        for i in range(2500)
    ]

    dataset = {"travelMatrix": rows}
    indexed = IndexedRoutes(dataset)

    assert len(indexed.routes) == 2500

    for i in (0, 500, 1000, 2000, 2499):
        pair = (f"A{i}", f"B{i}")

        assert len(indexed.routes[pair]) == 1
        assert indexed.estimate(
            *pair, use_coordinates=False
        ) == route_estimate(
            {"travelMatrix": [rows[i]]},
            *pair,
            use_coordinates=False,
        )
