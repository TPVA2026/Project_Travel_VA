import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.services.input_service import request_problems, validate_travel_request

EXAMPLES = Path(__file__).resolve().parent / "fixtures"


def _load(name: str):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def test_valid_date_request_parses():
    request = validate_travel_request(_load("sampleRequest.json"))
    assert request.duration_days == 3
    assert request.budget.scope == "group"
    assert request.limits is not None
    assert request.limits.applies_to == "daily"
    assert request.travelers.count == 2


def test_valid_month_request_parses():
    request = validate_travel_request(_load("sampleRequestMonth.json"))
    assert request.budget.scope == "perPerson"
    assert request.travel_period.month == "2026-12"
    assert request.limits is None


def test_normalize_trims_text_and_currency():
    raw = _load("sampleRequest.json")
    raw["departureLocation"] = "  Hanoi  "
    raw["budget"]["currency"] = " vnd "
    raw["preferences"]["destination"] = "  Hue "
    raw["preferences"]["transportation"] = [" taxi ", " ", "walking"]
    raw["preferences"]["dining"]["avoid"] = [" spicy "]
    request = validate_travel_request(raw)
    assert request.departure_location == "Hanoi"
    assert request.budget.currency == "VND"
    assert request.preferences.destination == "Hue"
    assert request.preferences.transportation == ["taxi", "walking"]
    assert request.preferences.dining.avoid == ["spicy"]


def test_invalid_numbers_and_budget_type_name_the_field():
    month = _load("sampleRequestMonth.json")
    month["budget"]["amount"] = -1
    with pytest.raises(ValidationError) as negative:
        validate_travel_request(month)
    assert any(err["loc"][-1] == "amount" and "0" in err["msg"] for err in negative.value.errors())

    month["budget"]["amount"] = 1000
    month["budget"]["scope"] = "trip"
    with pytest.raises(ValidationError) as scope:
        validate_travel_request(month)
    assert any(err["loc"][-1] == "scope" for err in scope.value.errors())

    month["budget"]["scope"] = "group"
    month["durationDays"] = 0
    month["travelers"]["count"] = 0
    with pytest.raises(ValidationError) as counts:
        validate_travel_request(month)
    fields = {err["loc"][-1] for err in counts.value.errors()}
    assert "durationDays" in fields or "duration_days" in fields
    assert "count" in fields


def test_missing_fields_are_named_and_not_invented():
    body = {"durationDays": 2}
    with pytest.raises(ValidationError) as exc:
        validate_travel_request(body)
    report = request_problems(body, exc.value)
    assert report["missing"] == [
        "travelPeriod",
        "departureLocation",
        "travelers",
        "budget",
    ]
    assert report["conflicts"] == []
    assert "Choose travel dates or a month." in report["messages"]
    assert "amount" not in report["missing"]


def test_conflicting_constraints_have_a_clear_message():
    both = _load("invalidRequests.json")
    dates_and_month = next(case["body"] for case in both if case["id"] == "dates-and-month")
    with pytest.raises(ValidationError) as exc:
        validate_travel_request(dates_and_month)
    report = request_problems(dates_and_month, exc.value)
    assert report["missing"] == []
    assert report["conflicts"] == ["Choose travel dates or a month, not both."]

    span = next(case["body"] for case in both if case["id"] == "duration-disagrees-with-dates")
    with pytest.raises(ValidationError) as span_exc:
        validate_travel_request(span)
    span_report = request_problems(span, span_exc.value)
    assert span_report["missing"] == []
    assert "durationDays" in span_report["conflicts"][0]


def test_additional_requirements_are_optional_and_trimmed():
    raw = _load("sampleRequest.json")
    request = validate_travel_request(raw)
    assert request.additional_requirements is None

    raw["additionalRequirements"] = "  We prefer taxis and short walks.  "
    request = validate_travel_request(raw)
    assert request.additional_requirements == "We prefer taxis and short walks."
    dumped = request.model_dump(mode="json", by_alias=True)
    assert dumped["additionalRequirements"] == "We prefer taxis and short walks."
    assert "additional_requirements" not in dumped


def test_blank_additional_requirements_are_omitted():
    raw = _load("sampleRequest.json")
    for value in ("", "   ", "\n\t"):
        raw["additionalRequirements"] = value
        request = validate_travel_request(raw)
        assert request.additional_requirements is None


def test_additional_requirements_reject_text_over_500_characters():
    raw = _load("sampleRequest.json")
    raw["additionalRequirements"] = "x" * 501
    with pytest.raises(ValidationError) as exc:
        validate_travel_request(raw)
    errors = exc.value.errors()
    assert any(
        err["loc"][-1] in {"additionalRequirements", "additional_requirements"}
        and "500" in err["msg"]
        for err in errors
    )

    raw["additionalRequirements"] = "x" * 500
    request = validate_travel_request(raw)
    assert request.additional_requirements == "x" * 500


def test_valid_request_round_trips_camel_case():
    raw = _load("sampleRequest.json")
    dumped = validate_travel_request(raw).model_dump(mode="json", by_alias=True)
    assert dumped["durationDays"] == raw["durationDays"]
    assert dumped["travelPeriod"]["startDate"] == "2026-11-12"
    assert dumped["budget"]["currency"] == "VND"
    assert "duration_days" not in dumped


def test_trip_id_and_trip_name_are_optional_trimmed_and_validated():
    raw = _load("sampleRequest.json")
    omitted = validate_travel_request(raw)
    assert omitted.trip_id is None
    assert omitted.trip_name is None

    raw["tripId"] = "  trip-hue_2026  "
    raw["tripName"] = "  Hue Heritage Weekend  "
    populated = validate_travel_request(raw)
    assert populated.trip_id == "trip-hue_2026"
    assert populated.trip_name == "Hue Heritage Weekend"
    dumped = populated.model_dump(mode="json", by_alias=True)
    assert dumped["tripId"] == "trip-hue_2026"
    assert dumped["tripName"] == "Hue Heritage Weekend"
    assert "trip_id" not in dumped
    assert "trip_name" not in dumped

    for blank in ("", "   ", "\n\t"):
        raw["tripId"] = blank
        raw["tripName"] = blank
        cleared = validate_travel_request(raw)
        assert cleared.trip_id is None
        assert cleared.trip_name is None

    for bad_id in ("trip hue", "trip@1", "x" * 101):
        raw["tripId"] = bad_id
        raw["tripName"] = "Valid Name"
        with pytest.raises(ValidationError):
            validate_travel_request(raw)

    raw["tripId"] = "trip_ok"
    raw["tripName"] = "x" * 121
    with pytest.raises(ValidationError):
        validate_travel_request(raw)

    raw["tripName"] = "x" * 120
    assert validate_travel_request(raw).trip_name == "x" * 120


def test_must_visit_locations_normalization_and_validation():
    raw = _load("sampleRequestMonth.json")
    without_prefs = {k: v for k, v in raw.items() if k != "preferences"}
    omitted_prefs = validate_travel_request(without_prefs)
    assert omitted_prefs.preferences is None
    assert omitted_prefs.model_dump(mode="json", by_alias=True)["preferences"] is None

    # Existing preferences without mustVisitLocations defaults to []
    defaulted = validate_travel_request(raw)
    assert defaulted.preferences is not None
    assert defaulted.preferences.must_visit_locations == []

    # List normalization: trim, skip blank, case-insensitive dedup preserving first-seen casing & order
    raw["preferences"] = {
        "destination": "Lâm Đồng",
        "mustVisitLocations": ["  Hồ Xuân Hương ", "Chợ Đà Lạt", "hồ xuân hương", ""],
    }
    parsed = validate_travel_request(raw)
    assert parsed.preferences.must_visit_locations == ["Hồ Xuân Hương", "Chợ Đà Lạt"]
    dumped = parsed.model_dump(mode="json", by_alias=True)
    assert dumped["preferences"]["mustVisitLocations"] == ["Hồ Xuân Hương", "Chợ Đà Lạt"]
    assert "must_visit_locations" not in dumped["preferences"]

    # Comma / newline string normalization
    raw["preferences"]["mustVisitLocations"] = "Hồ Xuân Hương, Ga Đà Lạt\nhồ xuân hương,  "
    assert validate_travel_request(raw).preferences.must_visit_locations == [
        "Hồ Xuân Hương",
        "Ga Đà Lạt",
    ]

    # None normalizes to []
    raw["preferences"]["mustVisitLocations"] = None
    assert validate_travel_request(raw).preferences.must_visit_locations == []

    # Non-string list items are kept so Pydantic raises ValidationError
    raw["preferences"]["mustVisitLocations"] = ["Hồ Xuân Hương", 123]
    with pytest.raises(ValidationError):
        validate_travel_request(raw)

    # Rejects > 10 items; allows exactly 10 items
    raw["preferences"]["mustVisitLocations"] = [f"Place {i}" for i in range(10)]
    assert len(validate_travel_request(raw).preferences.must_visit_locations) == 10

    raw["preferences"]["mustVisitLocations"] = [f"Place {i}" for i in range(11)]
    with pytest.raises(ValidationError):
        validate_travel_request(raw)

    # Rejects item > 120 chars; allows exactly 120 chars
    raw["preferences"]["mustVisitLocations"] = ["x" * 120]
    assert validate_travel_request(raw).preferences.must_visit_locations == ["x" * 120]

    raw["preferences"]["mustVisitLocations"] = ["x" * 121]
    with pytest.raises(ValidationError):
        validate_travel_request(raw)


@pytest.mark.parametrize(
    "case",
    _load("invalidRequests.json"),
    ids=lambda case: case["id"],
)
def test_invalid_requests_are_rejected(case):
    with pytest.raises(ValidationError):
        validate_travel_request(case["body"])
