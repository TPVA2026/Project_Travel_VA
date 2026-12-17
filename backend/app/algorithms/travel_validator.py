"""TPVA-24: đối chiếu chặng có hướng và giới hạn di chuyển bắt buộc."""

from collections import Counter
from math import isfinite

from app.algorithms.validation_common import (
    add_check, known_number, place_name, result_from_checks, route_estimate,
    route_reference, validated_inputs,
)
from app.algorithms.user_messages import minutes_text

_LIMIT_FIXES = {
    "leg": "Swap one of these stops for a closer one, or raise your travel limit.",
    "day": "Move a distant stop to another day, or raise your daily travel limit.",
    "departure": "Choose a closer destination, or raise your travel limit.",
}


def _amount_text(field, value):
    if field == "durationMin":
        return minutes_text(value)
    return f"{value:g} km"


def _limit_text(field, value):
    """'10-minute limit' / '5 km limit'."""
    return f"{value:g}-minute limit" if field == "durationMin" else f"{value:g} km limit"


def _check_limits(values, limits, checks, path, estimated=False, label=None, scope="leg",
                  place=None):
    """So sánh từng số đo với giới hạn; thiếu số đo không được coi là 0.

    label: mô tả tiếng Anh của đoạn đường (ví dụ 'from A to B') cho userMessage.
    place: chặng hoặc ngày bị vượt, thêm vào check TRAVEL_LIMIT cho UI.
    """
    for field, limit_field in (("durationMin", "maxTravelTimeMinutes"),
                               ("distanceKm", "maxDistanceKm")):
        maximum = limits.get(limit_field)
        if maximum is None:
            continue
        value = known_number(values.get(field))
        noun = "Travel time" if field == "durationMin" else "Travel distance"
        if value is None:
            add_check(checks, "UNVERIFIED", "LIMIT_DATA", path, f"Chưa đủ {field} để kiểm tra {limit_field}.",
                      user_message=f"{noun} {label or 'for this part of the trip'} is not available, "
                                   "so your travel limit could not be checked.")
        elif value > maximum:
            about = "about " if estimated else ""
            add_check(checks, "INFEASIBLE", "TRAVEL_LIMIT", path, f"{field}={value} vượt giới hạn {maximum}.",
                      estimated=estimated,
                      user_message=f"{noun} {label or 'for this part of the trip'} is "
                                   f"{about}{_amount_text(field, value)}, above your "
                                   f"{_limit_text(field, maximum)}.",
                      fix_suggestion=_LIMIT_FIXES[scope])
            # M4-10: structured values so constraint_conflict can suggest a concrete new limit.
            checks[-1].update(limitField=limit_field, measured=value, limit=maximum, **(place or {}))


def _sum_measurements(references, field):
    """Trả tổng đã biết và cờ đủ dữ liệu, giúp phát hiện vượt mức dù còn thiếu."""
    total = 0
    complete = True
    for reference in references:
        value = known_number(reference.get(field)) if reference else None
        if value is None:
            complete = False
        else:
            total += value
    if isinstance(total, float) and not isfinite(total):
        return None, False
    return total, complete


def validate_travel(request: dict, plan: dict, dataset: dict | None = None) -> dict:
    """Kiểm tra chặng CandidatePlan bằng dataset, rồi kiểm tra limits.

    betweenActivities: từng chặng giữa hai hoạt động.
    daily: tổng các chặng giữa hoạt động trong mỗi ngày của CandidatePlan.
    fromDeparture: chặng từ departureLocation tới destinationId trong bảng chuẩn.
    Chặng ước lượng được dùng để kiểm tra và được đánh dấu estimated.
    Hoàn toàn không có số liệu -> UNVERIFIED; không suy ra chặng ngược chiều.
    """
    checks = []
    inputs = validated_inputs(request, plan, checks)
    if inputs is None:
        return result_from_checks(checks)
    request, plan = inputs
    dataset = dataset or {}
    limits = request.get("limits") or {}
    modes = (request.get("preferences") or {}).get("transportation") or []
    transport_mode = modes[0] if modes and isinstance(modes[0], str) else None
    totals = []

    for index, day in enumerate(plan["days"]):
        path = f"days.{index}.travelLegs"
        activities = day["activities"]
        expected = [(a["placeId"], b["placeId"]) for a, b in zip(activities, activities[1:])]
        actual = [(leg["fromPlaceId"], leg["toPlaceId"]) for leg in day["travelLegs"]]
        # Counter giữ số lần xuất hiện, không bỏ sót chặng lặp như khi dùng set.
        if Counter(actual) - Counter(expected):
            add_check(checks, "INFEASIBLE", "LEG_ENDPOINTS", path, "Có chặng thừa, lặp hoặc nối sai hoạt động.")
        if Counter(expected) - Counter(actual):
            add_check(checks, "UNVERIFIED", "MISSING_LEG", path, "Thiếu chặng giữa các hoạt động liên tiếp.")
        if Counter(actual) == Counter(expected) and actual != expected:
            add_check(checks, "INFEASIBLE", "LEG_ORDER", path, "Các chặng không được liệt kê theo thứ tự hoạt động.")

        references = []
        for origin, destination in expected:
            estimate = route_estimate(dataset, origin, destination, transport_mode)
            references.append(estimate)
            leg_label = f"from {place_name(dataset, origin)} to {place_name(dataset, destination)}"
            if estimate is None:
                add_check(checks, "UNVERIFIED", "UNSUPPORTED_LEG", path, f"Chưa có số liệu chặng {origin} -> {destination}.",
                          user_message=f"No travel time is available {leg_label}.",
                          fix_suggestion="Leave extra time between these stops.")
            # Không có dòng nào: UNSUPPORTED_LEG đã nói đủ, không lặp TRAVEL_DATA.
            for field in ("durationMin", "distanceKm") if estimate else ():
                value = estimate.get(field)
                if value is None:
                    noun = "Travel time" if field == "durationMin" else "Travel distance"
                    add_check(checks, "UNVERIFIED", "TRAVEL_DATA", path, f"Thiếu {field} cho {origin} -> {destination}.",
                              user_message=f"{noun} {leg_label} is not available.",
                              fix_suggestion="Leave extra time between these stops.")
            if estimate is not None and estimate["estimated"]:
                add_check(checks, "FEASIBLE", "ESTIMATED_LEG", path,
                          f"Chặng {origin} -> {destination} dùng số liệu ước lượng.", estimated=True)
            if limits.get("appliesTo") == "betweenActivities":
                _check_limits(estimate or {}, limits, checks, path,
                              estimated=bool(estimate and estimate["estimated"]), label=leg_label,
                              place={"fromPlaceId": origin, "toPlaceId": destination})

        for position, leg in enumerate(day["travelLegs"]):
            reference = route_reference(
                dataset, leg["fromPlaceId"], leg["toPlaceId"], transport_mode
            )
            if reference is None:
                continue
            for field in ("durationMin", "distanceKm"):
                expected_value = known_number(reference.get(field))
                if expected_value is not None and leg[field] is not None and leg[field] != expected_value:
                    add_check(checks, "INFEASIBLE", "TRAVEL_MISMATCH", f"{path}.{position}.{field}", "Số liệu kế hoạch không khớp dataset.")

        day_estimated = any(item and item["estimated"] for item in references)
        day_totals = {"dayNumber": day["dayNumber"], "estimated": day_estimated}
        for field, limit_field in (("durationMin", "maxTravelTimeMinutes"),
                                   ("distanceKm", "maxDistanceKm")):
            subtotal, complete = _sum_measurements(references, field)
            day_totals[field] = subtotal if complete else None
            day_totals["known_" + field] = subtotal
            if limits.get("appliesTo") == "daily" and limits.get(limit_field) is not None:
                # Tổng đã biết vượt mức đủ để kết luận, dù chặng khác chưa biết.
                if subtotal is not None and subtotal > limits[limit_field]:
                    _check_limits({field: subtotal}, {limit_field: limits[limit_field]}, checks, path,
                                  estimated=day_estimated, label=f"on day {day['dayNumber']}",
                                  scope="day", place={"dayNumber": day["dayNumber"]})
                elif not complete:
                    add_check(checks, "UNVERIFIED", "DAILY_LIMIT_DATA", path, f"Chưa đủ {field} của cả ngày.",
                              user_message=f"Travel data for day {day['dayNumber']} is incomplete, so "
                                           "your daily travel limit could not be fully checked.")
        totals.append(day_totals)

    if limits.get("appliesTo") == "fromDeparture":
        origin = request["departureLocation"]
        destination = plan["destinationId"]
        estimate = route_estimate(dataset, origin, destination, transport_mode)
        values = {field: estimate.get(field) if estimate else None
                  for field in ("durationMin", "distanceKm")}
        _check_limits(values, limits, checks, "departureLocation",
                      estimated=bool(estimate and estimate["estimated"]),
                      label=f"from {origin} to the destination", scope="departure")

    result = result_from_checks(checks)
    result["dailyTotals"] = totals
    return result
