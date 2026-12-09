"""M4: move activities later to leave dataset travel time between stops."""

from copy import deepcopy

from app.algorithms.retime import retime_for_travel
from app.algorithms.schedule_validator import validate_schedule


def _gap_status(request, plan, dataset):
    result = validate_schedule(request, plan, dataset)
    return result["status"], [c["status"] for c in result["checks"] if c["code"] == "TRANSFER_GAP"]


def test_short_gap_moves_the_next_activity_later(m4_case):
    request, plan, dataset, _ = m4_case
    plan["days"][0]["activities"][1].update(startTime="09:10", endTime="10:10")  # 10 min gap, 20 min leg
    before = deepcopy(plan)
    assert _gap_status(request, plan, dataset)[0] == "INFEASIBLE"

    fixed = retime_for_travel(request, plan, dataset)

    assert plan == before  # the input plan is not changed
    lunch = fixed["days"][0]["activities"][1]
    assert (lunch["startTime"], lunch["endTime"]) == ("09:20", "10:20")  # duration kept
    assert _gap_status(request, fixed, dataset) == ("FEASIBLE", ["FEASIBLE"])
    assert fixed["assumptions"] == [
        "Day 1: start times were moved later to leave travel time between stops."]


def test_later_activities_move_only_as_far_as_needed(m4_case):
    request, plan, dataset, _ = m4_case
    activities = plan["days"][0]["activities"]
    activities[1].update(startTime="09:00", endTime="09:30")
    activities.append({**deepcopy(activities[0]), "activityId": "a3", "startTime": "11:00", "endTime": "12:00"})
    dataset["travel_matrix"].append({"from": "r1", "to": "s1", "durationMin": 15, "distanceKm": 3})

    fixed = retime_for_travel(request, plan, dataset)

    times = [(a["startTime"], a["endTime"]) for a in fixed["days"][0]["activities"]]
    # 09:00 lunch moves to 09:20; the 11:00 visit already has room and stays.
    assert times == [("08:00", "09:00"), ("09:20", "09:50"), ("11:00", "12:00")]


def test_fitting_schedule_is_left_as_is(m4_case):
    request, plan, dataset, _ = m4_case
    assert retime_for_travel(request, plan, dataset) == plan


def test_move_that_breaks_opening_hours_is_not_applied(m4_case):
    request, plan, dataset, _ = m4_case
    dataset["dining"][0]["openingHours"] = "08:00 - 10:15"
    plan["days"][0]["activities"][1].update(startTime="09:10", endTime="10:10")

    # Moving lunch to 09:20-10:20 passes closing time, so the AI times stay.
    assert retime_for_travel(request, plan, dataset) == plan


def test_move_past_midnight_is_not_applied(m4_case):
    request, plan, dataset, _ = m4_case
    dataset["dining"][0]["openingHours"] = "24/7"
    dataset["attractions"][0]["opening_hours"] = "24/7"
    activities = plan["days"][0]["activities"]
    activities[0].update(startTime="22:00", endTime="23:00")
    activities[1].update(startTime="23:05", endTime="23:50")

    assert retime_for_travel(request, plan, dataset) == plan


def test_unknown_travel_time_moves_nothing(m4_case):
    request, plan, dataset, _ = m4_case
    dataset["travel_matrix"] = []
    plan["days"][0]["activities"][1].update(startTime="09:00", endTime="10:00")

    assert retime_for_travel(request, plan, dataset) == plan
