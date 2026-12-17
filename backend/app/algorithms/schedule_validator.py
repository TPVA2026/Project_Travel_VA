"""TPVA-24: kiểm tra ngày, giờ, giờ mở cửa và thời gian giữa các hoạt động."""

import re
from datetime import date, timedelta

from app.algorithms.feasibility import check_transfer, time_to_minutes, validate_day
from app.algorithms.user_messages import minutes_text, opening_hours_text, place_label
from app.algorithms.validation_common import (
    add_check, known_number, places_by_id, result_from_checks,
    route_estimate, validated_inputs,
)


def _minutes(value):
    """Đọc giờ dataset H:MM/HH:MM; 24:00 chỉ dùng làm mốc đóng cửa cuối ngày."""
    if not isinstance(value, str):
        return None
    if value == "24:00":
        return 1440
    if not re.fullmatch(r"[0-9]{1,2}:[0-9]{2}", value):
        return None
    return time_to_minutes(value.zfill(5))


def _window(value):
    """Đọc giờ mở thành list khoảng phút; trả None nếu chưa hiểu dữ liệu.

    Hỗ trợ chuỗi '7:00 - 17:30', nhiều ca cách nhau bởi ';', list các cặp giờ,
    dict {open, close}, và '24/7'. Khoảng qua đêm được tách thành hai phần.
    Không diễn giải 'tự do' hay 'không cố định' thành mở cả ngày.
    """
    if isinstance(value, str):
        value = value.strip()
        if value == "24/7":
            return [(0, 1440)]
        pieces = value.split(";")
        pairs = []
        for piece in pieces:
            match = re.fullmatch(r"\s*([0-9]{1,2}:[0-9]{2})\s*[-–—]\s*([0-9]{1,2}:[0-9]{2})\s*", piece)
            if match is None:
                return None
            pairs.append(match.groups())
    elif isinstance(value, dict):
        pairs = [(value.get("open"), value.get("close"))]
    elif isinstance(value, list):
        pairs = value
    else:
        return None

    windows = []
    for pair in pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            return None
        start, end = _minutes(pair[0]), _minutes(pair[1])
        if start is None or end is None or start == 1440 or start == end:
            return None
        if start < end:
            windows.append((start, end))
        else:
            windows.extend([(start, 1440), (0, end)])
    return windows or None


_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_WEEKDAY_PIECE = re.compile(
    r"\s*(mon|tue|wed|thu|fri|sat|sun)(?:\s*[-–—]\s*(mon|tue|wed|thu|fri|sat|sun))?"
    r"\s*:?\s+([0-9]{1,2}:[0-9]{2})\s*[-–—]\s*([0-9]{1,2}:[0-9]{2})\s*", re.IGNORECASE)


def _weekday_calendar(value):
    """'Mon-Sat 11:00-00:00; Sun 11:00-23:00' -> {"weekly": {...}}; None if not this format.

    Every piece must be readable. A weekday that is not listed stays unknown:
    the text does not say the place is closed that day.
    """
    if not isinstance(value, str):
        return None
    weekly = {}
    for piece in value.split(";"):
        match = _WEEKDAY_PIECE.fullmatch(piece)
        if match is None:
            return None
        first, last, start, end = match.groups()
        index = _WEEKDAYS.index(first.lower())
        stop = _WEEKDAYS.index((last or first).lower())
        while True:
            weekly.setdefault(str(index + 1), []).append([start, end])
            if index == stop:
                break
            index = (index + 1) % 7
    return {"weekly": weekly}


def _check_dates(request, days, checks):
    """Đối chiếu số ngày, số thứ tự và ngày liên tiếp với ngày/tháng yêu cầu."""
    if len(days) != request["durationDays"]:
        add_check(checks, "INFEASIBLE", "DAY_COUNT", "days", "Số ngày không khớp durationDays.")
    first_date = date.fromisoformat(days[0]["date"])
    period = request["travelPeriod"]
    if "startDate" in period:
        expected_start = date.fromisoformat(period["startDate"])
    else:
        expected_start = first_date
        if first_date.strftime("%Y-%m") != period["month"]:
            add_check(checks, "INFEASIBLE", "TRAVEL_MONTH", "days.0.date", "Ngày bắt đầu nằm ngoài tháng yêu cầu.")
    for index, day in enumerate(days):
        if day["dayNumber"] != index + 1:
            add_check(checks, "INFEASIBLE", "DAY_NUMBER", f"days.{index}.dayNumber", "Số thứ tự ngày phải bắt đầu từ 1 và liên tiếp.")
        # Cộng timedelta để kiểm tra cả trường hợp qua cuối tháng/năm.
        try:
            expected_date = expected_start + timedelta(days=index)
        except OverflowError:
            add_check(checks, "INFEASIBLE", "TRAVEL_DATE", f"days.{index}.date", "Ngày vượt phạm vi lịch được hỗ trợ.")
            continue
        if date.fromisoformat(day["date"]) != expected_date:
            add_check(checks, "INFEASIBLE", "TRAVEL_DATE", f"days.{index}.date", "Ngày đi không khớp hoặc không liên tiếp.")


def _calendar_windows(value, visit_date):
    """Resolve explicit date overrides, holidays and ISO weekday windows.

    Calendar format: {weekly: {"1": [[open, close]], ...},
    dates: {"YYYY-MM-DD": []}, holidays: ["YYYY-MM-DD"],
    holidayHours: [[open, close]]}. [] explicitly means closed.
    Missing weekdays/holiday windows remain unknown. Overnight spill belongs
    to the previous calendar day, including its overrides.
    """
    value = _weekday_calendar(value) or value
    if not isinstance(value, dict) or "weekly" not in value:
        return _window(value)

    def raw(day):
        overrides = value.get("dates", {})
        weekly = value.get("weekly", {})
        if not isinstance(overrides, dict) or not isinstance(weekly, dict):
            return None
        key = day.isoformat()
        if key in overrides:
            return overrides[key]
        if key in value.get("holidays", []):
            return value.get("holidayHours")
        return weekly.get(str(day.isoweekday()))

    def portions(data, spill):
        if data == []:
            return []
        if data == "24/7":
            return [] if spill else [(0, 1440)]
        if not isinstance(data, list):
            return None
        result = []
        for pair in data:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                return None
            start, end = _minutes(pair[0]), _minutes(pair[1])
            if start is None or end is None or start == end or start == 1440:
                return None
            if start > end:
                result.append((0, end) if spill else (start, 1440))
            elif not spill:
                result.append((start, end))
        return result

    day = date.fromisoformat(visit_date)
    current = portions(raw(day), False)
    if current is None:
        return None
    # A closure/date override applies to the entire specified date.
    if raw(day) == []:
        return []
    try:
        previous = portions(raw(day - timedelta(days=1)), True)
    except OverflowError:
        previous = []
    if previous is None:
        # Unknown prior hours can affect visits before today's first window.
        # Keep a partial known window but don't claim closure outside it.
        return current if current and current[0][0] == 0 else None
    return sorted(current + previous)


def _check_place(activity, places, checks, path, visit_date):
    """Kiểm tra địa điểm, ca mở cửa và thời lượng tối thiểu đã được cung cấp."""
    place = places.get((activity["type"], activity["placeId"]))
    if place is None:
        status = "INFEASIBLE" if places else "UNVERIFIED"
        add_check(checks, status, "PLACE_DATA", path, "Không tìm thấy địa điểm đúng loại trong dataset.")
        return
    windows = _calendar_windows(place.get("openingHours", place.get("opening_hours")), visit_date)
    start = time_to_minutes(activity["startTime"])
    end = time_to_minutes(activity["endTime"])
    if "unverified" in str(place.get("source", "")).lower():
        add_check(checks, "UNVERIFIED", "PLACE_SOURCE", path, "Nguồn dữ liệu địa điểm chưa xác minh.")
        return
    name = place_label(place, activity["placeId"])
    if windows is None:
        add_check(checks, "UNVERIFIED", "OPENING_HOURS", path, "Chưa biết giờ mở cửa đủ rõ để kiểm tra.",
                  user_message=f"Opening hours for {name} are not available, so we could not "
                               "confirm it is open at that time.",
                  fix_suggestion=f"Check {name}'s opening hours before you go.")
    elif windows == []:
        add_check(checks, "INFEASIBLE", "OUTSIDE_OPENING_HOURS", path, "Hoạt động không nằm trọn trong một ca mở cửa.",
                  user_message=f"{name} is closed on {visit_date}.",
                  fix_suggestion=f"Visit {name} on another day or choose a different place.")
    elif not any(opening <= start and end <= closing for opening, closing in windows):
        user_message, fix = opening_hours_text(name, windows, start, end)
        add_check(checks, "INFEASIBLE", "OUTSIDE_OPENING_HOURS", path, "Hoạt động không nằm trọn trong một ca mở cửa.",
                  user_message=user_message, fix_suggestion=fix)

    # Đây là metadata tối thiểu, không dùng thời lượng gợi ý làm ràng buộc cứng.
    if "minVisitMinutes" in place:
        minimum = known_number(place["minVisitMinutes"])
        if minimum is None:
            add_check(checks, "UNVERIFIED", "VISIT_DURATION_DATA", path, "Thời lượng tối thiểu không hợp lệ.",
                      user_message=f"The minimum visit time for {name} is not available.")
        elif end - start < minimum:
            add_check(checks, "INFEASIBLE", "VISIT_DURATION", path, "Không đủ thời lượng tối thiểu cho địa điểm.",
                      user_message=f"{name} needs at least {minutes_text(minimum)}, but this visit "
                                   f"is {minutes_text(end - start)}.",
                      fix_suggestion=f"Extend the visit by {minutes_text(minimum - (end - start))}.")


def _transfer_text(places, previous, following, duration, estimated):
    """userMessage/fixSuggestion for TRANSFER_GAP with place names and minutes."""
    origin = place_label(places.get((previous["type"], previous["placeId"])), previous["placeId"])
    target = place_label(places.get((following["type"], following["placeId"])), following["placeId"])
    end, start = time_to_minutes(previous["endTime"]), time_to_minutes(following["startTime"])
    if end is None or start is None:
        return None, None
    gap = start - end
    if gap < 0:
        return (f"{target} starts at {following['startTime']}, before {origin} ends at "
                f"{previous['endTime']}.",
                f"Start {target} after {previous['endTime']}.")
    if duration is None:
        return (f"No travel time is available from {origin} to {target}.",
                f"Leave extra time to get from {origin} to {target}.")
    about = "About " if estimated else ""
    return (f"{about}{minutes_text(duration)} are needed to travel from {origin} to {target}, "
            f"but there {'is' if gap == 1 else 'are'} only {minutes_text(gap)} between them.",
            f"Start {target} {minutes_text(duration - gap)} later.")


def _check_repeated_stops(days, places, checks):
    """M4-13: the same place twice in a row (A -> A) is a confirmed violation.

    Two consecutive activities with the same (type, placeId) are not a real
    itinerary: they should be one longer visit. A repeat that is not
    consecutive (coming back after another stop) is only a REPEATED_PLACE
    warning and does not change the status. Returns the list of warnings for
    non-consecutive repeats.
    """
    for index, day in enumerate(days):
        activities = day["activities"]
        for position in range(1, len(activities)):
            previous, current = activities[position - 1], activities[position]
            if (previous["type"], previous["placeId"]) != (current["type"], current["placeId"]):
                continue
            name = place_label(places.get((current["type"], current["placeId"])), current["placeId"])
            add_check(checks, "INFEASIBLE", "REPEATED_STOP", f"days.{index}.activities.{position}",
                      f"{previous['activityId']} and {current['activityId']} are the same place in a row.",
                      user_message=f"{name} is visited twice in a row on day {day['dayNumber']}.",
                      fix_suggestion=f"Remove one visit to {name}, merge the two into one longer "
                                     "visit, or replace it with another place.")

    warnings, seen = [], {}
    for index, day in enumerate(days):
        for position, activity in enumerate(day["activities"]):
            seen.setdefault((activity["type"], activity["placeId"]), []).append(
                {"dayNumber": day["dayNumber"], "activityId": activity["activityId"],
                 "position": position, "dayIndex": index})
    for (kind, place_id), visits in seen.items():
        # Skip visits already reported as REPEATED_STOP so they are not warned twice.
        separate = [visit for number, visit in enumerate(visits)
                    if number == 0 or not (visit["dayIndex"] == visits[number - 1]["dayIndex"]
                                           and visit["position"] == visits[number - 1]["position"] + 1)]
        if len(separate) > 1:
            name = place_label(places.get((kind, place_id)), place_id)
            warnings.append({
                "code": "REPEATED_PLACE", "type": kind, "placeId": place_id,
                "visits": len(separate),
                "activityIds": [visit["activityId"] for visit in separate],
                "userMessage": f"{name} appears {len(separate)} times in this plan.",
            })
    return warnings


def validate_schedule(request: dict, plan: dict, dataset: dict | None = None) -> dict:
    """Kiểm tra lịch của CandidatePlan và trả status, checks, reasons.

    Đầu vào theo schema chung; không tin thời gian di chuyển do AI tự đề xuất.
    Thời gian di chuyển lấy từ dataset; chặng ước lượng được dùng và đánh dấu.
    Bộ kiểm tra không sửa request, plan hoặc dataset của bên gọi.
    """
    checks = []
    inputs = validated_inputs(request, plan, checks)
    if inputs is None:
        return result_from_checks(checks)
    request, plan = inputs
    dataset = dataset or {}
    places = places_by_id(dataset)
    _check_dates(request, plan["days"], checks)

    for index, day in enumerate(plan["days"]):
        activities = day["activities"]
        path = f"days.{index}"
        status = validate_day(activities)
        add_check(checks, status, "DAY_SCHEDULE", path, "Kiểm tra thời lượng và giao nhau của các hoạt động.")
        starts = [time_to_minutes(item["startTime"]) for item in activities]
        if starts != sorted(starts):
            add_check(checks, "INFEASIBLE", "ACTIVITY_ORDER", path, "Hoạt động phải được liệt kê theo giờ bắt đầu.")
        for position, activity in enumerate(activities):
            _check_place(activity, places, checks, f"{path}.activities.{position}", day["date"])
        for previous, following in zip(activities, activities[1:]):
            # zip ghép từng cặp liền nhau; không tự tìm đường đi vòng qua điểm khác.
            estimate = route_estimate(dataset, previous["placeId"], following["placeId"])
            duration = estimate["durationMin"] if estimate else None
            status = check_transfer(previous["endTime"], following["startTime"], duration)
            user_message, fix = _transfer_text(places, previous, following, duration,
                                               bool(estimate and estimate["estimated"]))
            add_check(checks, status, "TRANSFER_GAP", path,
                      f"Thời gian giữa {previous['activityId']} và {following['activityId']}.",
                      estimated=bool(estimate and estimate["estimated"] and duration is not None),
                      user_message=user_message, fix_suggestion=fix)
            # Structured leg so the UI can tell which stops a travel problem belongs to.
            checks[-1].update(fromPlaceId=previous["placeId"], toPlaceId=following["placeId"])
    warnings = _check_repeated_stops(plan["days"], places, checks)
    result = result_from_checks(checks)
    result["warnings"] = warnings
    return result
