"""TPVA-92: đổi một điểm -> tính lại giá, chặng, giờ và feasibility (M4, không gọi AI)."""

from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.algorithms.stop_change import StopChangeError, revalidate_stop_change


def _place(place_id, **fields):
    return {"id": place_id, "priceVnd": 100, "priceScope": "perPerson",
            "opening_hours": "7:00 - 17:30", "destinationId": "HUE", **fields}


@pytest.fixture
def case(m4_case):
    request, plan, dataset, costs = deepcopy(m4_case)
    dataset["attractions"] += [
        _place("s2"),                                   # 40 phút tới r1
        _place("s3", priceVnd=200),                     # đắt hơn: vượt ngân sách
        _place("s4", opening_hours="10:00 - 17:00"),    # chưa mở lúc 08:00
        _place("s5", minVisitMinutes=90),               # cần ghé ít nhất 90 phút
        _place("s6"),                                   # không có chặng trong matrix
        _place("s7", destinationId="OTHER"),
        _place("s8", priceVnd=None, priceStatus=None),  # chưa có giá
    ]
    for origin, minutes in (("s2", 40), ("s3", 20), ("s4", 20), ("s5", 40), ("s8", 20)):
        dataset["travel_matrix"].append(
            {"from": origin, "to": "r1", "durationMin": minutes, "distanceKm": 8})
    return request, plan, dataset, costs


def _change(place_id, activity_id="a1", day=1):
    return {"dayNumber": day, "activityId": activity_id, "newPlaceId": place_id}


def _run(case, place_id, **kwargs):
    request, plan, dataset, costs = case
    return revalidate_stop_change(request, plan, _change(place_id, **kwargs), dataset, costs)


def test_swap_rebuilds_legs_and_moves_the_next_stop_for_travel_time(case):
    before = deepcopy(case)
    result = _run(case, "s2")
    day = result["plan"]["days"][0]
    assert day["activities"][0]["placeId"] == "s2"
    assert day["travelLegs"] == [{"fromPlaceId": "s2", "toPlaceId": "r1",
                                  "durationMin": 40, "distanceKm": 8}]
    # 09:00 + 40 phút di chuyển -> bữa ăn dời từ 09:30 sang 09:40, giữ thời lượng 60 phút.
    assert (day["activities"][1]["startTime"], day["activities"][1]["endTime"]) == ("09:40", "10:40")
    codes = [item["code"] for item in result["adjustments"]]
    assert codes == ["STOP_REPLACED", "TRAVEL_LEGS_REBUILT", "RETIMED"]
    assert result["status"] == "FEASIBLE" and result["conflicts"] == []
    assert case == before  # Không sửa request/plan/dataset của bên gọi.


def test_price_and_cost_status_come_from_the_dataset(case):
    result = _run(case, "s2")
    activity = result["plan"]["days"][0]["activities"][0]
    assert (activity["estimatedCostVnd"], activity["costStatus"]) == (100, "KNOWN")
    assert result["evaluation"]["components"]["cost"]["total_cost"] == 400


def test_dearer_stop_breaks_the_budget_and_is_reported_as_a_conflict(case):
    result = _run(case, "s3")
    assert result["status"] == "INFEASIBLE"
    assert [item["code"] for item in result["conflicts"]] == ["BUDGET"]
    assert "over budget" in result["conflicts"][0]["userMessage"]


def test_closed_place_is_a_conflict_not_a_silent_save(case):
    result = _run(case, "s4")
    assert result["status"] == "INFEASIBLE"
    conflict = next(item for item in result["conflicts"] if item["code"] == "OUTSIDE_OPENING_HOURS")
    assert conflict["path"] == "days.0.activities.0"
    assert "opens at 10:00" in conflict["userMessage"]
    assert conflict["fixSuggestion"]


def test_minimum_visit_time_lengthens_the_visit_then_retimes(case):
    result = _run(case, "s5")
    first, second = result["plan"]["days"][0]["activities"]
    assert (first["startTime"], first["endTime"]) == ("08:00", "09:30")
    assert second["startTime"] == "10:10"  # 09:30 + 40 phút di chuyển.
    codes = [item["code"] for item in result["adjustments"]]
    assert "VISIT_EXTENDED" in codes and "RETIMED" in codes
    assert result["status"] == "FEASIBLE"


def test_missing_leg_is_unverified_never_zero_minutes(case):
    result = _run(case, "s6")
    leg = result["plan"]["days"][0]["travelLegs"][0]
    assert leg["durationMin"] is None and leg["distanceKm"] is None
    assert result["status"] == "UNVERIFIED"
    assert result["conflicts"] == []
    assert "UNSUPPORTED_LEG" in {check["code"] for check in result["evaluation"]["reasons"]}


def test_missing_price_stays_null_and_no_data(case):
    result = _run(case, "s8")
    activity = result["plan"]["days"][0]["activities"][0]
    assert (activity["estimatedCostVnd"], activity["costStatus"]) == (None, "NO_DATA")
    assert result["status"] != "FEASIBLE"


@pytest.mark.parametrize("change, code", [
    (_change("s2", day=2), "DAY_NOT_FOUND"),
    (_change("s2", activity_id="zz"), "ACTIVITY_NOT_FOUND"),
    (_change("s1"), "SAME_PLACE"),
    (_change("nowhere"), "PLACE_NOT_FOUND"),
    (_change("r1"), "PLACE_NOT_FOUND"),  # Nhà hàng không thay được điểm tham quan.
    (_change("s7"), "OUTSIDE_DESTINATION"),
    ({"dayNumber": "1", "activityId": "a1", "newPlaceId": "s2"}, "INVALID_CHANGE"),
    ({"dayNumber": 1, "activityId": "a1", "newPlaceId": ""}, "INVALID_CHANGE"),
])
def test_invalid_changes_are_refused_with_a_code(case, change, code):
    request, plan, dataset, costs = case
    with pytest.raises(StopChangeError) as error:
        revalidate_stop_change(request, plan, change, dataset, costs)
    assert error.value.code == code


def test_place_already_in_the_plan_is_refused(case):
    request, plan, dataset, costs = case
    plan["days"][0]["activities"].append(
        {"activityId": "a3", "placeId": "s2", "type": "sightseeing", "startTime": "11:00",
         "endTime": "12:00", "estimatedCostVnd": 100, "costStatus": "KNOWN", "reason": "Visit"})
    with pytest.raises(StopChangeError) as error:
        revalidate_stop_change(request, plan, _change("s2"), dataset, costs)
    assert error.value.code == "PLACE_ALREADY_IN_PLAN"


def test_plan_with_client_fields_is_rejected_by_the_schema(case):
    """Trường do trình duyệt tự thêm (name, cost, previousPlaceId) không được tin."""
    request, plan, dataset, costs = case
    plan["days"][0]["activities"][0].update(name="Edited", cost=0, previousPlaceId="x")
    with pytest.raises(ValidationError):
        revalidate_stop_change(request, plan, _change("s2"), dataset, costs)
