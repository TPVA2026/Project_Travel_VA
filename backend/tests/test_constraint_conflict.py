"""M4-10: when no plan is feasible, explain the conflict and offer concrete relaxations."""

from copy import deepcopy

import pytest

from app.algorithms.constraint_conflict import attach_constraint_conflict, summarize_conflicts
from app.algorithms.feasibility import evaluate_feasibility


def _evaluate(case, *, budget=None, travel_limit=None, plan_id="p1", opening=None):
    request, plan, dataset, costs = deepcopy(case)
    if budget is not None:
        request["budget"]["amount"] = budget
    if travel_limit is not None:
        request["limits"] = {"maxTravelTimeMinutes": travel_limit, "appliesTo": "betweenActivities"}
    if opening is not None:
        dataset["attractions"][0]["opening_hours"] = opening
    plan["planId"] = plan_id
    return {"planId": plan_id, "evaluation": evaluate_feasibility(request, plan, dataset, costs)}


def test_feasible_or_unverified_plan_means_no_conflict(m4_case):
    over_budget = _evaluate(m4_case, budget=300, plan_id="over")
    assert summarize_conflicts([over_budget, _evaluate(m4_case, plan_id="ok")]) is None
    request, plan, dataset, _ = deepcopy(m4_case)
    unverified = {"planId": "u", "evaluation": evaluate_feasibility(request, plan, dataset)}
    assert unverified["evaluation"]["status"] == "UNVERIFIED"
    assert summarize_conflicts([over_budget, unverified]) is None
    assert summarize_conflicts([]) is None
    assert summarize_conflicts([{"planId": "x", "evaluation": None}]) is None


def test_all_plans_over_budget(m4_case):
    # Known cost: tickets 200 + meal 100 + transport 100 = 400 VND for the group.
    plans = [_evaluate(m4_case, budget=300, plan_id="a"), _evaluate(m4_case, budget=300, plan_id="b")]
    result = summarize_conflicts(plans)
    assert result["status"] == "NO_FEASIBLE_PLAN" and result["askUser"] is True
    assert result["conflicts"] == [{
        "constraint": "BUDGET", "requested": 300, "closestPlanValue": 400, "closestPlanId": "a",
        "gap": 100, "atLeast": False, "plansAffected": 2,
    }]
    option = result["adjustOptions"][0]
    assert option["resolvesPlan"] is True
    assert option["changes"] == [{"constraint": "BUDGET", "field": "budget.amount",
                                  "from": 300, "to": 10_000, "atLeast": False}]
    assert "Choose which requirement" in result["userMessage"]
    assert result["planIssues"] == []


def test_travel_limit_too_tight(m4_case):
    result = summarize_conflicts([_evaluate(m4_case, travel_limit=10)])
    assert result["conflicts"] == [{
        "constraint": "TRAVEL_LIMIT", "field": "maxTravelTimeMinutes", "requested": 10,
        "closestPlanValue": 20, "closestPlanId": "p1", "gap": 10, "estimated": False,
        "plansAffected": 1,
    }]
    assert result["adjustOptions"][0]["changes"] == [{
        "constraint": "TRAVEL_LIMIT", "field": "limits.maxTravelTimeMinutes",
        "from": 10, "to": 20, "estimated": False}]
    assert "20 minutes of travel, above your 10-minute limit" in result["userMessage"]


def test_mixed_conflicts_and_option_order(m4_case):
    both = _evaluate(m4_case, budget=300, travel_limit=10, plan_id="both")
    budget_only = _evaluate(m4_case, budget=300, plan_id="budget")
    result = summarize_conflicts([both, budget_only])
    assert {c["constraint"] for c in result["conflicts"]} == {"BUDGET", "TRAVEL_LIMIT"}
    # The plan needing one change comes before the plan needing two.
    assert [o["planId"] for o in result["adjustOptions"]] == ["budget", "both"]
    assert len(result["adjustOptions"][1]["changes"]) == 2


def test_other_violations_are_plan_issues_not_relaxations(m4_case):
    """Closed at that time: relaxing budget alone would not make the plan pass."""
    result = summarize_conflicts([_evaluate(m4_case, budget=300, opening="10:00 - 17:00")])
    option = result["adjustOptions"][0]
    assert option["resolvesPlan"] is False
    assert result["planIssues"][0]["codes"] == ["OUTSIDE_OPENING_HOURS"]
    assert result["planIssues"][0]["fixes"][0]["fixSuggestion"]


def test_only_plan_issues_do_not_ask_the_user(m4_case):
    result = summarize_conflicts([_evaluate(m4_case, opening="10:00 - 17:00")])
    assert result["conflicts"] == [] and result["adjustOptions"] == []
    assert result["askUser"] is False
    assert "need to be adjusted" in result["userMessage"]


def test_missing_costs_make_the_budget_gap_a_lower_bound(m4_case):
    request, plan, dataset, _ = deepcopy(m4_case)
    request["budget"]["amount"] = 250  # Activities alone (300) exceed it; transport unknown.
    item = {"planId": "p1", "evaluation": evaluate_feasibility(request, plan, dataset)}
    assert item["evaluation"]["status"] == "INFEASIBLE"
    conflict = summarize_conflicts([item])["conflicts"][0]
    assert conflict["atLeast"] is True
    assert "at least" in summarize_conflicts([item])["userMessage"]


def test_attach_adds_block_only_when_nothing_is_shown(m4_case):
    hidden = _evaluate(m4_case, budget=300)
    result = attach_constraint_conflict({"candidates": [hidden], "status": "INFEASIBLE"})
    assert result["constraintConflict"]["status"] == "NO_FEASIBLE_PLAN"
    assert result["primaryHidden"] is True
    shown = attach_constraint_conflict({"candidates": [hidden, _evaluate(m4_case, plan_id="ok")]})
    assert "constraintConflict" not in shown and "primaryHidden" not in shown


@pytest.mark.parametrize("budget", [300, 399])
def test_budget_suggestion_is_never_below_what_is_needed(m4_case, budget):
    change = summarize_conflicts([_evaluate(m4_case, budget=budget)])["adjustOptions"][0]["changes"][0]
    assert change["to"] >= 400
