"""TPVA-92: revalidate an itinerary after the traveller swaps one stop.

The client sends an instruction (day, activity, new place), never an edited
plan: prices, legs and times written by the browser are not trusted. M4 then

1. puts the new place in the activity, with price and costStatus copied from
   the dataset (same rule as M3's hydrate_plan; a missing price stays null);
2. lengthens the visit when the dataset gives a longer minVisitMinutes;
3. rebuilds the travel legs of that day from the travel matrix;
4. moves later activities so there is travel time between stops (retime.py);
5. runs the full feasibility check (budget, schedule, opening hours, travel
   limits) on the new plan.

Every automatic adjustment is listed in `adjustments`; confirmed violations
that remain are listed in `conflicts` with a userMessage and fixSuggestion, so
the UI can warn instead of saving a broken plan silently. No AI is called and
the inputs are not modified.
"""

import copy

from app.algorithms.feasibility import evaluate_feasibility, time_to_minutes
from app.algorithms.retime import retime_for_travel
from app.algorithms.user_messages import minutes_text, place_label
from app.algorithms.validation_common import known_number, places_by_id, route_estimate
from app.schemas.candidate_plan import CandidatePlan
from app.services.price_evidence import price_evidence_status

LAST_MINUTE = 23 * 60 + 59


class StopChangeError(ValueError):
    """The change cannot be applied; `code` is stable for the API layer (HTTP 422)."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _clock(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _dataset_cost(place, dining):
    """(estimatedCostVnd, costStatus) from the dataset, as M3 writes them."""
    price = known_number(place.get("avgPricePerPersonVnd" if dining else "priceVnd"))
    if price is None:
        return None, "NO_DATA"
    status = price_evidence_status(place, dining=dining)
    return price, ("UNVERIFIED" if status == "NO_DATA" else status)


def _find_activity(plan, day_number, activity_id):
    for day_index, day in enumerate(plan["days"]):
        if day["dayNumber"] != day_number:
            continue
        for position, activity in enumerate(day["activities"]):
            if activity["activityId"] == activity_id:
                return day_index, position
        raise StopChangeError("ACTIVITY_NOT_FOUND", f"Activity {activity_id} is not on day {day_number}.")
    raise StopChangeError("DAY_NOT_FOUND", f"Day {day_number} is not in this plan.")


def _parse_change(change):
    if not isinstance(change, dict):
        raise StopChangeError("INVALID_CHANGE", "The change must be an object.")
    day_number, activity_id, place_id = (
        change.get("dayNumber"), change.get("activityId"), change.get("newPlaceId"))
    if isinstance(day_number, bool) or not isinstance(day_number, int) or day_number < 1:
        raise StopChangeError("INVALID_CHANGE", "dayNumber must be a positive integer.")
    for name, value in (("activityId", activity_id), ("newPlaceId", place_id)):
        if not isinstance(value, str) or not value.strip():
            raise StopChangeError("INVALID_CHANGE", f"{name} must be a non-empty string.")
    return day_number, activity_id, place_id


def apply_stop_change(plan, change, dataset):
    """Return (new plan, adjustments) with one stop replaced; the input is not changed.

    change: {"dayNumber": int, "activityId": str, "newPlaceId": str}. The new place
    must exist in the dataset with the same type (sightseeing/dining), belong to the
    plan's destination and not already be in the plan.
    """
    plan = CandidatePlan.model_validate(plan).model_dump(mode="json")
    day_number, activity_id, place_id = _parse_change(change)
    day_index, position = _find_activity(plan, day_number, activity_id)
    activity = plan["days"][day_index]["activities"][position]
    kind = activity["type"]
    if place_id == activity["placeId"]:
        raise StopChangeError("SAME_PLACE", "The new place is the same as the current one.")
    place = places_by_id(dataset).get((kind, place_id))
    if place is None:
        raise StopChangeError("PLACE_NOT_FOUND", f"{place_id} is not a {kind} place in the dataset.")
    if place.get("destinationId") not in (None, plan["destinationId"]):
        raise StopChangeError("OUTSIDE_DESTINATION", "That place is outside this trip's destination.")
    if any(item["placeId"] == place_id for day in plan["days"] for item in day["activities"]):
        raise StopChangeError("PLACE_ALREADY_IN_PLAN", "That place is already in this itinerary.")

    name = place_label(place, place_id)
    price, status = _dataset_cost(place, kind == "dining")
    adjustments = [{"code": "STOP_REPLACED", "dayNumber": day_number, "activityId": activity_id,
                    "fromPlaceId": activity["placeId"], "toPlaceId": place_id,
                    "estimatedCostVnd": price, "costStatus": status}]
    activity.update(placeId=place_id, estimatedCostVnd=price, costStatus=status,
                    reason=f"Changed by the traveller to {name}.")

    start, end = time_to_minutes(activity["startTime"]), time_to_minutes(activity["endTime"])
    minimum = known_number(place.get("minVisitMinutes"))
    if minimum is not None and end - start < minimum and start + minimum <= LAST_MINUTE:
        activity["endTime"] = _clock(int(start + minimum))
        adjustments.append({
            "code": "VISIT_EXTENDED", "dayNumber": day_number, "activityId": activity_id,
            "endTime": {"from": _clock(end), "to": activity["endTime"]},
            "userMessage": f"The visit to {name} was lengthened to {minutes_text(minimum)}, "
                           "its minimum visit time.",
        })
    return plan, adjustments


def rebuild_travel_legs(plan, day_index, dataset, transport_mode=None):
    """Legs of one day from the travel matrix; a pair without a row keeps null values."""
    activities = plan["days"][day_index]["activities"]
    legs = []
    for previous, following in zip(activities, activities[1:]):
        estimate = route_estimate(dataset, previous["placeId"], following["placeId"],
                                  transport_mode, use_coordinates=False) or {}
        legs.append({"fromPlaceId": previous["placeId"], "toPlaceId": following["placeId"],
                     "durationMin": estimate.get("durationMin"),
                     "distanceKm": estimate.get("distanceKm")})
    plan["days"][day_index]["travelLegs"] = legs


def _retime_adjustments(before, after):
    """One RETIMED entry per activity whose times retime_for_travel moved (any day)."""
    moved = []
    for day_before, day_after in zip(before["days"], after["days"]):
        for old, new in zip(day_before["activities"], day_after["activities"]):
            if (old["startTime"], old["endTime"]) != (new["startTime"], new["endTime"]):
                moved.append({"code": "RETIMED", "dayNumber": day_after["dayNumber"],
                              "activityId": new["activityId"],
                              "startTime": {"from": old["startTime"], "to": new["startTime"]},
                              "endTime": {"from": old["endTime"], "to": new["endTime"]}})
    return moved


def _conflicts(evaluation):
    return [{"code": check.get("code"), "path": check.get("path"),
             "userMessage": check.get("userMessage"),
             **({"fixSuggestion": check["fixSuggestion"]} if check.get("fixSuggestion") else {})}
            for check in evaluation.get("reasons") or [] if check.get("status") == "INFEASIBLE"]


def revalidate_stop_change(request, plan, change, dataset=None, supplemental_costs=None):
    """Apply one stop change, recompute times/legs/cost and run M4 feasibility again.

    Returns {status, plan, evaluation, change, adjustments, conflicts, warnings}.
    `conflicts` lists confirmed violations still left after the automatic fixes;
    when it is empty and status is not INFEASIBLE the plan can be saved.
    Raises StopChangeError for an invalid change and pydantic.ValidationError for an
    invalid request/plan; the API layer turns both into HTTP 422.
    """
    from app.schemas.travel_request import TravelRequest

    request = TravelRequest.model_validate(request).model_dump(mode="json", by_alias=True)
    if dataset is None:
        from app.services.data_service import load_dataset
        dataset = load_dataset(request=request)
    modes = (request.get("preferences") or {}).get("transportation") or []
    transport_mode = modes[0] if modes and isinstance(modes[0], str) else None

    changed, adjustments = apply_stop_change(plan, change, dataset)
    day_index, _ = _find_activity(changed, change["dayNumber"], change["activityId"])
    rebuild_travel_legs(changed, day_index, dataset, transport_mode)
    adjustments.append({"code": "TRAVEL_LEGS_REBUILT", "dayNumber": change["dayNumber"]})

    retimed = retime_for_travel(request, changed, dataset)
    adjustments.extend(_retime_adjustments(changed, retimed))
    final = CandidatePlan.model_validate(retimed).model_dump(mode="json")

    evaluation = evaluate_feasibility(request, final, dataset, supplemental_costs)
    return {
        "status": evaluation["status"],
        "plan": final,
        "evaluation": evaluation,
        "change": copy.deepcopy(change),
        "adjustments": adjustments,
        "conflicts": _conflicts(evaluation),
        "warnings": evaluation.get("warnings", []),
    }
