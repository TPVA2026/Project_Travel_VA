
# backend/tests/test_requests.py

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

URL = "/api/v1/requests/validate"


@pytest.fixture
def valid_request():
    """Dữ liệu chuyến đi hợp lệ dùng chung cho các test."""
    return {
        "travelPeriod": {"month": "2026-12"},
        "durationDays": 2,
        "departureLocation": "Ho Chi Minh City",
        "travelers": {"count": 2},
        "budget": {
            "amount": 3000000,
            "currency": "VND",
            "scope": "group"
        }
    }


# TEST 1: Request hợp lệ
def test_valid_request(valid_request):
    response = client.post(URL, json=valid_request)

    assert response.status_code == 200

    data = response.json()
    assert data["valid"] is True
    assert data["data"]["durationDays"] == 2
    assert data["data"]["budget"]["amount"] == 3000000


# TEST 2: Thiếu budget
def test_missing_budget(valid_request):
    valid_request.pop("budget")

    response = client.post(URL, json=valid_request)

    assert response.status_code == 422
    assert "budget" in response.json()["detail"]["missing"]


# TEST 3: durationDays không hợp lệ
def test_invalid_duration(valid_request):
    valid_request["durationDays"] = -2

    response = client.post(URL, json=valid_request)

    assert response.status_code == 422


# TEST 4: Số người phải >= 1
def test_invalid_travelers(valid_request):
    valid_request["travelers"]["count"] = 0

    response = client.post(URL, json=valid_request)

    assert response.status_code == 422


# TEST 5: Ngân sách âm
def test_negative_budget(valid_request):
    valid_request["budget"]["amount"] = -100000

    response = client.post(URL, json=valid_request)

    assert response.status_code == 422


# TEST 6: Normalize khoảng trắng và currency
def test_normalization(valid_request):
    valid_request["departureLocation"] = "  Ho Chi Minh City  "
    valid_request["budget"]["currency"] = " vnd "

    response = client.post(URL, json=valid_request)

    assert response.status_code == 200

    data = response.json()["data"]
    assert data["departureLocation"] == "Ho Chi Minh City"
    assert data["budget"]["currency"] == "VND"


# TEST 7: Ngân sách bằng 0 vẫn hợp lệ theo schema
def test_zero_budget(valid_request):
    valid_request["budget"]["amount"] = 0

    response = client.post(URL, json=valid_request)

    assert response.status_code == 200
    assert response.json()["data"]["budget"]["amount"] == 0


# TEST 8: Ngày bắt đầu sau ngày kết thúc
def test_invalid_date_range(valid_request):
    valid_request["travelPeriod"] = {
        "startDate": "2026-12-20",
        "endDate": "2026-12-18"
    }

    response = client.post(URL, json=valid_request)

    assert response.status_code == 422


# TEST 9: JSON body không phải object
def test_invalid_body_type():
    response = client.post(URL, json=[1, 2, 3])

    assert response.status_code == 422


# TEST 10: additionalRequirements is optional, trimmed, and length-limited
def test_additional_requirements(valid_request):
    response = client.post(URL, json=valid_request)
    assert response.status_code == 200
    assert response.json()["data"]["additionalRequirements"] is None

    valid_request["additionalRequirements"] = "  Prefer taxis.  "
    response = client.post(URL, json=valid_request)
    assert response.status_code == 200
    assert response.json()["data"]["additionalRequirements"] == "Prefer taxis."

    valid_request["additionalRequirements"] = "   "
    response = client.post(URL, json=valid_request)
    assert response.status_code == 200
    assert response.json()["data"]["additionalRequirements"] is None

    valid_request["additionalRequirements"] = "x" * 501
    response = client.post(URL, json=valid_request)
    assert response.status_code == 422


# TEST 11: tripId and tripName are optional, trimmed, blank->None, and validated
def test_trip_id_and_trip_name_validation(valid_request):
    omitted = client.post(URL, json=valid_request)
    assert omitted.status_code == 200
    assert omitted.json()["data"]["tripId"] is None
    assert omitted.json()["data"]["tripName"] is None

    valid_request["tripId"] = "  trip_01-Hue  "
    valid_request["tripName"] = "  Autumn in Hue  "
    populated = client.post(URL, json=valid_request)
    assert populated.status_code == 200
    assert populated.json()["data"]["tripId"] == "trip_01-Hue"
    assert populated.json()["data"]["tripName"] == "Autumn in Hue"

    valid_request["tripId"] = "   "
    valid_request["tripName"] = "\t "
    cleared = client.post(URL, json=valid_request)
    assert cleared.status_code == 200
    assert cleared.json()["data"]["tripId"] is None
    assert cleared.json()["data"]["tripName"] is None

    valid_request["tripId"] = "invalid id!"
    valid_request["tripName"] = "Valid"
    assert client.post(URL, json=valid_request).status_code == 422

    valid_request["tripId"] = "valid-id"
    valid_request["tripName"] = "x" * 121
    assert client.post(URL, json=valid_request).status_code == 422


# TEST 12: mustVisitLocations normalization, validation, and backwards compatibility
def test_must_visit_locations_endpoint_validation(valid_request):
    # Omitting preferences keeps preferences=None (backwards compatible)
    omitted = client.post(URL, json=valid_request)
    assert omitted.status_code == 200
    assert omitted.json()["data"]["preferences"] is None

    # Omitting mustVisitLocations inside preferences defaults to []
    valid_request["preferences"] = {"destination": "Lâm Đồng"}
    no_must_visit = client.post(URL, json=valid_request)
    assert no_must_visit.status_code == 200
    assert no_must_visit.json()["data"]["preferences"]["mustVisitLocations"] == []

    # List normalization: trim, drop empty, case-insensitive dedup
    valid_request["preferences"] = {
        "destination": "Lâm Đồng",
        "mustVisitLocations": ["  Hồ Xuân Hương ", "Chợ Đà Lạt", "hồ xuân hương", ""],
    }
    res_list = client.post(URL, json=valid_request)
    assert res_list.status_code == 200
    assert res_list.json()["data"]["preferences"]["mustVisitLocations"] == [
        "Hồ Xuân Hương",
        "Chợ Đà Lạt",
    ]

    # Comma/newline string normalization
    valid_request["preferences"]["mustVisitLocations"] = "Hồ Xuân Hương, Ga Đà Lạt"
    res_str = client.post(URL, json=valid_request)
    assert res_str.status_code == 200
    assert res_str.json()["data"]["preferences"]["mustVisitLocations"] == [
        "Hồ Xuân Hương",
        "Ga Đà Lạt",
    ]

    # Rejects non-string item in list
    valid_request["preferences"]["mustVisitLocations"] = ["Hồ Xuân Hương", 123]
    assert client.post(URL, json=valid_request).status_code == 422

    # Rejects > 10 items
    valid_request["preferences"]["mustVisitLocations"] = [f"Place {i}" for i in range(11)]
    assert client.post(URL, json=valid_request).status_code == 422

    # Rejects item > 120 chars
    valid_request["preferences"]["mustVisitLocations"] = ["x" * 121]
    assert client.post(URL, json=valid_request).status_code == 422
