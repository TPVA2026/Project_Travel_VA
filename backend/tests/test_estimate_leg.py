"""M4-2: ước lượng chặng từ toạ độ khi travel matrix thiếu cặp điểm."""

from math import ceil

import pytest

from app.algorithms.validation_common import estimate_leg, route_estimate

IMPERIAL_CITY = {"id": "a", "latitude": 16.4698, "longitude": 107.5786}
THIEN_MU = {"id": "b", "latitude": 16.4532, "longitude": 107.5446}
HANOI = {"id": "hn", "latitude": 21.0285, "longitude": 105.8542}
HO_CHI_MINH_CITY = {"id": "hcm", "latitude": 10.7769, "longitude": 106.7009}


def test_same_point_is_zero():
    assert estimate_leg(IMPERIAL_CITY, dict(IMPERIAL_CITY)) == {
        "durationMin": 0, "distanceKm": 0.0, "estimated": True, "basis": "coordinates",
    }


def test_nearby_points_apply_detour_and_speed():
    leg = estimate_leg(IMPERIAL_CITY, THIEN_MU)
    # About 4.1 km in a straight line, x 1.3 for detours, at 20 km/h.
    assert leg["distanceKm"] == pytest.approx(5.3, abs=0.2)
    assert leg["durationMin"] == ceil(leg["distanceKm"] / 20 * 60)
    assert leg["estimated"] is True


def test_far_points():
    leg = estimate_leg(HANOI, HO_CHI_MINH_CITY)
    # About 1,140 km in a straight line.
    assert 1400 < leg["distanceKm"] < 1550
    assert leg["durationMin"] == ceil(leg["distanceKm"] / 20 * 60)


def test_direction_does_not_change_the_estimate():
    assert estimate_leg(IMPERIAL_CITY, THIEN_MU) == estimate_leg(THIEN_MU, IMPERIAL_CITY)


@pytest.mark.parametrize("broken", [
    {"id": "x"},
    {"id": "x", "latitude": 16.4},
    {"id": "x", "latitude": None, "longitude": 107.5},
    {"id": "x", "latitude": "16.4", "longitude": "107.5"},
    {"id": "x", "latitude": True, "longitude": 107.5},
    {"id": "x", "latitude": 95.0, "longitude": 107.5},
    {"id": "x", "latitude": float("nan"), "longitude": 107.5},
    None,
])
def test_missing_or_invalid_coordinates_return_none(broken):
    assert estimate_leg(IMPERIAL_CITY, broken) is None
    assert estimate_leg(broken, IMPERIAL_CITY) is None


def test_route_estimate_falls_back_to_coordinates_only_when_pair_is_absent():
    dataset = {"attractions": [IMPERIAL_CITY], "dining": [THIEN_MU], "travel_matrix": []}
    assert route_estimate(dataset, "a", "b")["basis"] == "coordinates"
    assert route_estimate(dataset, "a", "b", use_coordinates=False) is None

    # A matrix row that is rejected as doubtful is not replaced by a guess.
    dataset["travel_matrix"] = [{"from": "a", "to": "b", "durationMin": 9,
                                 "distanceKm": 3, "verificationStatus": "unverified"}]
    assert route_estimate(dataset, "a", "b") is None

    # An estimated matrix row wins over coordinates.
    dataset["travel_matrix"][0]["verificationStatus"] = "estimated"
    assert route_estimate(dataset, "a", "b")["basis"] == "matrixEstimate"


def test_route_estimate_needs_coordinates_for_both_places():
    dataset = {"attractions": [IMPERIAL_CITY], "dining": [{"id": "b"}], "travel_matrix": []}
    assert route_estimate(dataset, "a", "b") is None
