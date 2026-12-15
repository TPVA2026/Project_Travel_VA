"""M4 review (2026-12-15): budget warning text, safe rounding, budget scope, swap price."""

from copy import deepcopy

import pytest

from app.algorithms.constraint_conflict import summarize_conflicts
from app.algorithms.cost_validator import evaluate_candidate_costs
from app.algorithms.feasibility import evaluate_feasibility
from app.algorithms.stop_change import revalidate_stop_change
from app.algorithms.user_messages import budget_fix_options, budget_fix_text


def _ranged_ticket(case, low, high):
    """The first attraction gets a published range; its midpoint is the planning price."""
    request, plan, dataset, costs = deepcopy(case)
    dataset["attractions"][0].update(
        priceType="RANGE", priceRangeVnd={"min": low, "max": high, "scope": "perPerson"})
    plan["days"][0]["activities"][0]["estimatedCostVnd"] = (low + high) / 2
    return request, plan, dataset, costs


def test_budget_warning_is_english_and_states_the_possible_overrun(m4_case):
    # Midpoint total 460 fits the 500 budget; at the highest price the total is 560.
    result = evaluate_candidate_costs(*_ranged_ticket(m4_case, 80, 180))
    assert result["status"] == "FEASIBLE"
    assert result["budgetWarning"] == (
        "At the highest listed prices, this trip could go over your budget by about 60 VND.")


def test_no_budget_warning_when_the_highest_prices_still_fit(m4_case):
    # Highest total is exactly the budget: 150 x 2 + meal 100 + transport 100 = 500.
    result = evaluate_candidate_costs(*_ranged_ticket(m4_case, 50, 150))
    assert result["costRange"]["max"] == 500
    assert result["budgetWarning"] is None


def test_no_budget_warning_next_to_a_confirmed_overrun(m4_case):
    request, plan, dataset, costs = _ranged_ticket(m4_case, 80, 180)
    request["budget"]["amount"] = 300
    result = evaluate_candidate_costs(request, plan, dataset, costs)
    assert result["status"] == "INFEASIBLE" and result["budgetWarning"] is None


def test_raise_budget_advice_is_never_less_than_the_overrun():
    cost = {"status": "INFEASIBLE", "budget": 5_000_000, "known_total": 6_240_000}
    text = budget_fix_text(budget_fix_options(cost))
    assert text == "Raise your budget by at least 1.3 million VND."


def test_hotel_price_cap_is_never_rounded_above_what_fits():
    cost = {"status": "INFEASIBLE", "budget": 3_000_000, "known_total": 3_740_000,
            "breakdown": {"accommodation": 2_000_000}}
    text = budget_fix_text(budget_fix_options(
        cost, {"durationDays": 2}, {"hotelId": "H1"}, {"hotels": [{"id": "H1", "name": "Stay"}]}))
    # 2,000,000 - 740,000 = 1,260,000 per night at most.
    assert "at most 1.2 million VND per night" in text


def test_cheaper_hotel_uses_the_representative_price():
    hotels = [{"id": "H1", "destinationId": "D", "name": "Stay", "pricePerRoomNightVnd": 900_000},
              {"id": "H2", "destinationId": "D", "name": "Range Inn", "priceType": "RANGE",
               "priceRangeVnd": {"min": 300_000, "max": 500_000}}]
    cost = {"status": "INFEASIBLE", "budget": 1_000_000, "known_total": 1_400_000,
            "breakdown": {"accommodation": 900_000}}
    options = budget_fix_options(cost, {"durationDays": 2}, {"hotelId": "H1"}, {"hotels": hotels})
    hotel = next(o for o in options if o["action"] == "CHEAPER_HOTEL")
    assert hotel["alternatives"] == [{"hotelId": "H2", "name": "Range Inn",
                                      "pricePerRoomNightVnd": 400_000, "stayCostVnd": 400_000}]


def test_budget_relaxation_uses_the_unit_of_the_request_field(m4_case):
    request, plan, dataset, costs = deepcopy(m4_case)
    dataset["attractions"][0]["priceVnd"] = 1_000_000
    plan["days"][0]["activities"][0]["estimatedCostVnd"] = 1_000_000
    request["budget"] = {"amount": 500_000, "currency": "VND", "scope": "perPerson"}
    evaluation = evaluate_feasibility(request, plan, dataset, costs)
    result = summarize_conflicts([{"planId": "p1", "evaluation": evaluation}])

    change = result["adjustOptions"][0]["changes"][0]
    assert change["from"] == 500_000 and change["scope"] == "perPerson"
    # Applying the suggested value to budget.amount makes the plan feasible,
    # and does not ask for a whole-group amount per person.
    request["budget"]["amount"] = change["to"]
    assert change["to"] == 1_010_000
    assert evaluate_feasibility(request, plan, dataset, costs)["status"] == "FEASIBLE"
    assert "1 million VND (500,000 VND per person)" in result["userMessage"]


@pytest.mark.parametrize("price_fields, expected", [
    ({"priceType": "FROM", "priceVnd": 90, "priceRangeVnd": {"min": 60, "max": None}}, 60),
    ({"priceType": "RANGE", "priceVnd": None, "priceRangeVnd": {"min": 40, "max": 80}}, 60),
])
def test_swapped_stop_uses_the_same_price_as_the_cost_check(m4_case, price_fields, expected):
    request, plan, dataset, costs = deepcopy(m4_case)
    dataset["attractions"].append({"id": "s2", "priceScope": "perPerson",
                                   "openingHours": "07:00 - 17:30", **price_fields})
    dataset["travel_matrix"].append({"from": "s2", "to": "r1", "durationMin": 20, "distanceKm": 5})
    result = revalidate_stop_change(
        request, plan, {"dayNumber": 1, "activityId": "a1", "newPlaceId": "s2"}, dataset, costs)
    activity = result["plan"]["days"][0]["activities"][0]
    assert (activity["estimatedCostVnd"], activity["costStatus"]) == (expected, "KNOWN")
    assert result["evaluation"]["components"]["cost"]["missing_costs"] == []
    assert result["status"] == "FEASIBLE"
