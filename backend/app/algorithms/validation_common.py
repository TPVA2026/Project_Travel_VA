"""Hàm dùng chung cho các bộ kiểm tra M4, không gọi AI hay sửa dữ liệu."""

from math import isfinite

from pydantic import ValidationError

from app.schemas.candidate_plan import CandidatePlan
from app.schemas.travel_request import TravelRequest


ESTIMATED_TRAVEL_NOTE = (
    "Travel times are estimates, not measured routes. Allow extra time between stops."
)


def add_check(checks, status, code, path, message, *, estimated=False):
    """Thêm một kết quả có mã và vị trí để UI/M6 giải thích được lỗi.

    estimated=True đánh dấu kết luận dựa trên thời gian di chuyển ước lượng.
    """
    check = {"status": status, "code": code, "path": path, "message": message}
    if estimated:
        check["estimated"] = True
    checks.append(check)


def result_from_checks(checks):
    """Tổng hợp: có lỗi xác nhận > có dữ liệu chưa rõ > tất cả đạt.

    Kết quả có cờ estimated và notes khi có check dùng chặng ước lượng,
    để UI hiển thị ghi chú thay vì coi kế hoạch là chưa xác minh.
    """
    statuses = [check["status"] for check in checks]
    if "INFEASIBLE" in statuses:
        status = "INFEASIBLE"
    elif "UNVERIFIED" in statuses:
        status = "UNVERIFIED"
    else:
        status = "FEASIBLE"
    estimated = any(check.get("estimated") for check in checks)
    return {
        "status": status,
        "checks": checks,
        "reasons": [check for check in checks if check["status"] != "FEASIBLE"],
        "estimated": estimated,
        "notes": [{"code": "ESTIMATED_TRAVEL", "message": ESTIMATED_TRAVEL_NOTE}] if estimated else [],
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


def route_estimate(dataset, origin, destination, transport_mode=None):
    """Số đo chặng để kiểm tra lịch: đã xác minh trước, sau đó là ước lượng.

    Trả {durationMin, distanceKm, estimated, basis} hoặc None khi hoàn toàn
    không có số liệu. basis: 'verified' hoặc 'matrixEstimate'. Số đo vẫn có
    thể None khi dòng thiếu trường đó; bên gọi quyết định cách xử lý.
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
