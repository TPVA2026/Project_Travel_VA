"""Bounded, data-grounded rebuilding of invalid candidate days.

The builder is NOT a source of evidence or a fallback sample itinerary. It
recombines only the selected destination's real catalog, uses real opening
hours and route estimates, and must pass the existing validation gates.
"""
from copy import deepcopy
from functools import lru_cache
from math import ceil, isfinite

from app.algorithms.feasibility import time_to_minutes
from app.algorithms.validation_common import route_estimate
from app.services.ai.opening_hours import normalize_opening_hours
from app.services.ai.planning_price import planning_cost_status, planning_price

# These are search limits, not asserted travel measurements.
MAX_LEG_MINUTES = 60
BEAM_WIDTH = 24
MAX_CANDIDATES_PER_SLOT = 26
# Sightseeing remains subject to known dataset durationMin.
PATTERNS = (("S", "S", "L", "S", "S", "D"),
            ("S", "L", "S", "S", "S", "D"),
            ("S", "L", "S", "S", "D", "S"))


def _minutes(value):
    if not isinstance(value, str):
        return None
    return time_to_minutes(value)


def _time(value):
    return f"{value // 60:02d}:{value % 60:02d}"


def _duration(place, dining):
    values = [
        value for value in (
            place.get("durationMin"),
            place.get("minVisitMinutes"),
        )
        if (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and isfinite(value) and value > 0)
    ]
    return ceil(max(values)) if values else 60


def _opening(place):
    hours = normalize_opening_hours(place)
    typ = hours.get("scheduleType")
    if typ == "ALWAYS":
        return 0, 1440, 0 if hours.get("status") in ("REPORTED", "VERIFIED") else 1
    if typ == "DAILY":
        start, end = _minutes(hours.get("open")), _minutes(hours.get("close"))
        if start is None or end is None or start >= end:
            return None
        return start, end, 0 if hours.get("status") in ("REPORTED", "VERIFIED") else 1
    # Unknown hours are NOT claimed to be open; M4 will keep UNVERIFIED.
    return 0, 1440, 2


def _slot_window(slot):
    if slot == "L":
        return 660, 840  # 11:00–14:00
    if slot == "D":
        return 1020, 1230  # 17:00–20:30
    return 480, 1260  # sightseeing, 08:00–21:00


def _build_day(day, context, dataset, used_other_days, previous_ids, variant, limits):
    attractions = list(context.get("attractions", []))
    restaurants = list(context.get("dining", []))
    if len({p["id"] for p in attractions}) < 4 or len({p["id"] for p in restaurants}) < 2:
        return None

    original = [a.get("placeId") for a in day.get("activities", [])]
    seeded = set(original)
    by_id = {p["id"]: p for p in attractions + restaurants}
    all_ids = set(by_id)

    @lru_cache(maxsize=4096)
    def travel(a, b):
        if a == b:
            return None
        estimate = route_estimate(dataset, a, b)
        if estimate is None:
            return None
        value = estimate.get("durationMin")
        if not (
            isinstance(value, (int, float)) and not isinstance(value, bool)
            and isfinite(value) and 0 <= value <= MAX_LEG_MINUTES
        ):
            return None
        if limits.get("appliesTo") == "betweenActivities":
            max_time = limits.get("maxTravelTimeMinutes")
            max_distance = limits.get("maxDistanceKm")
            distance = estimate.get("distanceKm")
            if max_time is not None and value > max_time:
                return None
            if max_distance is not None and (
                distance is None or distance > max_distance
            ):
                return None
        return ceil(value)

    # Prefer the plan's own places, then unused places with recorded hours.
    # Variant rotates ties to allow genuine, different combinations.
    def base_score(place):
        pid = place["id"]
        hours = _opening(place)
        return (0 if pid in seeded else 1,
                0 if pid not in previous_ids else 1,
                0 if pid not in used_other_days else 1,
                hours[2] if hours else 3,
                (sum(ord(c) for c in pid) + variant * 37) % 31,
                pid)

    # Region-aware shortlists: a large destination can contain hundreds
    # of attractions across far-apart towns. Build a separate bounded beam
    # around each actual dinner venue, rather than taking the first N POIs.
    def proximity(first, second):
        lat1, lon1 = first.get("latitude"), first.get("longitude")
        lat2, lon2 = second.get("latitude"), second.get("longitude")
        if any(
            not isinstance(v, (int, float)) or isinstance(v, bool)
            or not isfinite(v) for v in (lat1, lon1, lat2, lon2)
        ):
            return float("inf")
        # Sorting hint only; not a travel-time or route measurement.
        return abs(lat1 - lat2) * 111 + abs(lon1 - lon2) * 109

    anchors = [
        p for p in restaurants if (
            _opening(p) is not None
            and _opening(p)[0] <= 1020
            and _opening(p)[1] >= 1080
        )
    ]
    anchors.sort(key=base_score)
    best = None
    for anchor in anchors[:5]:
        nearby_attractions = sorted(
            attractions,
            key=lambda p: (
                0 if proximity(anchor, p) <= 10 else 1,
                (_opening(p) or (0, 0, 3))[2],
                0 if p.get("source") != "OpenTripMap" else 1,
                proximity(anchor, p),
                base_score(p),
            ),
        )[:MAX_CANDIDATES_PER_SLOT]
        nearby_restaurants = sorted(
            restaurants,
            key=lambda p: (proximity(anchor, p), base_score(p)),
        )[:MAX_CANDIDATES_PER_SLOT]
        for pattern in PATTERNS:
            # State: (score, finishing-minute, ordered (id,start,end,slot), used ids)
            beam = [(0.0, 480, (), frozenset())]
            for slot in pattern:
                pool = nearby_restaurants if slot in ("L", "D") else nearby_attractions
                window_start, window_end = _slot_window(slot)
                expanded = []
                for score, end_prev, route, used in beam:
                    last = route[-1][0] if route else None
                    for place in pool:
                        pid = place["id"]
                        if pid in used:
                            continue
                        hours = _opening(place)
                        if hours is None:
                            continue
                        opened, closed, evidence_penalty = hours
                        duration = _duration(place, slot in ("L", "D"))
                        if duration <= 0 or duration > 300:
                            continue
                        leg = travel(last, pid) if last is not None else 0
                        if leg is None:
                            continue  # no timing evidence: cannot ensure a short schedule
                        if limits.get("appliesTo") == "daily":
                            previous_pairs = [
                                (one[0], two[0])
                                for one, two in zip(route, route[1:])
                            ]
                            candidate_pairs = previous_pairs + (
                                [(last, pid)] if last is not None else []
                            )
                            daily_time = sum(
                                travel(a, b) for a, b in candidate_pairs
                            )
                            max_time = limits.get("maxTravelTimeMinutes")
                            if max_time is not None and daily_time > max_time:
                                continue
                            max_distance = limits.get("maxDistanceKm")
                            if max_distance is not None:
                                distances = [
                                    (route_estimate(dataset, a, b) or {}).get("distanceKm")
                                    for a, b in candidate_pairs
                                ]
                                if any(d is None for d in distances) or (
                                    sum(distances) > max_distance
                                ):
                                    continue
                        start = max(end_prev + leg, window_start, opened)
                        finish = start + duration
                        if finish > min(window_end, closed) or finish >= 1440:
                            continue
                        # Penalize long detours and repeated cross-day choices.
                        penalty = (leg * 0.5 + evidence_penalty * 4
                                   + (0 if pid in seeded else 3)
                                   + (9 if pid in used_other_days else 0)
                                   + (12 if pid in previous_ids else 0))
                        expanded.append((
                            score + penalty + max(0, start - end_prev - leg) * 0.015,
                            finish,
                            route + ((pid, start, finish, slot),),
                            used | {pid},
                        ))
                if not expanded:
                    beam = []
                    break
                expanded.sort(key=lambda item: (item[0], item[1], item[2]))
                # Keep geographic alternatives rather than 36 nearly identical
                # variants with only a different last stop.
                beam = []
                signatures = set()
                for candidate in expanded:
                    signature = tuple(x[0] for x in candidate[2][-3:])
                    if signature in signatures:
                        continue
                    signatures.add(signature)
                    beam.append(candidate)
                    if len(beam) == BEAM_WIDTH:
                        break
            if beam and (best is None or beam[0][0] < best[0]):
                best = beam[0]

    if best is None:
        return None

    activities = []
    for position, (pid, start, end, slot) in enumerate(best[2], 1):
        place = by_id[pid]
        dining = slot in ("L", "D")
        price = planning_price(place, dining=dining)
        reason = (
            "Lunch stop selected from the destination dining catalog."
            if slot == "L" else
            "Dinner stop selected from the destination dining catalog."
            if slot == "D" else
            "Nearby sightseeing stop selected from the destination catalog."
        )
        activities.append({
            "activityId": f"d{day['dayNumber']}-a{position}",
            "placeId": pid,
            "type": "dining" if dining else "sightseeing",
            "startTime": _time(start),
            "endTime": _time(end),
            "estimatedCostVnd": price,
            "costStatus": planning_cost_status(place, dining=dining),
            "reason": reason,
        })

    travel_legs = []
    for first, second in zip(activities, activities[1:]):
        # Never put coordinate estimates into the authoritative travelLeg.
        # The evaluator can independently consult the original dataset.
        estimate = route_estimate(
            dataset, first["placeId"], second["placeId"],
            use_coordinates=False,
        )
        travel_legs.append({
            "fromPlaceId": first["placeId"],
            "toPlaceId": second["placeId"],
            "durationMin": estimate.get("durationMin") if estimate else None,
            "distanceKm": estimate.get("distanceKm") if estimate else None,
        })
    return {**day, "activities": activities, "travelLegs": travel_legs}


def _day_is_scheduled(day, context, dataset, limits):
    """Keep an already workable day rather than needlessly replacing it."""
    places = {
        p["id"]: p
        for p in context.get("attractions", []) + context.get("dining", [])
    }
    activities = day.get("activities", [])
    sights = {
        a["placeId"] for a in activities if a.get("type") == "sightseeing"
    }
    food = [
        a["placeId"] for a in activities if a.get("type") == "dining"
    ]
    if len(sights) < 4 or len(set(food)) < 2 or len(food) != len(set(food)):
        return False
    # A valid day must include separate lunch and dinner stops, not two
    # arbitrary meals (or a morning-only restaurant assigned to dinner).
    meal_times = [
        (_minutes(a.get("startTime")), _minutes(a.get("endTime")))
        for a in activities if a.get("type") == "dining"
    ]
    has_lunch = any(
        start is not None and end is not None
        and 660 <= start < end <= 840
        for start, end in meal_times
    )
    has_dinner = any(
        start is not None and end is not None
        and 1020 <= start < end <= 1230
        for start, end in meal_times
    )
    if not (has_lunch and has_dinner):
        return False
    previous = None
    for activity in activities:
        place = places.get(activity["placeId"])
        if place is None:
            return False
        start = _minutes(activity.get("startTime"))
        end = _minutes(activity.get("endTime"))
        hours = _opening(place)
        if (start is None or end is None or hours is None or
                not (hours[0] <= start < end <= hours[1])):
            return False
        required = _duration(place, activity.get("type") == "dining")
        if end - start < required:
            return False
        if previous is not None:
            prev_end = _minutes(previous.get("endTime"))
            if prev_end is None or prev_end > start:
                return False
            reference = route_estimate(
                dataset, previous["placeId"], activity["placeId"]
            )
            duration = reference.get("durationMin") if reference else None
            if duration is not None and start - prev_end < ceil(duration):
                return False
            if reference and limits.get("appliesTo") == "betweenActivities":
                max_time = limits.get("maxTravelTimeMinutes")
                max_distance = limits.get("maxDistanceKm")
                distance = reference.get("distanceKm")
                if max_time is not None and duration is not None and duration > max_time:
                    return False
                if max_distance is not None and distance is not None and distance > max_distance:
                    return False
        previous = activity
    legs = day.get("travelLegs", [])
    expected = [
        (a["placeId"], b["placeId"])
        for a, b in zip(activities, activities[1:])
    ]
    if [
        (leg.get("fromPlaceId"), leg.get("toPlaceId")) for leg in legs
    ] != expected:
        return False
    if limits.get("appliesTo") == "daily":
        references = [
            route_estimate(dataset, origin, target)
            for origin, target in expected
        ]
        max_time = limits.get("maxTravelTimeMinutes")
        max_distance = limits.get("maxDistanceKm")
        if max_time is not None and (
            any(r is None or r.get("durationMin") is None for r in references)
            or sum(r["durationMin"] for r in references) > max_time
        ):
            return False
        if max_distance is not None and (
            any(r is None or r.get("distanceKm") is None for r in references)
            or sum(r["distanceKm"] for r in references) > max_distance
        ):
            return False
    return True


def rebuild_candidate(plan, request, context, dataset, previous_plans=None, variant=0, force=False):
    """Return a rebuilt plan, or None when supported places cannot form a day.

    Always validate the result with normal schema / grounding / feasibility
    gates at the caller. Do not change the candidate's destination or dates.
    """
    if not isinstance(plan, dict) or len(plan.get("days", [])) != request.get("durationDays"):
        return None
    repaired = deepcopy(plan)
    previous_ids = {
        a["placeId"]
        for p in (previous_plans or [])
        for d in p.get("days", [])
        for a in d.get("activities", [])
    }
    used_other_days = set()
    for index, day in enumerate(repaired["days"]):
        if not force and _day_is_scheduled(
            day, context, dataset,
            request.get("limits") or request.get("travelLimits") or {},
        ):
            result = day
        else:
            result = _build_day(
                day, context, dataset, used_other_days, previous_ids,
                variant + index,
                request.get("limits") or request.get("travelLimits") or {},
            )
            if result is None:
                return None
            repaired["days"][index] = result
        used_other_days.update(a["placeId"] for a in result["activities"])

    hotels = [
        h for h in context.get("hotels", [])
        if h.get("destinationId") == repaired.get("destinationId")
    ]
    accommodation = (request.get("preferences") or {}).get("accommodation")
    declined = accommodation is False or (
        isinstance(accommodation, str)
        and accommodation.strip().casefold() in ("none", "no", "declined")
    )
    if (request.get("durationDays", 0) > 1 and not declined
            and not repaired.get("hotelId") and hotels):
        # Prefer a real catalog option with a known lower planning price.
        # The amount remains a projection, not a verified booking quote.
        hotels = sorted(
            hotels,
            key=lambda h: (
                planning_price(h, hotel=True) is None,
                planning_price(h, hotel=True) or 0,
                h["id"],
            ),
        )
        repaired["hotelId"] = hotels[0]["id"]

    repaired.setdefault("assumptions", [])
    repaired.setdefault("missingData", [])
    if any(
        a.get("durationMin") is None
        for category in ("attractions", "dining")
        for a in context.get(category, [])
        if a.get("id") in used_other_days
    ):
        note = "Where visit durations were missing, scheduling assumes 60 minutes per sightseeing or dining stop."
        if note not in repaired["assumptions"]:
            repaired["assumptions"].append(note)

    return repaired
