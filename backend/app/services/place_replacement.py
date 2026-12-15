"""TPVA-107: replace one itinerary place using trusted dataset evidence."""

from copy import deepcopy
import math

from pydantic import ValidationError

from app.algorithms.retime import retime_for_travel
from app.algorithms.validation_common import route_estimate
from app.schemas.candidate_plan import CandidatePlan
from app.services.data_service import load_dataset
from app.services.input_service import validate_travel_request
from app.services.planning_service import revalidate_plan
from app.services.price_evidence import price_evidence_status


class ReplacementError(Exception):
    def __init__(self, code, message, status_code=422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _place(dataset, place_id, kind):
    collection = "dining" if kind == "dining" else "attractions"
    matches = [
        place for place in dataset.get(collection, [])
        if isinstance(place, dict) and place.get("id") == place_id
    ]
    return matches[0] if len(matches) == 1 else None


def replace_place(
    request,
    plan,
    day_number,
    activity_id,
    new_place_id,
    *,
    dataset=None,
    candidate_plans=None,
):
    """Replace one stop, rebuild travel legs, retime and re-evaluate."""

    try:
        request = validate_travel_request(request).model_dump(
            mode="json", by_alias=True
        )
        original = CandidatePlan.model_validate(plan).model_dump(
            mode="json"
        )
    except ValidationError as exc:
        raise ReplacementError(
            "INVALID_INPUT", "Invalid travel request or itinerary."
        ) from exc

    if dataset is None:
        dataset = load_dataset(request=request)

    if (
        not isinstance(day_number, int)
        or isinstance(day_number, bool)
        or day_number < 1
        or not isinstance(activity_id, str)
        or not activity_id
        or not isinstance(new_place_id, str)
        or not new_place_id
    ):
        raise ReplacementError(
            "INVALID_SELECTION", "Invalid stop selection."
        )

    if candidate_plans is not None:
        if not isinstance(candidate_plans, list) or not 1 <= len(candidate_plans) <= 3:
            raise ReplacementError(
                "INVALID_CANDIDATES", "Provide 1 to 3 candidate plans."
            )
        try:
            pool = [
                CandidatePlan.model_validate(item).model_dump(mode="json")
                for item in candidate_plans
            ]
        except ValidationError as exc:
            raise ReplacementError(
                "INVALID_CANDIDATES", "Invalid candidate plans."
            ) from exc

        ids = [item["planId"] for item in pool]
        if len(set(ids)) != len(ids) or ids.count(original["planId"]) != 1:
            raise ReplacementError(
                "INVALID_CANDIDATES",
                "Candidates must have unique IDs and include the edited plan.",
            )

        selected = next(
            item for item in pool
            if item["planId"] == original["planId"]
        )
        if selected != original:
            raise ReplacementError(
                "INVALID_CANDIDATES",
                "Selected candidate does not match the supplied plan.",
            )

        candidate_plans = pool

    revised = deepcopy(original)

    days = [
        day for day in revised["days"]
        if day["dayNumber"] == day_number
    ]

    if len(days) != 1:
        raise ReplacementError(
            "DAY_NOT_FOUND", "The selected day does not exist.", 404
        )

    day = days[0]
    activities = [
        activity for activity in day["activities"]
        if activity["activityId"] == activity_id
    ]

    if len(activities) != 1:
        raise ReplacementError(
            "ACTIVITY_NOT_FOUND",
            "The selected activity does not exist.",
            404,
        )

    activity = activities[0]
    old_place_id = activity["placeId"]

    if new_place_id == old_place_id:
        raise ReplacementError(
            "SAME_PLACE", "Choose a different place."
        )

    kind = activity["type"]
    replacement = _place(dataset, new_place_id, kind)

    if replacement is None:
        raise ReplacementError(
            "PLACE_NOT_FOUND",
            "No supported replacement place was found.",
            404,
        )

    for other_day in revised["days"]:
        for other in other_day["activities"]:
            if (
                other["activityId"] != activity_id
                and other["placeId"] == new_place_id
            ):
                raise ReplacementError(
                    "DUPLICATE_PLACE",
                    "This place is already in the itinerary."
                )

    destination = replacement.get("destinationId")
    if destination != revised["destinationId"]:
        raise ReplacementError(
            "DESTINATION_MISMATCH",
            "The replacement is outside the trip destination."
        )

    dining = kind == "dining"
    field = "avgPricePerPersonVnd" if dining else "priceVnd"
    price = replacement.get(field)
    status = price_evidence_status(replacement, dining=dining)

    # Do not accept malformed or fabricated price evidence.
    if (
        isinstance(price, bool)
        or (
            price is not None
            and (
                not isinstance(price, (int, float))
                or not math.isfinite(price)
                or price < 0
            )
        )
    ):
        price = None
        status = "NO_DATA"

    activity["placeId"] = new_place_id
    activity["estimatedCostVnd"] = price
    activity["costStatus"] = status
    activity["reason"] = "Place replaced by the traveler."

    # Only rebuild the edited day's directed legs.
    # Unknown evidence stays null, never an invented zero.
    ordered = day["activities"]
    legs = []

    for previous, following in zip(ordered, ordered[1:]):
        origin = previous["placeId"]
        destination = following["placeId"]

        evidence = route_estimate(
            dataset,
            origin,
            destination,
            use_coordinates=False,
        )

        legs.append({
            "fromPlaceId": origin,
            "toPlaceId": destination,
            "durationMin": (
                evidence.get("durationMin") if evidence else None
            ),
            "distanceKm": (
                evidence.get("distanceKm") if evidence else None
            ),
        })

    day["travelLegs"] = legs

    revised = retime_for_travel(request, revised, dataset)

    result = revalidate_plan(
        request,
        revised,
        dataset=dataset,
        candidate_plans=candidate_plans,
    )

    warnings = []

    for check in result["evaluation"].get("reasons", []):
        warnings.append({
            "code": check.get("code"),
            "message": check.get("userMessage") or check.get("message"),
            "path": check.get("path"),
        })

    result["warnings"] = warnings
    result["replacedPlace"] = {
        "activityId": activity_id,
        "previousPlaceId": old_place_id,
        "newPlaceId": new_place_id,
    }

    return result
