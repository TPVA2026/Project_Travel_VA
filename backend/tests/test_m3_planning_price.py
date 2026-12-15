"""M3 planning price and accommodation regressions.

Covers the proposed representative-price rules without assuming M2/M4's
unapproved global data migration has already happened.
"""
import pytest

from app.services.ai.planning_price import planning_price, planning_cost_status
from app.services.ai.itinerary_generator import check_accommodation
from app.services.ai.prompt_templates import _place_for_prompt


@pytest.mark.parametrize(("record", "dining", "expected"), [
    ({"priceType": "FIXED", "priceVnd": 50000}, False, 50000),
    ({"priceType": "RANGE", "priceRangeVnd": {"min": 30000, "max": 70000}}, False, 50000),
    ({"priceType": "FROM", "priceRangeVnd": {"min": 100000}}, False, 100000),
    ({"priceVnd": 0}, False, 0),
    ({"priceVnd": None}, False, None),
    ({"avgPricePerPersonVnd": 60000}, True, 60000),
    ({"planningPriceVnd": 45000, "priceVnd": 50000}, False, 45000),
])
def test_representative_planning_price(record, dining, expected):
    assert planning_price(record, dining=dining) == expected
    status = planning_cost_status(record, dining=dining)
    if expected is None:
        assert status == "NO_DATA"
    elif record.get("priceType") in ("RANGE", "FROM") and not record.get("planningPriceVnd"):
        assert status == "UNVERIFIED"
    else:
        assert status == "KNOWN"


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
