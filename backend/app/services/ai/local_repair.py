"""Conservative schedule repair without additional LLM calls."""

from copy import deepcopy
from math import ceil

from app.algorithms.feasibility import time_to_minutes
from app.algorithms.validation_common import route_estimate
from app.services.ai.opening_hours import (
    normalize_opening_hours,
    check_activity_hours,
)


def format_time(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


MEAL_WINDOWS = (
    (390, 540),    # Breakfast: 06:30-09:00
    (660, 840),    # Lunch: 11:00-14:00
    (1020, 1230),  # Dinner: 17:00-20:30
)


def can_shift_meal(start, end, new_start, new_end):
    for lower, upper in MEAL_WINDOWS:
        if lower <= start < end <= upper:
            return lower <= new_start < new_end <= upper

    return False


def _forward_repair(plan, context, dataset):
    repaired = deepcopy(plan)

    places = {
        p["id"]: p
        for p in (
            context.get("attractions", [])
            + context.get("dining", [])
        )
    }

    for day in repaired["days"]:
        previous = None

        for activity in day["activities"]:
            place = places.get(activity["placeId"])

            if place is None:
                return None

            start = time_to_minutes(activity["startTime"])
            end = time_to_minutes(activity["endTime"])

            if start is None or end is None or end <= start:
                return None

            duration = end - start
            earliest = start

            if previous is not None:
                estimate = route_estimate(
                    dataset,
                    previous["placeId"],
                    activity["placeId"],
                )

                travel = (
                    estimate.get("durationMin")
                    if estimate else None
                )

                previous_end = time_to_minutes(
                    previous["endTime"]
                )

                if travel is not None:
                    earliest = max(
                        earliest,
                        previous_end + ceil(travel),
                    )
                elif previous_end > start:
                    return None

            hours = normalize_opening_hours(place)

            if hours.get("scheduleType") == "DAILY":
                opening = time_to_minutes(hours["open"])
                closing = time_to_minutes(hours["close"])

                if opening is None or closing is None:
                    return None

                earliest = max(earliest, opening)

                if earliest + duration > closing:
                    return None

            new_end = earliest + duration

            if new_end >= 1440:
                return None

            # Do not move activities with unknown hours.
            if earliest != start:
                if hours.get("scheduleType") not in {
                    "DAILY", "ALWAYS"
                }:
                    return None

                # Preserve dining time preferences.
                if activity["type"] == "dining":
                    if not can_shift_meal(
                        start, end, earliest, new_end
                    ):
                        return None

            activity["startTime"] = format_time(earliest)
            activity["endTime"] = format_time(new_end)

            if check_activity_hours(activity, place):
                return None

            previous = activity

    return repaired


# Limit changes to the original AI schedule.
MAX_SHIFT_MINUTES = 30


def _flexible_repair(plan, context, dataset):
    repaired = deepcopy(plan)

    places = {
        p["id"]: p
        for p in (
            context.get("attractions", [])
            + context.get("dining", [])
        )
    }

    for day in repaired["days"]:
        activities = day["activities"]

        if not activities:
            continue

        bounds = []
        gaps = []

        for i, activity in enumerate(activities):
            place = places.get(activity["placeId"])

            if place is None:
                return None

            start = time_to_minutes(activity["startTime"])
            end = time_to_minutes(activity["endTime"])

            if start is None or end is None or end <= start:
                return None

            duration = end - start

            lower = max(0, start - MAX_SHIFT_MINUTES)
            upper = min(
                1439 - duration,
                start + MAX_SHIFT_MINUTES,
            )

            hours = normalize_opening_hours(place)
            schedule_type = hours.get("scheduleType")

            if schedule_type == "DAILY":
                opening = time_to_minutes(hours["open"])
                closing = time_to_minutes(hours["close"])

                if opening is None or closing is None:
                    return None

                lower = max(lower, opening)
                upper = min(upper, closing - duration)

            elif schedule_type != "ALWAYS":
                # Unknown opening hours: keep original time.
                lower = max(lower, start)
                upper = min(upper, start)

            if activity["type"] == "dining":
                meal_window = next(
                    (
                        (a, b)
                        for a, b in MEAL_WINDOWS
                        if a <= start < end <= b
                    ),
                    None,
                )

                if meal_window is None:
                    lower = max(lower, start)
                    upper = min(upper, start)
                else:
                    lower = max(lower, meal_window[0])
                    upper = min(
                        upper,
                        meal_window[1] - duration,
                    )

            if lower > upper:
                return None

            bounds.append({
                "start": start,
                "duration": duration,
                "lower": lower,
                "upper": upper,
            })

            if i > 0:
                previous = activities[i - 1]

                estimate = route_estimate(
                    dataset,
                    previous["placeId"],
                    activity["placeId"],
                )

                travel = (
                    estimate.get("durationMin")
                    if estimate else None
                )

                if travel is None:
                    previous_end = time_to_minutes(
                        previous["endTime"]
                    )

                    # Do not reduce an unknown transfer gap.
                    travel = max(0, start - previous_end)

                gaps.append(max(0, ceil(travel)))

        # Backward pass: calculate latest possible starts.
        latest = [b["upper"] for b in bounds]

        for i in range(len(bounds) - 2, -1, -1):
            latest[i] = min(
                latest[i],
                latest[i + 1]
                - bounds[i]["duration"]
                - gaps[i],
            )

        # Forward pass: preserve original times where possible.
        previous_end = None

        for i, activity in enumerate(activities):
            b = bounds[i]
            earliest = b["lower"]

            if previous_end is not None:
                earliest = max(
                    earliest,
                    previous_end + gaps[i - 1],
                )

            if earliest > latest[i]:
                return None

            start = min(
                max(b["start"], earliest),
                latest[i],
            )

            end = start + b["duration"]

            activity["startTime"] = format_time(start)
            activity["endTime"] = format_time(end)

            if check_activity_hours(
                activity,
                places[activity["placeId"]],
            ):
                return None

            previous_end = end

    return repaired



def _reorder_sightseeing(plan, context, dataset):
    """Try short, dataset-grounded sightseeing reorderings before giving up.

    Meals remain in their original slots. Only known directed routes are used
    to choose an order, and regular hour/meal constraints still gate the result.
    This does not drop activities or relax any validation rule.
    """
    from itertools import permutations

    repaired = deepcopy(plan)

    for day in repaired["days"]:
        # A valid day must remain untouched when only another day needs repair.
        single_day = {"days": [day]}
        already_valid = _forward_repair(single_day, context, dataset)
        if already_valid is None:
            already_valid = _flexible_repair(single_day, context, dataset)
        if already_valid is not None:
            day.update(already_valid["days"][0])
            continue

        activities = day["activities"]
        slots = [
            i for i, activity in enumerate(activities)
            if activity["type"] == "sightseeing"
        ]
        if len(slots) < 3 or len(slots) > 6:
            return None

        sightseeing = [activities[i] for i in slots]
        places_by_id = {
            place["id"]: place
            for place in context.get("attractions", []) + context.get("dining", [])
        }

        # A small bounded search: at most 6! candidate orders per day.
        route_cache = {}

        def leg(origin, destination):
            key = (origin, destination)
            if key not in route_cache:
                route_cache[key] = route_estimate(dataset, *key)
            return route_cache[key]

        options = []
        original_ids = tuple(a["placeId"] for a in sightseeing)
        for ordering in permutations(sightseeing):
            if tuple(a["placeId"] for a in ordering) == original_ids:
                continue
            candidate = deepcopy(activities)
            for slot, activity in zip(slots, ordering):
                placed = deepcopy(activity)
                duration = (
                    time_to_minutes(activity["endTime"])
                    - time_to_minutes(activity["startTime"])
                )
                slot_start = time_to_minutes(activities[slot]["startTime"])
                placed["startTime"] = format_time(slot_start)
                placed["endTime"] = format_time(slot_start + duration)
                candidate[slot] = placed

            transfers = [
                leg(left["placeId"], right["placeId"])
                for left, right in zip(candidate, candidate[1:])
            ]
            # Unknown transfers are not silently treated as zero.
            if any(
                transfer is None or transfer.get("durationMin") is None
                for transfer in transfers
            ):
                continue
            score = sum(transfer["durationMin"] for transfer in transfers)
            options.append((score, candidate))

        options.sort(key=lambda option: option[0])
        selected = None
        for _, candidate in options[:60]:
            trial_day = deepcopy(day)
            trial_day["activities"] = candidate
            # Keep travel legs matched to the reordered directed route.
            trial_day["travelLegs"] = []
            for left, right in zip(candidate, candidate[1:]):
                reference = route_estimate(
                    context, left["placeId"], right["placeId"],
                    use_coordinates=False,
                )
                # Estimated routes remain provisional; no invented values.
                verified = reference and not reference.get("estimated")
                trial_day["travelLegs"].append({
                    "fromPlaceId": left["placeId"],
                    "toPlaceId": right["placeId"],
                    "durationMin": reference.get("durationMin") if verified else None,
                    "distanceKm": reference.get("distanceKm") if verified else None,
                })

            trial = {"days": [trial_day]}
            adjusted = _forward_repair(trial, context, dataset)
            if adjusted is None:
                adjusted = _flexible_repair(trial, context, dataset)
            if adjusted is not None:
                selected = adjusted["days"][0]
                break

        if selected is None:
            return None
        day.update(selected)

    return repaired


def repair_schedule(plan, context, dataset):
    result = _forward_repair(plan, context, dataset)
    if result is not None:
        return result

    result = _flexible_repair(plan, context, dataset)
    if result is not None:
        return result

    return _reorder_sightseeing(plan, context, dataset)
