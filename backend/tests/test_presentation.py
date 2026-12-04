"""M4-5: an INFEASIBLE plan is never shown next to plans that passed."""

from app.algorithms.presentation import presentation, primary_candidate, repair_fixes
from app.services.ai.repair_service import select_repair_feedback


def infeasible(*checks):
    return {"status": "INFEASIBLE", "reasons": list(checks)}


TIME_CHECK = {
    "status": "INFEASIBLE", "code": "OUTSIDE_OPENING_HOURS", "path": "days[0].activities[0]",
    "message": "dev text", "userMessage": "Khai Dinh Tomb opens at 07:00, but this visit starts at 06:30.",
    "fixSuggestion": "Move the visit to start at 07:00 or later.",
}
UNKNOWN_CHECK = {"status": "UNVERIFIED", "code": "BUDGET", "path": "budget", "message": "m",
                 "userMessage": "Some prices are unknown."}


def test_feasible_and_unverified_plans_stay_in_main_list():
    assert presentation({"status": "FEASIBLE", "reasons": []}) == {"display": "MAIN"}
    assert presentation({"status": "UNVERIFIED", "reasons": [UNKNOWN_CHECK]}) == {"display": "MAIN"}
    assert presentation(None) == {"display": "MAIN"}


def test_infeasible_plan_is_hidden_with_its_fixes():
    result = presentation(infeasible(TIME_CHECK, UNKNOWN_CHECK))

    assert result["display"] == "HIDDEN"
    assert result["hiddenReason"] == "INFEASIBLE"
    assert result["repairable"] is True
    # Only confirmed violations become fixes; developer text is not copied.
    assert result["fixes"] == [{
        "code": "OUTSIDE_OPENING_HOURS", "path": "days[0].activities[0]",
        "userMessage": TIME_CHECK["userMessage"], "fixSuggestion": TIME_CHECK["fixSuggestion"],
    }]


def test_infeasible_without_fix_suggestion_is_not_repairable():
    check = {k: v for k, v in TIME_CHECK.items() if k != "fixSuggestion"}
    result = presentation(infeasible(check))
    assert result["repairable"] is False
    assert repair_fixes(infeasible(check))[0] == {
        "code": check["code"], "path": check["path"], "userMessage": check["userMessage"],
    }


def test_primary_candidate_skips_hidden_plans():
    hidden = {"planId": "a", "presentation": {"display": "HIDDEN"}}
    shown = {"planId": "b", "presentation": {"display": "MAIN"}}
    assert primary_candidate([hidden, shown]) is shown
    # Every plan hidden: keep the first so the response still has a primary.
    assert primary_candidate([hidden]) is hidden


def test_repair_feedback_carries_fix_suggestion():
    feedback = select_repair_feedback({"checks": [TIME_CHECK, UNKNOWN_CHECK]})
    assert feedback == [{
        "status": "INFEASIBLE", "code": "OUTSIDE_OPENING_HOURS", "path": "days[0].activities[0]",
        "message": "dev text", "userMessage": TIME_CHECK["userMessage"],
        "fixSuggestion": TIME_CHECK["fixSuggestion"],
    }]

