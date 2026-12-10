"""Compact internal LLM output and deterministic plan hydration."""

from uuid import uuid4
from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict, Field, StrictStr

from app.schemas.candidate_plan import CandidatePlan, Id, HHMM
from app.algorithms.validation_common import route_estimate
from app.services.price_evidence import price_evidence_status


class CompactBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CompactActivity(CompactBase):
    placeId: Id
    startTime: HHMM
    endTime: HHMM
    reason: StrictStr


class CompactDay(CompactBase):
    activities: list[CompactActivity]


class CompactPlan(CompactBase):
    title: StrictStr
    theme: Id
    differenceSummary: Id
    destinationId: Id
    hotelId: Id | None
    days: list[CompactDay] = Field(min_length=1)
    missingData: list[StrictStr]
    assumptions: list[StrictStr]


COMPACT_PLAN_SCHEMA = CompactPlan.model_json_schema()


def hydrate_plan(raw, context, start_date):
    compact = CompactPlan.model_validate(raw).model_dump()

    attractions = {
        p["id"]: p
        for p in context.get("attractions", [])
    }

    dining = {
        p["id"]: p
        for p in context.get("dining", [])
    }

    matrix_pairs = {
        (leg.get("from"), leg.get("to"))
        for leg in context.get(
            "travelMatrix",
            context.get("travel_matrix", [])
        )
    }

    first_date = date.fromisoformat(start_date)

    result = {
        "planId": f"plan-{uuid4().hex[:12]}",
        "title": compact["title"],
        "theme": compact["theme"],
        "differenceSummary": compact["differenceSummary"],
        "destinationId": compact["destinationId"],
        "hotelId": compact["hotelId"],
        "days": [],
        "missingData": compact["missingData"],
        "assumptions": compact["assumptions"],
    }

    for day_number, day in enumerate(compact["days"], 1):
        activities = []
        travel_legs = []

        for index, item in enumerate(day["activities"], 1):
            pid = item["placeId"]

            if pid in attractions:
                place = attractions[pid]
                is_dining = False
            elif pid in dining:
                place = dining[pid]
                is_dining = True
            else:
                raise ValueError(f"Unknown placeId: {pid}")

            price_field = (
                "avgPricePerPersonVnd"
                if is_dining
                else "priceVnd"
            )

            price = place.get(price_field)

            status = price_evidence_status(
                place, dining=is_dining
            )

            activities.append({
                "activityId": f"d{day_number}-a{index}",
                "placeId": pid,
                "type": (
                    "dining" if is_dining else "sightseeing"
                ),
                "startTime": item["startTime"],
                "endTime": item["endTime"],
                "estimatedCostVnd": price,
                "costStatus": status,
                "reason": item["reason"],
            })

        for previous, following in zip(
            activities, activities[1:]
        ):
            origin = previous["placeId"]
            target = following["placeId"]

            reference = {}

            if (origin, target) in matrix_pairs:
                reference = route_estimate(
                    context,
                    origin,
                    target,
                    use_coordinates=False,
                ) or {}

            travel_legs.append({
                "fromPlaceId": origin,
                "toPlaceId": target,
                "durationMin": reference.get("durationMin"),
                "distanceKm": reference.get("distanceKm"),
            })

        result["days"].append({
            "dayNumber": day_number,
            "date": (
                first_date + timedelta(days=day_number - 1)
            ).isoformat(),
            "activities": activities,
            "travelLegs": travel_legs,
        })

    return CandidatePlan.model_validate(result).model_dump()


def compact_repair_input(plan):
    """Remove backend-owned fields from repair input."""
    from copy import deepcopy

    result = deepcopy(plan)

    result.pop("planId", None)

    for day in result.get("days", []):
        if not isinstance(day, dict):
            continue

        for key in ("dayNumber", "date", "travelLegs"):
            day.pop(key, None)

        for activity in day.get("activities", []):
            if not isinstance(activity, dict):
                continue

            for key in (
                "activityId",
                "type",
                "estimatedCostVnd",
                "costStatus",
            ):
                activity.pop(key, None)

    return result
