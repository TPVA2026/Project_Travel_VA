"""M4-3: English userMessage / fixSuggestion with concrete numbers."""

import pytest

from app.algorithms.feasibility import evaluate_feasibility
from app.algorithms.schedule_validator import validate_schedule
from app.algorithms.travel_validator import validate_travel
from app.algorithms.user_messages import (
    DEFAULT_TEXTS, budget_text, fill_user_text, format_vnd, opening_hours_text,
)


@pytest.mark.parametrize("amount, text", [
    (1_200_000, "1.2 million VND"), (5_000_000, "5 million VND"),
    (350_000, "350,000 VND"), (0, "0 VND"), (None, "an unknown amount"),
])
def test_format_vnd(amount, text):
    assert format_vnd(amount) == text


@pytest.mark.parametrize("windows, start, end, message, fix", [
    ([(420, 1050)], 390, 450, "Khai Dinh Tomb opens at 07:00, but this visit starts at 06:30.",
     "Move the visit to start at 07:00 or later."),
    ([(420, 1050)], 1020, 1080, "Khai Dinh Tomb closes at 17:30, but this visit ends at 18:00.",
     "Start the visit by 16:30 or end it by 17:30."),
    ([(420, 660), (840, 1050)], 690, 750, "Khai Dinh Tomb opens at 14:00, but this visit starts at 11:30.",
     "Move the visit to start at 14:00 or later."),
    ([(420, 1050)], 1080, 1140, "Khai Dinh Tomb closes at 17:30, but this visit starts at 18:00.",
     "Start the visit by 16:30."),
    ([(420, 450)], 420, 480, "Khai Dinh Tomb is open 07:00-07:30, which is shorter than this 60-minute visit.",
     "Shorten the visit to fit 07:00-07:30 or choose another place."),
])
def test_opening_hours_text(windows, start, end, message, fix):
    assert opening_hours_text("Khai Dinh Tomb", windows, start, end) == (message, fix)


def test_budget_over_with_hotel_suggests_fewer_nights():
    cost = {"status": "INFEASIBLE", "budget": 5_000_000, "known_total": 6_200_000,
            "breakdown": {"accommodation": 2_000_000, "activities": 200_000}}
    assert budget_text(cost) == (
        "This plan is over budget by 1.2 million VND (6.2 million VND of known costs "
        "against a 5 million VND budget).",
        "Drop one hotel night or choose a cheaper hotel.",
    )


def test_budget_with_unknown_prices_lists_what_is_missing():
    cost = {"status": "UNVERIFIED", "budget": 3_000_000, "known_total": 100_000,
            "missing_costs": ["transport", "d1a", "d1b"]}
    message, fix = budget_text(cost)
    assert "(transport, 2 activities or meals)" in message
    assert "100,000 VND of your 3 million VND budget" in message
    assert fix


def test_defaults_cover_every_non_feasible_code():
    check = fill_user_text({"status": "UNVERIFIED", "code": "MISSING_LEG", "path": "x", "message": "m"})
    assert check["userMessage"] == DEFAULT_TEXTS["MISSING_LEG"][0]
    assert check["fixSuggestion"] == DEFAULT_TEXTS["MISSING_LEG"][1]
    feasible = fill_user_text({"status": "FEASIBLE", "code": "BUDGET", "path": "x", "message": "m"})
    assert "userMessage" not in feasible


def test_transfer_gap_text_has_names_and_minutes(m4_case):
    request, plan, dataset, _ = m4_case
    dataset["attractions"][0]["nameEn"] = "Hue Imperial City"
    dataset["dining"][0]["name"] = "Dong Ba Market"
    plan["days"][0]["activities"][1].update(startTime="09:05", endTime="10:05")

    gap = next(c for c in validate_schedule(request, plan, dataset)["reasons"]
               if c["code"] == "TRANSFER_GAP")

    assert gap["userMessage"] == ("20 minutes are needed to travel from Hue Imperial City to "
                                  "Dong Ba Market, but there are only 5 minutes between them.")
    assert gap["fixSuggestion"] == "Start Dong Ba Market 15 minutes later."


def test_opening_hours_check_uses_place_name(m4_case):
    request, plan, dataset, _ = m4_case
    dataset["attractions"][0]["nameEn"] = "Khai Dinh Tomb"
    plan["days"][0]["activities"][0].update(startTime="06:30", endTime="07:30")

    check = next(c for c in validate_schedule(request, plan, dataset)["reasons"]
                 if c["code"] == "OUTSIDE_OPENING_HOURS")

    assert check["userMessage"] == "Khai Dinh Tomb opens at 07:00, but this visit starts at 06:30."
    assert check["fixSuggestion"] == "Move the visit to start at 07:00 or later."


def test_travel_limit_text(m4_case):
    request, plan, dataset, _ = m4_case
    request["limits"] = {"appliesTo": "betweenActivities", "maxTravelTimeMinutes": 10}

    check = next(c for c in validate_travel(request, plan, dataset)["reasons"]
                 if c["code"] == "TRAVEL_LIMIT")

    assert check["userMessage"] == "Travel time from s1 to r1 is 20 minutes, above your 10-minute limit."
    assert "closer" in check["fixSuggestion"]


def test_every_reason_has_a_user_message(m4_case):
    request, plan, dataset, supplemental = m4_case
    request["budget"]["amount"] = 1
    plan["days"][0]["activities"][0].update(startTime="06:00", endTime="07:00")
    dataset["travel_matrix"] = []

    result = evaluate_feasibility(request, plan, dataset, supplemental)

    assert result["reasons"]
    for reason in result["reasons"]:
        assert reason["userMessage"], reason
        assert reason["code"] and reason["message"]  # Developer fields stay.
