from copy import deepcopy

import pytest

from app.services.place_replacement import (
    ReplacementError,
    replace_place,
)


@pytest.fixture
def replacement_case(m4_case):
    request, plan, dataset, _ = deepcopy(m4_case)

    replacement = deepcopy(dataset["attractions"][0])
    replacement.update({
        "id": "s2",
        "priceVnd": 150,
        "destinationId": "HUE",
    })
    dataset["attractions"].append(replacement)

    dataset["travel_matrix"].append({
        "from": "s2",
        "to": "r1",
        "durationMin": 35,
        "distanceKm": 8,
    })

    return request, plan, dataset


def test_replace_place_and_recalculate_leg(replacement_case):
    request, plan, dataset = replacement_case
    original = deepcopy(plan)

    result = replace_place(
        request, plan, 1, "a1", "s2", dataset=dataset
    )

    day = result["plan"]["days"][0]

    assert day["activities"][0]["placeId"] == "s2"
    assert day["activities"][0]["estimatedCostVnd"] == 150
    assert day["activities"][0]["costStatus"] == "KNOWN"

    assert day["travelLegs"][0]["fromPlaceId"] == "s2"
    assert day["travelLegs"][0]["toPlaceId"] == "r1"
    assert day["travelLegs"][0]["durationMin"] == 35

    assert result["replacedPlace"]["previousPlaceId"] == "s1"
    assert plan == original


def test_unknown_route_remains_null(replacement_case):
    request, plan, dataset = replacement_case
    dataset["travel_matrix"] = []

    result = replace_place(
        request, plan, 1, "a1", "s2", dataset=dataset
    )

    leg = result["plan"]["days"][0]["travelLegs"][0]

    assert leg["durationMin"] is None
    assert leg["distanceKm"] is None
    assert result["status"] != "FEASIBLE"


def test_reject_wrong_destination(replacement_case):
    request, plan, dataset = replacement_case
    dataset["attractions"][1]["destinationId"] = "OTHER"

    with pytest.raises(ReplacementError) as exc:
        replace_place(
            request, plan, 1, "a1", "s2", dataset=dataset
        )

    assert exc.value.code == "DESTINATION_MISMATCH"


def test_reject_nonexistent_place(replacement_case):
    request, plan, dataset = replacement_case

    with pytest.raises(ReplacementError) as exc:
        replace_place(
            request, plan, 1, "a1", "not-exist",
            dataset=dataset,
        )

    assert exc.value.code == "PLACE_NOT_FOUND"


def test_reject_wrong_category(replacement_case):
    request, plan, dataset = replacement_case

    with pytest.raises(ReplacementError) as exc:
        replace_place(
            request, plan, 1, "a1", "r1",
            dataset=dataset,
        )

    assert exc.value.code == "PLACE_NOT_FOUND"


def test_reject_invalid_activity(replacement_case):
    request, plan, dataset = replacement_case

    with pytest.raises(ReplacementError) as exc:
        replace_place(
            request, plan, 1, "missing-id", "s2",
            dataset=dataset,
        )

    assert exc.value.code == "ACTIVITY_NOT_FOUND"


def test_reject_duplicate_sightseeing(replacement_case):
    request, plan, dataset = replacement_case

    # Thêm một điểm tham quan đã tồn tại trong lịch trình.
    existing = deepcopy(plan["days"][0]["activities"][0])
    existing["activityId"] = "a3"
    existing["placeId"] = "s2"
    existing["startTime"] = "11:00"
    existing["endTime"] = "12:00"
    plan["days"][0]["activities"].append(existing)

    with pytest.raises(ReplacementError) as exc:
        replace_place(
            request, plan, 1, "a1", "s2",
            dataset=dataset,
        )

    assert exc.value.code == "DUPLICATE_PLACE"


@pytest.mark.parametrize(
    "invalid_price",
    [float("nan"), float("inf"), -100, True, "100"],
)
def test_invalid_price_becomes_no_data(
    replacement_case, invalid_price
):
    request, plan, dataset = replacement_case
    dataset["attractions"][1]["priceVnd"] = invalid_price

    result = replace_place(
        request, plan, 1, "a1", "s2",
        dataset=dataset,
    )

    activity = result["plan"]["days"][0]["activities"][0]

    assert activity["estimatedCostVnd"] is None
    assert activity["costStatus"] == "NO_DATA"


def test_reject_place_without_destination(replacement_case):
    request, plan, dataset = replacement_case
    dataset["attractions"][1].pop("destinationId")

    with pytest.raises(ReplacementError) as exc:
        replace_place(
            request, plan, 1, "a1", "s2",
            dataset=dataset,
        )

    assert exc.value.code == "DESTINATION_MISMATCH"
