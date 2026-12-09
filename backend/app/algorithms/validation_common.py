"""Hàm dùng chung cho các bộ kiểm tra M4, không gọi AI hay sửa dữ liệu."""

from math import asin, ceil, cos, isfinite, radians, sin, sqrt

from pydantic import ValidationError

from app.algorithms.user_messages import fill_user_text, place_label
from app.schemas.candidate_plan import CandidatePlan
from app.schemas.travel_request import TravelRequest


# M4-2: ước lượng khi matrix thiếu cặp điểm, không gọi routing bên ngoài.
EARTH_RADIUS_KM = 6371.0
DETOUR_FACTOR = 1.3  # Bù đường vòng so với đường chim bay.
ASSUMED_SPEED_KMH = 20  # Xe máy trong phố, cùng giả định với travel_matrix.json.

ESTIMATED_TRAVEL_NOTE = (
    "Travel times are estimates, not measured routes. Allow extra time between stops."
)


def add_check(checks, status, code, path, message, *, estimated=False,
              user_message=None, fix_suggestion=None, fix_options=None):
    """Thêm một kết quả có mã và vị trí để UI/M6 giải thích được lỗi.

    message: mô tả kỹ thuật cho dev. user_message/fix_suggestion (M4-3): câu
    tiếng Anh cho người dùng; thiếu thì result_from_checks điền câu mặc định.
    estimated=True đánh dấu kết luận dựa trên thời gian di chuyển ước lượng.
    """
    check = {"status": status, "code": code, "path": path, "message": message}
    if estimated:
        check["estimated"] = True
    if user_message is not None and status != "FEASIBLE":
        check["userMessage"] = user_message
        if fix_suggestion is not None:
            check["fixSuggestion"] = fix_suggestion
        if fix_options:
            # TPVA-88: structured choices behind fixSuggestion, for M3 repair and M5.
            check["fixOptions"] = fix_options
    checks.append(check)


def result_from_checks(checks):
    """Tổng hợp: có lỗi xác nhận > có dữ liệu chưa rõ > tất cả đạt.

    Kết quả có cờ estimated và notes khi có check dùng chặng ước lượng,
    để UI hiển thị ghi chú thay vì coi kế hoạch là chưa xác minh.
    """
    for check in checks:
        fill_user_text(check)
    statuses = [check["status"] for check in checks]
    if "INFEASIBLE" in statuses:
        status = "INFEASIBLE"
    elif "UNVERIFIED" in statuses:
        status = "UNVERIFIED"
    else:
        status = "FEASIBLE"
    estimated = any(check.get("estimated") for check in checks)
    notes = []
    if any(check.get("estimated") and check["code"] != "BUDGET" for check in checks):
        notes.append({"code": "ESTIMATED_TRAVEL", "message": ESTIMATED_TRAVEL_NOTE})
    if any(check.get("estimated") and check["code"] == "BUDGET" for check in checks):
        # Cost total uses estimated dataset prices (see cost_estimates).
        from app.algorithms.cost_estimates import ESTIMATED_COST_NOTE
        notes.append({"code": "ESTIMATED_COSTS", "message": ESTIMATED_COST_NOTE})
    return {
        "status": status,
        "checks": checks,
        "reasons": [check for check in checks if check["status"] != "FEASIBLE"],
        "estimated": estimated,
        "notes": notes,
    }


def validated_inputs(request, plan, checks):
    """Kiểm tra schema; trả hai dict chuẩn hóa hoặc None khi đầu vào sai."""
    try:
        request = TravelRequest.model_validate(request).model_dump(mode="json", by_alias=True)
        plan = CandidatePlan.model_validate(plan).model_dump(mode="json")
    except ValidationError as error:
        for detail in error.errors():
            path = ".".join(str(part) for part in detail["loc"])
            add_check(checks, "UNVERIFIED", "INVALID_INPUT", path, detail["msg"])
        return None
    return request, plan


def known_number(value):
    """Chỉ chấp nhận số hữu hạn >= 0; không coi bool/chuỗi số là số đo."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value < 0 or (isinstance(value, float) and not isfinite(value)):
        return None
    return value


def places_by_id(dataset):
    """Tạo bảng tra (loại, id) -> địa điểm từ attractions và dining."""
    places = {}
    for key, kind in (("attractions", "sightseeing"), ("dining", "dining")):
        for place in dataset.get(key, []):
            if isinstance(place, dict) and isinstance(place.get("id"), str):
                places[(kind, place["id"])] = place
    return places


_PROFILES = {
    "car": "driving", "driving": "driving",
    "walk": "walking", "walking": "walking",
    "bicycle": "cycling", "cycling": "cycling",
}
# Dấu hiệu dữ liệu không đủ tin để dùng, kể cả như ước lượng.
_REJECTED_MARKERS = ("unverified", "provisional", "review", "unknown", "no_data")


def _unique_row(dataset, origin, destination):
    """Trả dòng duy nhất của cặp có hướng; bảng lồng hoặc trùng cặp -> None."""
    rows = dataset.get("travelMatrix", dataset.get("travel_matrix", []))
    if not isinstance(rows, list):
        return None
    matches = [row for row in rows if isinstance(row, dict)
               and row.get("from") == origin and row.get("to") == destination]
    return matches[0] if len(matches) == 1 else None


def _profile_matches(reference, transport_mode):
    """Chặng không ghi profile dùng được cho mọi phương tiện."""
    profile = reference.get("profile")
    if profile is None:
        return True
    if not isinstance(profile, str) or profile.casefold() not in set(_PROFILES.values()):
        return False
    requested = (
        _PROFILES.get(transport_mode.strip().casefold())
        if isinstance(transport_mode, str) else None
    )
    return requested is None or profile.casefold() == requested


def _estimated_row(reference, transport_mode):
    """Dòng chỉ được đánh dấu 'estimated', không mang dấu chưa xác minh khác."""
    markers = [
        str(reference.get(key, "")).casefold()
        for key in ("source", "verificationStatus", "evidenceStatus", "status")
    ]
    if any(marker in text for text in markers for marker in _REJECTED_MARKERS):
        return False
    if not any("estimated" in text for text in markers):
        return False
    if ("originReviewed" in reference or "destinationReviewed" in reference) and (
        reference.get("originReviewed") is not True
        or reference.get("destinationReviewed") is not True
    ):
        return False
    return _profile_matches(reference, transport_mode)


def _coordinates(place):
    """(lat, lon) hợp lệ của địa điểm, hoặc None khi thiếu/sai."""
    if not isinstance(place, dict):
        return None
    lat, lon = known_signed(place.get("latitude")), known_signed(place.get("longitude"))
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


def known_signed(value):
    """Số hữu hạn (cho phép âm, như toạ độ); bool/chuỗi -> None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not isfinite(value):
        return None
    return value


def estimate_leg(origin_place, destination_place):
    """M4-2: ước lượng chặng từ toạ độ khi dataset không có cặp điểm.

    distanceKm = haversine x DETOUR_FACTOR, làm tròn 0,1 km.
    durationMin = ceil(distanceKm / ASSUMED_SPEED_KMH x 60).
    Thiếu toạ độ ở một trong hai điểm -> None (không đoán).
    """
    start, end = _coordinates(origin_place), _coordinates(destination_place)
    if start is None or end is None:
        return None
    lat1, lon1, lat2, lon2 = map(radians, (*start, *end))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    straight_km = 2 * EARTH_RADIUS_KM * asin(min(1.0, sqrt(a)))
    distance = round(straight_km * DETOUR_FACTOR, 1)
    return {
        "durationMin": ceil(distance / ASSUMED_SPEED_KMH * 60),
        "distanceKm": distance,
        "estimated": True,
        "basis": "coordinates",
    }


def place_name(dataset, place_id):
    """Tên hiển thị (tiếng Anh nếu có) của địa điểm theo id, dùng cho userMessage."""
    return place_label(_place_by_id(dataset, place_id), place_id)


def _place_by_id(dataset, place_id):
    """Tìm địa điểm theo id trong attractions, dining và hotels; trùng id -> None."""
    found = [
        place for key in ("attractions", "dining", "hotels")
        for place in dataset.get(key, []) or []
        if isinstance(place, dict) and place.get("id") == place_id
    ]
    return found[0] if len(found) == 1 else None


def route_estimate(dataset, origin, destination, transport_mode=None, *,
                   use_coordinates=True):
    """Số đo chặng để kiểm tra lịch: đã xác minh trước, sau đó là ước lượng.

    Trả {durationMin, distanceKm, estimated, basis} hoặc None khi hoàn toàn
    không có số liệu. basis: 'verified', 'matrixEstimate' hoặc 'coordinates'
    (M4-2, chỉ khi use_coordinates=True). Số đo vẫn có thể None khi dòng thiếu
    trường đó; bên gọi quyết định cách xử lý.
    """
    reference = route_reference(dataset, origin, destination, transport_mode)
    if reference is not None:
        return {
            "durationMin": known_number(reference.get("durationMin")),
            "distanceKm": known_number(reference.get("distanceKm")),
            "estimated": False,
            "basis": "verified",
        }
    row = _unique_row(dataset, origin, destination)
    if row is not None and _estimated_row(row, transport_mode):
        return {
            "durationMin": known_number(row.get("durationMin")),
            "distanceKm": known_number(row.get("distanceKm")),
            "estimated": True,
            "basis": "matrixEstimate",
        }
    if use_coordinates and row is None:
        # Chỉ ước lượng khi matrix không có cặp; dòng bị loại vì nghi vấn thì không thay.
        return estimate_leg(_place_by_id(dataset, origin), _place_by_id(dataset, destination))
    return None


def route_reference(dataset, origin, destination, transport_mode=None):
    """Lấy chặng có hướng from/to; không suy ngược hoặc cộng khoảng cách từ tâm.

    Chỉ dùng bảng chuẩn dạng list. Bảng lồng 'destinations' hiện tại trong repo
    chưa có chặng giữa các cặp id, vì vậy hàm trả None cho dạng bảng đó.
    Nhiều dòng trùng cặp cũng chưa đủ rõ để chọn một dòng làm sự thật.
    Chỉ trả chặng đã xác minh; chặng ước lượng dùng route_estimate().
    """
    reference = _unique_row(dataset, origin, destination)
    if reference is None:
        return None
    source = str(reference.get("source", "")).casefold()
    if any(marker in source for marker in ("unverified", "provisional", "estimated")):
        return None
    verification = reference.get("verificationStatus")
    if verification is not None and str(verification).casefold() != "verified":
        return None
    evidence = reference.get("evidenceStatus")
    if evidence is not None and str(evidence).casefold() != "verified":
        return None
    route_status = str(reference.get("status", "")).casefold()
    if any(marker in route_status for marker in (
        "unverified", "provisional", "review", "estimated", "unknown", "no_data",
    )):
        return None
    if ("originReviewed" in reference or "destinationReviewed" in reference) and (
        reference.get("originReviewed") is not True
        or reference.get("destinationReviewed") is not True
    ):
        return None

    if not _profile_matches(reference, transport_mode):
        return None
    return reference
