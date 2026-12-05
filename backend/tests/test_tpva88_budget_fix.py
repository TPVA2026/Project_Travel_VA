"""TPVA-88: an over-budget plan names what to change and how much it saves."""

from app.algorithms.feasibility import evaluate_feasibility
from app.algorithms.presentation import presentation
from app.algorithms.user_messages import budget_fix_options, budget_text


def over_budget_case():
    request = {"durationDays": 4}
    plan = {"hotelId": "H1", "days": [{"activities": [
        {"activityId": "a1", "placeId": "P1"},
        {"activityId": "a2", "placeId": "P2"},
        {"activityId": "a3", "placeId": "P3"},
    ]}]}
    dataset = {
        "hotels": [
            {"id": "H1", "name": "Hotel One", "destinationId": "D", "pricePerRoomNightVnd": 500_000},
            {"id": "H2", "name": "Hotel Two", "destinationId": "D", "pricePerRoomNightVnd": 300_000},
            {"id": "H3", "name": "Hotel Three", "destinationId": "D", "pricePerRoomNightVnd": 450_000},
            {"id": "H4", "name": "Elsewhere", "destinationId": "X", "pricePerRoomNightVnd": 100_000},
        ],
        "attractions": [{"id": "P1", "nameEn": "Museum"}, {"id": "P2", "nameEn": "Boat"},
                        {"id": "P3", "nameEn": "Garden"}],
    }
    cost = {"status": "INFEASIBLE", "budget": 4_000_000, "known_total": 5_200_000,
            "breakdown": {"accommodation": 3_000_000, "activities": 1_500_000},
            "costEvidence": [
                {"activityId": "a3", "category": "activities", "knownGroupAmountVnd": 100_000},
                {"activityId": "a1", "category": "activities", "knownGroupAmountVnd": 800_000},
                {"activityId": "a2", "category": "activities", "knownGroupAmountVnd": 600_000},
            ]}
    return cost, request, plan, dataset


def test_options_name_hotel_activities_and_savings():
    options = budget_fix_options(*over_budget_case())

    assert [o["action"] for o in options] == [
        "CHEAPER_HOTEL", "DROP_ACTIVITIES", "DROP_NIGHT", "RAISE_BUDGET"]
    hotel, activities, night, raise_budget = options
    # 2 rooms x 3 nights; the stay must fit 3,000,000 - 1,200,000.
    assert hotel["maxPerNightVnd"] == 600_000
    assert [a["hotelId"] for a in hotel["alternatives"]] == ["H2"]
    assert hotel["alternatives"][0]["stayCostVnd"] == 1_800_000
    assert [a["name"] for a in activities["activities"]] == ["Museum", "Boat"]
    assert activities["savingVnd"] == 1_400_000 and activities["coversOverBudget"]
    assert night["savingVnd"] == 1_000_000 and not night["coversOverBudget"]
    assert raise_budget == {"action": "RAISE_BUDGET", "budgetIncreaseVnd": 1_200_000,
                            "savingVnd": None, "coversOverBudget": True}


def test_fix_text_uses_the_options_that_cover_the_overrun():
    message, fix = budget_text(*over_budget_case())
    assert message.startswith("This plan is over budget by 1.2 million VND")
    assert fix == ("Switch from Hotel One to Hotel Two (300,000 VND per room night), "
                   "or drop Museum, Boat (saves 1.4 million VND).")


def test_fix_text_when_no_single_change_is_enough():
    cost, request, plan, dataset = over_budget_case()
    cost["breakdown"] = {"activities": 100_000}
    cost["costEvidence"] = cost["costEvidence"][:1]
    _, fix = budget_text(cost, request, plan, dataset)
    assert fix == ("Raise your budget by at least 1.2 million VND; drop Garden "
                   "(saves 100,000 VND) would help but is not enough.")


def test_no_options_unless_over_budget():
    cost, request, plan, dataset = over_budget_case()
    cost["status"] = "UNVERIFIED"
    assert budget_fix_options(cost, request, plan, dataset) == []


def test_infeasible_plan_carries_reason_and_options_to_presentation(m4_case):
    request, plan, dataset, supplemental = m4_case
    request["budget"]["amount"] = 250  # known: tickets 200 + meal 100 + transport 100
    dataset["attractions"][0]["nameEn"] = "Imperial City"

    evaluation = evaluate_feasibility(request, plan, dataset, supplemental)
    budget = next(c for c in evaluation["checks"] if c["code"] == "BUDGET")

    assert evaluation["status"] == "INFEASIBLE"
    assert budget["userMessage"].startswith("This plan is over budget by 150 VND")
    assert budget["fixSuggestion"] == "Drop Imperial City (saves 200 VND)."
    assert [o["action"] for o in budget["fixOptions"]] == ["DROP_ACTIVITIES", "RAISE_BUDGET"]

    shown = presentation(evaluation)
    assert shown["display"] == "HIDDEN"
    fix = next(f for f in shown["fixes"] if f["code"] == "BUDGET")
    assert fix["fixOptions"] == budget["fixOptions"]
    # Every hidden plan says why.
    assert all(f["userMessage"] for f in shown["fixes"])
