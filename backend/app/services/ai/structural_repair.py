"""Conservative, dataset-grounded structural repairs for compact itineraries.

No fabricated places or routes: replacements preserve activity windows and
insertions require enough travel time and valid source opening hours.
A caller must still run the complete M3/M4 validation gates.
"""

from copy import deepcopy

from app.algorithms.feasibility import time_to_minutes
from app.algorithms.validation_common import route_estimate
from app.services.ai.compact_plan import compact_repair_input, hydrate_plan
from app.services.ai.opening_hours import check_activity_hours, normalize_opening_hours
from app.services.ai.context_builder import MIN_DAILY_PLACES


def _minute(value):
    return time_to_minutes(value)


def _time(value):
    return f"{value // 60:02d}:{value % 60:02d}"


def _travel(dataset, from_id, to_id):
    estimate = route_estimate(dataset, from_id, to_id)
    if estimate is None:
        return None
    return estimate.get("durationMin")


def _hours_ok(place, start, end):
    return check_activity_hours(
        {"placeId": place["id"], "startTime": _time(start), "endTime": _time(end)},
        place,
    ) is None


def _candidate(plan, context, start_date):
    try:
        return hydrate_plan(plan, context, start_date)
    except (ValueError, KeyError, TypeError):
        return None


def repair_structure(plan, context, dataset, start_date, *, previous_plans=None):
    """Repair a compact plan's dining hours and missing sightseeing stops.

    Does not move existing meals or remove existing stops. Rebuilds IDs, prices
    and legs through the existing deterministic hydrator.
    """
    if not start_date:
        return None
    compact = compact_repair_input(plan)
    if not isinstance(compact.get("days"), list):
        return None

    dining = context.get("dining", [])
    attractions = context.get("attractions", [])
    if not dining or not attractions:
        return None

    previous_ids = {
        a.get("placeId")
        for p in previous_plans or []
        for d in p.get("days", [])
        for a in d.get("activities", [])
    }
    changed = False

    for day_index, day in enumerate(compact["days"]):
        activities = day.get("activities", [])
        if not activities:
            return None

        original = plan["days"][day_index]["activities"]
        kind = {
            item["placeId"]: item["type"]
            for item in original
        }
        dining_ids = {p["id"] for p in dining}

        # Swap only restaurants whose recorded hours conflict with this slot.
        for index, activity in enumerate(activities):
            pid = activity["placeId"]
            if kind.get(pid) != "dining":
                continue
            restaurant = next((p for p in dining if p["id"] == pid), None)
            start, end = _minute(activity["startTime"]), _minute(activity["endTime"])
            if restaurant is None or start is None or end is None:
                return None
            if _hours_ok(restaurant, start, end):
                continue

            used = {
                a["placeId"] for i, a in enumerate(activities)
                if i != index and a["placeId"] in dining_ids
            }
            options = []
            for replacement in dining:
                rid = replacement["id"]
                if rid in used or rid == pid or not _hours_ok(replacement, start, end):
                    continue
                left = (
                    _travel(dataset, activities[index - 1]["placeId"], rid)
                    if index else 0
                )
                right = (
                    _travel(dataset, rid, activities[index + 1]["placeId"])
                    if index + 1 < len(activities) else 0
                )
                if left is None or right is None:
                    continue
                if index and (
                    start - _minute(activities[index - 1]["endTime"]) < left
                ):
                    continue
                if index + 1 < len(activities) and (
                    _minute(activities[index + 1]["startTime"]) - end < right
                ):
                    continue
                options.append((left + right, rid))
            if options:
                _, best = min(options)
                activity["placeId"] = best
                activity["reason"] = "Restaurant with supported opening hours and reachable transfers."
                changed = True

        # Add missing attractions without shortening existing activities.
        while len({
            a["placeId"] for a in activities
            if a["placeId"] not in dining_ids
        }) < MIN_DAILY_PLACES:
            used = {a["placeId"] for a in activities}
            options = []
            for place in attractions:
                pid = place["id"]
                if pid in used:
                    continue
                hours = normalize_opening_hours(place)
                duration = place.get("durationMin")
                if not isinstance(duration, (int, float)) or duration <= 0:
                    duration = 45
                duration = int(duration)
                if duration > 180:
                    continue
                for at in range(len(activities) + 1):
                    left_id = activities[at - 1]["placeId"] if at else None
                    right_id = activities[at]["placeId"] if at < len(activities) else None
                    before = _minute(activities[at - 1]["endTime"]) if at else 420
                    after = _minute(activities[at]["startTime"]) if right_id else 1140
                    left = _travel(dataset, left_id, pid) if left_id else 0
                    right = _travel(dataset, pid, right_id) if right_id else 0
                    if left is None or right is None:
                        continue
                    start = before + left
                    if hours.get("scheduleType") == "DAILY":
                        opening = _minute(hours["open"])
                        if opening is None:
                            continue
                        start = max(start, opening)
                    end = start + duration
                    if end + right > after or end > 1439:
                        continue
                    if not _hours_ok(place, start, end):
                        continue
                    options.append((
                        int(pid in previous_ids), left + right, start,
                        pid, at, end
                    ))
            if not options:
                break
            _, _, start, place_id, index, end = min(options)
            activities.insert(index, {
                "placeId": place_id,
                "startTime": _time(start),
                "endTime": _time(end),
                "reason": "Additional supported nearby sightseeing stop.",
            })
            changed = True

    return _candidate(compact, context, start_date) if changed else None
