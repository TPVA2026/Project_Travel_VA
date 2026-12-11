from copy import deepcopy

from app.services.ai.context_builder import _Attraction
from app.services.ai.poi_deduplication import (
    normalize_name,
    duplicate_poi,
    deduplicate_imported,
)


def place(pid, name, lat=16.4, lon=107.59, **extra):
    return {
        "id": pid,
        "name": name,
        "destinationId": "H",
        "latitude": lat,
        "longitude": lon,
        **extra,
    }


def test_normalize_vietnamese():
    assert normalize_name("Lăng Khải Định") == "lang khai dinh"


def test_normalize_waterpark():
    assert normalize_name("Waterpark") == "water park"


def test_exact_name_nearby():
    a = place("A", "Tomb of Khai Dinh")
    b = place("B", "Tomb of Khai Dinh", 16.40001)

    assert duplicate_poi(a, b)


def test_royal_tomb_alias():
    a = place("A", "Tomb of Khai Dinh")
    b = place("B", "Royal Tomb of Khai Dinh", 16.4001)

    assert duplicate_poi(a, b)


def test_imperial_alias():
    a = place(
        "A", "Hue Imperial City",
        16.46768, 107.57918,
        city="Hue",
    )

    b = place(
        "B", "Imperial Citadel",
        16.468973, 107.578125,
    )

    assert duplicate_poi(a, b)


def test_same_waterpark_complex():
    a = place(
        "A", "Abandoned Water Park Slides and Pools",
        16.408958, 107.576095,
    )

    b = place(
        "B", "Abandoned Water Park Stadium",
        16.411457, 107.574714,
    )

    assert duplicate_poi(a, b)


def test_same_name_distant_markets():
    a = place(
        "A", "Local Produce Market",
        16.480440, 107.590248,
    )

    b = place(
        "B", "Local Produce Market",
        16.491193, 107.591217,
    )

    assert not duplicate_poi(a, b)


def test_independent_nearby_places():
    a = place("A", "History Museum")
    b = place("B", "City Garden", 16.40001)

    assert not duplicate_poi(a, b)


def test_missing_coordinates():
    a = place("A", "History Museum")
    b = place("B", "History Museum")

    b.pop("latitude")

    assert not duplicate_poi(a, b)


def test_different_destinations():
    a = place("A", "History Museum")
    b = place("B", "History Museum")

    b["destinationId"] = "DN"

    assert not duplicate_poi(a, b)


def test_curated_priority_and_no_mutation():
    curated = [
        _Attraction.model_validate(
            place("A", "Tomb of Khai Dinh")
        )
    ]

    imported = [
        _Attraction.model_validate(
            place("B", "Royal Tomb of Khai Dinh")
        ),
        _Attraction.model_validate(
            place("C", "City Garden")
        ),
    ]

    before = deepcopy(imported)

    result = deduplicate_imported(curated, imported)

    assert [p.id for p in result] == ["C"]
    assert imported == before


def test_preserve_imported_ranking():
    imported = [
        _Attraction.model_validate(
            place("A", "History Museum")
        ),
        _Attraction.model_validate(
            place("B", "History Museum", 16.40001)
        ),
        _Attraction.model_validate(
            place("C", "City Garden")
        ),
    ]

    result = deduplicate_imported([], imported)

    assert [p.id for p in result] == ["A", "C"]
