"""M3 planning price and accommodation regressions.

Covers the proposed representative-price rules without assuming M2/M4's
unapproved global data migration has already happened.
"""
import pytest

from app.services.ai.planning_price import planning_price, planning_cost_status
from app.services.ai.itinerary_generator import check_accommodation
from app.services.ai.prompt_templates import _place_for_prompt, _hotel_for_prompt


@pytest.mark.parametrize(("record", "dining", "expected"), [
    ({"priceType": "FIXED", "priceVnd": 50000}, False, 50000),
    ({"priceType": "RANGE", "priceRangeVnd": {"min": 30000, "max": 70000}}, False, 50000),
    ({"priceType": "FROM", "priceRangeVnd": {"min": 100000}}, False, 100000),
    ({"priceVnd": 0}, False, 0),
    ({"priceType": "FREE"}, False, 0),
    ({"priceVnd": None}, False, None),
    ({"avgPricePerPersonVnd": 60000}, True, 60000),
    ({"planningPriceVnd": 45000, "priceVnd": 50000}, False, 45000),
])
def test_representative_planning_price(record, dining, expected):
    assert planning_price(record, dining=dining) == expected
    status = planning_cost_status(record, dining=dining)
    if expected is None:
        assert status == "NO_DATA"
    else:
        assert status == "KNOWN"


@pytest.mark.parametrize("record", [
    {"avgPricePerPersonVnd": 0, "minimumDiningPlanningPriceVnd": 50000},
    {"avgPricePerPersonVnd": 17500, "minimumDiningPlanningPriceVnd": 50000},
    {"priceType": "FREE", "minimumDiningPlanningPriceVnd": 50000},
])
def test_dining_planning_price_has_unverified_50k_floor(record):
    assert planning_price(record, dining=True) == 50000
    assert planning_cost_status(record, dining=True) == "UNVERIFIED"


def test_missing_dining_price_stays_unknown_even_with_floor_policy():
    record = {"avgPricePerPersonVnd": None, "minimumDiningPlanningPriceVnd": 50000}
    assert planning_price(record, dining=True) is None
    assert planning_cost_status(record, dining=True) == "NO_DATA"


def test_dining_price_above_floor_keeps_its_amount():
    record = {"avgPricePerPersonVnd": 75000, "minimumDiningPlanningPriceVnd": 50000}
    assert planning_price(record, dining=True) == 75000
    assert planning_cost_status(record, dining=True) == "KNOWN"


def test_unmarked_synthetic_dining_price_keeps_its_unit_test_value():
    record = {"avgPricePerPersonVnd": 50}
    assert planning_price(record, dining=True) == 50
    assert planning_cost_status(record, dining=True) == "KNOWN"


def test_prompt_carries_price_range_and_scope():
    place = {
        "id": "R",
        "name": "Restaurant",
        "priceType": "RANGE",
        "priceRangeVnd": {"min": 30000, "max": 70000},
        "priceScope": "perPerson",
    }
    result = _place_for_prompt(place, dining=True)
    assert result["planningPriceVnd"] == 50000
    assert result["priceRangeVnd"] == place["priceRangeVnd"]
    assert result["priceScope"] == "perPerson"


def test_multiday_hotel_selection_required_only_when_supported():
    plan = {"destinationId": "VN_48", "hotelId": None, "days": [{}, {}]}
    request = {"durationDays": 2}
    context = {"hotels": [{"id": "H1", "destinationId": "VN_48"}]}
    assert check_accommodation(plan, request, context)
    assert not check_accommodation({**plan, "hotelId": "H1"}, request, context)
    assert not check_accommodation(plan, request, {"hotels": []})
    assert not check_accommodation(plan, {"durationDays": 1}, context)
    assert not check_accommodation(
        plan,
        {"durationDays": 2, "preferences": {"accommodation": "none"}},
        context,
    )


def test_hotel_prompt_uses_representative_price():
    hotel = {
        "id": "H",
        "pricePerRoomNightVnd": 300000,
        "priceType": "FIXED",
        "priceScope": "group",
    }
    assert _hotel_for_prompt(hotel)["planningPriceVnd"] == 300000


def test_estimated_numeric_price_is_usable_for_planning():
    record = {"priceVnd": 50000, "priceStatus": "ESTIMATED"}
    assert planning_price(record) == 50000
    assert planning_cost_status(record) == "KNOWN"


def test_missing_price_never_becomes_free():
    assert planning_price({"priceType": "RANGE", "priceRangeVnd": {"min": None, "max": None}}) is None
    assert planning_cost_status({"priceVnd": None}) == "NO_DATA"


def test_multiday_hotel_validation_is_independent_of_price_status():
    plan = {"destinationId": "VN_48", "hotelId": None, "days": [{}, {}]}
    request = {"durationDays": 2}
    context = {"hotels": [{"id": "HOTEL_1", "destinationId": "VN_48", "priceStatus": "ESTIMATED"}]}
    assert check_accommodation(plan, request, context)
    plan["hotelId"] = "HOTEL_1"
    assert check_accommodation(plan, request, context) == []


def test_opening_hours_checked_after_m2_normalization():
    from app.services.ai.opening_hours import check_activity_hours

    place = {"openingHours": "07:00 - 17:30"}
    inside = {"placeId": "A", "startTime": "09:00", "endTime": "10:00"}
    outside = {"placeId": "A", "startTime": "06:30", "endTime": "07:30"}

    assert check_activity_hours(inside, place) is None
    assert check_activity_hours(outside, place) is not None


def test_existing_plan_may_conservatively_report_no_data():
    """Older incomplete plans must reach M4 budget evaluation instead of HTTP 422."""
    from app.services.ai.itinerary_generator import check_grounding

    context = {
        "destinations": [{"id": "D"}],
        "attractions": [{"id": "A", "destinationId": "D", "priceVnd": 50000}],
        "dining": [],
        "travelMatrix": [],
    }
    plan = {
        "destinationId": "D",
        "hotelId": None,
        "days": [{
            "dayNumber": 1,
            "activities": [{
                "activityId": "a1",
                "placeId": "A",
                "type": "sightseeing",
                "startTime": "09:00",
                "endTime": "10:00",
                "estimatedCostVnd": None,
                "costStatus": "NO_DATA",
            }],
            "travelLegs": [],
        }],
    }
    assert check_grounding(plan, context) == []
