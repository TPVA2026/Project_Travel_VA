"""Generate + validate a candidate itinerary (M3).

The LLM only PROPOSES a plan. Output stays UNVERIFIED: only M4's deterministic
checks (/itineraries/evaluate) may mark it FEASIBLE.
"""
import json
import re
from pathlib import Path

from pydantic import ValidationError

from app.algorithms.validation_common import route_estimate
from app.schemas.candidate_plan import CandidatePlan
from app.services.ai.context_builder import (
    MIN_DAILY_PLACES, build_context, supported_place_ids, valid_destination_ids,
)
from app.services.ai.freemodel_client import AIError, request_text
from app.services.ai.opening_hours import check_activity_hours
from app.services.ai.prompt_templates import build_prompt
from app.services.data_service import load_dataset
from app.services.price_evidence import price_evidence_status

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "candidate_plan.schema.json"
with open(SCHEMA_PATH, encoding="utf-8") as _f:
    CANDIDATE_PLAN_SCHEMA = json.load(_f)  # sent to AI; the Pydantic CandidatePlan model is the gate


def _format_errors(exc: ValidationError) -> list[str]:
    return [
        f"${''.join(f'[{p}]' if isinstance(p, int) else f'.{p}' for p in e['loc'])}: {e['msg']}"
        for e in exc.errors()
    ]


def validate_schema(plan) -> list[str]:
    """Pydantic validation of the CandidatePlan contract; [] means valid."""
    try:
        CandidatePlan.model_validate(plan)
    except ValidationError as e:
        return _format_errors(e)
    return []


def check_grounding(plan: dict, dataset: dict, *, check_hours: bool = True) -> list[str]:
    """Every placeId must exist in the dataset, times must not overlap, and cost
    value + status must agree with the curated dataset (not with the model's opinion).

    M3 checks known dataset opening-hour boundaries. Full duration, budget and real-world feasibility remain with M4."""
    dest_ids = valid_destination_ids(dataset)
    if not dest_ids:
        return ["No valid destination IDs available for grounding"]
    if plan["destinationId"] not in dest_ids:
        return [f"unknown destinationId {plan['destinationId']}"]
    places = {p["id"]: p for p in [*dataset.get("attractions", []), *dataset.get("dining", [])]}
    kind = {**{p["id"]: "dining" for p in dataset.get("dining", [])}, **{p["id"]: "sightseeing" for p in dataset.get("attractions", [])}}
    matrix = {}
    for leg in dataset.get("travelMatrix", dataset.get("travel_matrix", [])):
        pair = (leg.get("from"), leg.get("to"))
        reference = route_estimate(dataset, *pair, use_coordinates=False)
        matrix[pair] = reference or {
            "durationMin": None, "distanceKm": None,
        }
    errs: list[str] = []

    hotel_id = plan.get("hotelId")

    if hotel_id is not None:
        matches = [
            h for h in dataset.get("hotels", [])
            if h.get("id") == hotel_id
        ]

        if len(matches) != 1:
            errs.append(f"unknown or duplicate hotelId {hotel_id}")
        elif matches[0].get("destinationId") != plan["destinationId"]:
            errs.append(
                f"hotelId {hotel_id} does not belong to "
                f"destinationId {plan['destinationId']}"
            )

    # Explicit dataset relationships are authoritative; absent mappings are not guessed.
    for day in plan["days"]:
        used_ids = {a["placeId"] for a in day["activities"]}
        used_ids.update(pid for leg in day["travelLegs"]
                        for pid in (leg["fromPlaceId"], leg["toPlaceId"]))
        for pid in sorted(used_ids):
            place = places.get(pid)
            if place and "destinationId" in place:
                if place["destinationId"] != plan["destinationId"]:
                    errs.append(f"placeId {pid} does not belong to destinationId {plan['destinationId']}")
    for d in plan["days"]:
        acts = sorted(d["activities"], key=lambda a: a["startTime"])
        for i, a in enumerate(acts):
            day = d["dayNumber"]
            if a["placeId"] not in places:
                errs.append(f"day {day}: unknown placeId {a['placeId']}")
            if a["startTime"] >= a["endTime"]:
                errs.append(f"day {day}: {a['activityId']} ends before it starts")
            if i > 0 and acts[i - 1]["endTime"] > a["startTime"]:
                errs.append(f"day {day}: {a['activityId']} overlaps previous")
            if a["estimatedCostVnd"] is None and a["costStatus"] == "KNOWN":
                errs.append(f"{a['activityId']}: null cost marked KNOWN")
            pl = places.get(a["placeId"])
            if pl:
                if check_hours:
                    hours_error = check_activity_hours(a, pl)
                    if hours_error:
                        errs.append(hours_error)
                if kind[a["placeId"]] != a["type"]:
                    errs.append(f"{a['activityId']}: type {a['type']} does not match place {a['placeId']} ({kind[a['placeId']]})")
                price = pl.get("priceVnd", pl.get("avgPricePerPersonVnd"))
                if price is not None and a["costStatus"] != "NO_DATA" and a["estimatedCostVnd"] != price:
                    errs.append(f"{a['activityId']}: cost {a['estimatedCostVnd']} != dataset price {price} for {a['placeId']}")
                if price is None and (a["estimatedCostVnd"] is not None or a["costStatus"] != "NO_DATA"):
                    errs.append(f"{a['activityId']}: dataset has no price for {a['placeId']}; must be null/NO_DATA")
                expected_status = price_evidence_status(pl, dining=kind[a["placeId"]] == "dining")
                # The dataset owns this label. A model that copies the price but writes KNOWN must not sink the plan.
                if a["costStatus"] == "KNOWN" and expected_status == "UNVERIFIED":
                    a["costStatus"] = "UNVERIFIED"
        errs.extend(_check_travel_legs(d, places, matrix))
    return errs


def _check_travel_legs(day: dict, places: dict, matrix: dict) -> list[str]:
    """Legs may only join supported places; durations/distances must equal the dataset values
    (null when the dataset has none) - the LLM must not invent travel times.
    For estimated legs null is also accepted: M4 reads the estimate from the dataset."""
    errs = []
    for leg in day["travelLegs"]:
        f, t = leg["fromPlaceId"], leg["toPlaceId"]
        for pid in (f, t):
            if pid not in places:
                errs.append(f"day {day['dayNumber']}: travel leg uses unknown placeId {pid}")
        ref = matrix.get((f, t)) or {}
        for key in ("durationMin", "distanceKm"):
            expected = ref.get(key)
            if ref.get("estimated") and leg[key] is None:
                continue
            if leg[key] != expected:
                errs.append(f"day {day['dayNumber']}: travel leg {f}->{t} {key} must be {expected} per dataset, got {leg[key]}")
    return errs


def check_daily_places(plan: dict) -> list[str]:
    errors = []

    for day in plan["days"]:
        places = {
            activity["placeId"]
            for activity in day["activities"]
            if activity["type"] == "sightseeing"
        }

        if len(places) < MIN_DAILY_PLACES:
            errors.append(
                f"Day {day['dayNumber']} requires at least "
                f"{MIN_DAILY_PLACES} distinct sightseeing places, "
                f"but received {len(places)}."
            )

    return errors


CANDIDATE_THEME_DIRECTIONS = (
    "Heritage, history and cultural landmarks",
    "Local lifestyle, food and authentic experiences",
    "Nature, scenery and relaxation",
    "Architecture, photography and hidden gems",
    "Scenic exploration and distinctive local attractions",
    "A balanced discovery route with less-used supported places",
)


def check_candidate_metadata(plan: dict) -> list[str]:
    errors = []

    for field in ("theme", "differenceSummary"):
        value = plan.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} must be a nonempty string")

    return errors


def duplicate_candidate_theme(plan: dict, previous_plans: list[dict]) -> bool:
    theme = " ".join((plan.get("theme") or "").casefold().split())

    if not theme:
        return False

    return any(
        theme == " ".join(
            (other.get("theme") or "").casefold().split()
        )
        for other in previous_plans
    )


def candidate_theme_hint(attempt: int) -> str:
    return CANDIDATE_THEME_DIRECTIONS[
        attempt % len(CANDIDATE_THEME_DIRECTIONS)
    ]


def generate_candidate(
        request: dict,
        dataset: dict | None = None,
        *,
        previous_plans: list[dict] | None = None,
        check_hours: bool = True,
        repair_invalid: bool = False,
        trip_history: list[dict] | None = None,
        theme_hint: str | None = None,
        **client_kwargs,
    ) -> dict:
    """Return a schema-valid, dataset-grounded candidate plan (still UNVERIFIED).

    `dataset` defaults to the M2 repository. `client_kwargs` go to freemodel_client.request_text
    (api_key, model, timeout_s, max_retries, client, sleep) - `client` is used by tests.
    """
    dataset = load_dataset(request=request) if dataset is None else dataset
    context = build_context(request, dataset)
    if not valid_destination_ids(context):
        raise AIError(
            "NO_DATA", "The selected destination is not supported by the current dataset.", 422
        )
    if not supported_place_ids(context):  # never ask the LLM to plan without real places: it would invent them
        raise AIError("NO_DATA", "No supported places in the curated dataset for this request", 422)
    if trip_history:
        allowed_ids = supported_place_ids(context)
        filtered_history = []

        for trip in trip_history:
            days = []

            for day in trip.get("days", []):
                places = [
                    place_id
                    for place_id in day.get("placeIds", [])
                    if place_id in allowed_ids
                ]

                if places:
                    days.append({"placeIds": places})

            if days:
                filtered_history.append({"days": days})

        trip_history = filtered_history


    text = request_text(
        build_prompt(
            request,
            context,
            previous_plans=previous_plans,
            **({"theme_hint": theme_hint} if theme_hint else {}),
            **({"trip_history": trip_history} if trip_history else {}),
        ),
        CANDIDATE_PLAN_SCHEMA,
        **client_kwargs,
    )

    try:
        raw = json.loads(text)
    except ValueError:
        raise AIError("MALFORMED", "Model output is not valid JSON") from None

    try:
        plan = CandidatePlan.model_validate(raw).model_dump()
    except ValidationError as exc:
        plan = None
        errors = _format_errors(exc)
    else:
        errors = check_grounding(
            plan, context, check_hours=check_hours
        )
        errors.extend(check_daily_places(plan))
        if theme_hint:
            errors.extend(check_candidate_metadata(plan))

    if errors:

        if repair_invalid and isinstance(raw, dict):
            feedback = [
                {
                    "status": "INFEASIBLE",
                    "code": "INVALID_PLAN",
                    "message": str(error)
                }
                for error in errors
            ]

            try:
                repaired = generate_repaired_candidate(
                    request,
                    previous_plan=raw,
                    feedback=feedback,
                    dataset=dataset,
                    **client_kwargs,
                )
            except AIError as exc:
                raise

            remaining = check_grounding(
                repaired, context, check_hours=check_hours
            )
            remaining.extend(check_daily_places(repaired))
            if theme_hint:
                remaining.extend(check_candidate_metadata(repaired))

            if remaining:
                raise AIError(
                    "INVALID_PLAN",
                    "Repair failed validation",
                    422,
                    remaining
                )

            return repaired

        raise AIError(
            "INVALID_PLAN",
            "Plan failed schema/grounding checks",
            422,
            errors
        )

    return plan



def _candidate_signature(plan: dict) -> tuple:
    """Identify a plan by its ordered places on each day."""

    return tuple(
        (
            day["dayNumber"],
            tuple(
                activity["placeId"]
                for activity in sorted(
                    day["activities"],
                    key=lambda a: a["startTime"],
                )
            ),
        )
        for day in sorted(
            plan["days"],
            key=lambda d: d["dayNumber"],
        )
    )


def _unique_plan_id(plan: dict, seen_ids: set[str]) -> None:
    """Keep planId unique so ranking can compare every generated candidate."""
    base = str(plan.get("planId") or "").strip()
    if not base:
        return
    candidate = base
    suffix = 2
    while candidate in seen_ids:
        candidate = f"{base}-{suffix}"
        suffix += 1
    plan["planId"] = candidate
    seen_ids.add(candidate)




def generate_candidates(
    request: dict,
    dataset: dict | None = None,
    count: int = 3,
    *,
    warnings: list[str] | None = None,
    **client_kwargs,
) -> list[dict]:
    """Generate up to count distinct candidates with bounded attempts."""

    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise ValueError("count must be a positive integer")

    dataset = load_dataset(request=request) if dataset is None else dataset

    from app.algorithms.diversity import too_similar_to_any

    candidates = []
    seen = set()
    seen_ids: set[str] = set()
    max_attempts = count * 3

    for attempt in range(max_attempts):
        if len(candidates) == count:
            break

        try:
            plan = generate_candidate(
                request,
                dataset,
                previous_plans=candidates.copy(),
                theme_hint=candidate_theme_hint(attempt),
                **client_kwargs,
            )
        except AIError as exc:
            if candidates and exc.code in ("MALFORMED", "INVALID_PLAN", "EMPTY"):
                if warnings is not None:
                    warnings.append(f"Candidate generation stopped: {exc.code}")
                break
            raise

        signature = _candidate_signature(plan)

        if (
            signature in seen
            or too_similar_to_any(plan, candidates)
            or duplicate_candidate_theme(plan, candidates)
        ):
            continue

        _unique_plan_id(plan, seen_ids)
        seen.add(signature)
        candidates.append(plan)

    if len(candidates) < count and warnings is not None:
        warnings.append(
            f"Only {len(candidates)} distinct candidates generated; "
            f"requested {count}"
        )

    return candidates


def generate_repaired_candidate(
    request: dict,
    previous_plan: dict,
    feedback: list[dict],
    dataset: dict | None = None,
    **client_kwargs,
) -> dict:
    """Generate one corrected candidate from M4 feedback, still UNVERIFIED."""
    if not feedback:
        raise ValueError("feedback must not be empty")

    dataset = load_dataset(request=request) if dataset is None else dataset
    context = build_context(request, dataset)

    if not valid_destination_ids(context) or not supported_place_ids(context):
        raise AIError("NO_DATA", "No supported planning data for repair", 422)

    text = request_text(
        build_prompt(
            request,
            context,
            repair_plan=previous_plan,
            repair_feedback=feedback,
        ),
        CANDIDATE_PLAN_SCHEMA,
        **client_kwargs,
    )

    try:
        raw = json.loads(text)
    except ValueError:
        raise AIError("MALFORMED", "Repair output is not valid JSON") from None

    try:
        plan = CandidatePlan.model_validate(raw).model_dump()
    except ValidationError as exc:
        raise AIError(
            "INVALID_PLAN",
            "Repaired plan failed schema checks",
            422,
            _format_errors(exc),
        ) from None

    errors = check_grounding(plan, context, check_hours=False)
    if errors:
        raise AIError(
            "INVALID_PLAN",
            "Repaired plan failed grounding checks",
            422,
            errors,
        )

    return plan


def generate_revised_candidate(
    request: dict,
    previous_plan: dict,
    revision_change: dict,
    dataset: dict | None = None,
    **client_kwargs,
) -> dict:
    """Revise an existing itinerary using AI; result remains UNVERIFIED."""
    dataset = load_dataset(request=request) if dataset is None else dataset
    context = build_context(request, dataset)

    if not valid_destination_ids(context) or not supported_place_ids(context):
        raise AIError(
            "NO_DATA", "No supported planning data for revision", 422
        )

    try:
        original = CandidatePlan.model_validate(previous_plan).model_dump()
    except ValidationError as exc:
        raise AIError(
            "INVALID_PLAN", "Original plan failed schema checks",
            422, _format_errors(exc),
        ) from None

    text = request_text(
        build_prompt(
            request,
            context,
            revision_plan=original,
            revision_change=revision_change,
        ),
        CANDIDATE_PLAN_SCHEMA,
        **client_kwargs,
    )

    try:
        raw = json.loads(text)
    except ValueError:
        raise AIError(
            "MALFORMED", "Revision output is not valid JSON"
        ) from None

    try:
        plan = CandidatePlan.model_validate(raw).model_dump()
    except ValidationError as exc:
        raise AIError(
            "INVALID_PLAN", "Revised plan failed schema checks",
            422, _format_errors(exc),
        ) from None

    errors = check_grounding(plan, context)

    if errors:
        raise AIError(
            "INVALID_PLAN", "Revised plan failed grounding checks",
            422, errors,
        )

    return plan
