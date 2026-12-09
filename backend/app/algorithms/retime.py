"""M4: move activities later so each day leaves the travel time between stops.

The schedule validator only reports TRANSFER_GAP. This module applies the same
numbers: when the gap between two activities is shorter than the travel time
from the dataset, the next activity (and the ones after it, when needed) start
later, keeping their durations. A day keeps its new times only when the
validator finds fewer infeasible checks than before, so a move that breaks
opening hours or runs past midnight leaves the day as the AI wrote it.
"""

import copy
import math

from app.algorithms.feasibility import time_to_minutes
from app.algorithms.schedule_validator import validate_schedule
from app.algorithms.validation_common import route_estimate

STEP_MIN = 5  # new start times are rounded up to 5 minutes
LAST_MINUTE = 23 * 60 + 59


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _travel_minutes(dataset, origin, destination):
    estimate = route_estimate(dataset, origin, destination)
    value = estimate["durationMin"] if estimate else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return math.ceil(value)


def _retimed_day(day: dict, dataset: dict) -> dict | None:
    """Return the day with later start times, or None when nothing moves."""
    activities = day.get("activities") or []
    times = [(time_to_minutes(a.get("startTime")), time_to_minutes(a.get("endTime")))
             for a in activities]
    if any(start is None or end is None or end < start for start, end in times):
        return None
    if [start for start, _ in times] != sorted(start for start, _ in times):
        return None

    new_day = copy.deepcopy(day)
    moved = False
    previous_end = None
    for index, activity in enumerate(new_day["activities"]):
        start, end = times[index]
        if previous_end is not None:
            travel = _travel_minutes(
                dataset, activities[index - 1]["placeId"], activity["placeId"])
            earliest = previous_end + (travel or 0)
            if start < earliest:
                shift = math.ceil((earliest - start) / STEP_MIN) * STEP_MIN
                start, end = start + shift, end + shift
                moved = True
        if end > LAST_MINUTE:
            return None
        activity["startTime"], activity["endTime"] = _clock(start), _clock(end)
        previous_end = end
    return new_day if moved else None


def _infeasible_count(request, plan, dataset):
    checks = validate_schedule(request, plan, dataset).get("checks", [])
    return sum(1 for check in checks if check.get("status") == "INFEASIBLE")


def retime_for_travel(request: dict, plan: dict, dataset: dict) -> dict:
    """Return a copy of plan with travel time left between stops where it helps.

    The input plan is not changed. Each changed day adds one line to
    `assumptions` so the traveller can see the times were adjusted.
    """
    result = copy.deepcopy(plan)
    for index, day in enumerate(plan.get("days", [])):
        new_day = _retimed_day(day, dataset)
        if new_day is None:
            continue
        trial = copy.deepcopy(result)
        trial["days"][index] = new_day
        if _infeasible_count(request, trial, dataset) < _infeasible_count(request, result, dataset):
            trial.setdefault("assumptions", []).append(
                f"Day {day.get('dayNumber', index + 1)}: start times were moved later "
                "to leave travel time between stops."
            )
            result = trial
    return result
