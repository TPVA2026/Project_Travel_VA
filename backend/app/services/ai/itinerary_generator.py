"""Generate + validate a candidate itinerary (M3).

The LLM only PROPOSES a plan. Output stays UNVERIFIED: only M4's deterministic
checks (/itineraries/evaluate) may mark it FEASIBLE.
"""
import json
import copy
import logging
import re
from pathlib import Path

from pydantic import ValidationError

from app.algorithms.validation_common import route_estimate
from app.algorithms.feasibility import check_transfer, time_to_minutes, evaluate_feasibility
from app.schemas.candidate_plan import CandidatePlan
from app.services.ai.compact_plan import (
    COMPACT_PLAN_SCHEMA,
    hydrate_plan,
    compact_repair_input,
)
from app.services.ai.context_builder import (
    MIN_DAILY_PLACES, build_context, supported_place_ids, valid_destination_ids,
)
from app.services.ai.freemodel_client import AIError, request_text
from app.services.ai.indexed_routes import IndexedRoutes
from app.services.ai.opening_hours import check_activity_hours
from app.services.ai.local_repair import repair_schedule
from app.services.ai.schedule_rebuilder import rebuild_candidate
from app.services.ai.prompt_templates import build_prompt
from app.services.ai.context_builder import planning_travel_times
from app.services.data_service import load_dataset
from app.services.ai.planning_price import planning_price, planning_cost_status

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
    indexed = IndexedRoutes(dataset)
    matrix = {}
    for pair in indexed.routes:
        reference = indexed.estimate(*pair, use_coordinates=False)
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
                price = planning_price(pl, dining=kind[a["placeId"]] == "dining")
                if price is not None and a["costStatus"] != "NO_DATA" and a["estimatedCostVnd"] != price:
                    errs.append(f"{a['activityId']}: cost {a['estimatedCostVnd']} != dataset price {price} for {a['placeId']}")
                if price is None and (a["estimatedCostVnd"] is not None or a["costStatus"] != "NO_DATA"):
                    errs.append(f"{a['activityId']}: dataset has no price for {a['placeId']}; must be null/NO_DATA")
                # Do not downgrade numeric costs using price_evidence_status.
                # Existing imported/legacy plans may conservatively say NO_DATA;
                # M4 evaluates incomplete costs rather than returning HTTP 422.
        errs.extend(_check_travel_legs(d, places, matrix))
    return errs


def check_accommodation(plan: dict, request: dict, context: dict) -> list[str]:
    """Request a supported hotel for multi-day trips when accommodation exists.

    Do not invent a hotel if the dataset has none; that stays missing evidence
    for M4. A structured explicit opt-out takes priority.
    """
    if request.get("durationDays", len(plan.get("days", []))) < 2:
        return []
    preferences = request.get("preferences") or {}
    if not isinstance(preferences, dict):
        preferences = {}
    accommodation = preferences.get("accommodation")
    if accommodation is False or (
        isinstance(accommodation, str)
        and accommodation.strip().casefold() in ("none", "no", "declined")
    ):
        return []
    hotels = [
        h for h in context.get("hotels", [])
        if h.get("destinationId") == plan.get("destinationId")
    ]
    if hotels and not plan.get("hotelId"):
        return ["Multi-day trip requires a supported hotelId when hotel data exists"]
    return []


def check_transfer_gaps(plan: dict, dataset: dict) -> list[str]:
    errors = []

    for day in plan["days"]:
        activities = day["activities"]

        for previous, following in zip(activities, activities[1:]):
            origin = previous["placeId"]
            target = following["placeId"]

            estimate = route_estimate(dataset, origin, target)
            duration = estimate["durationMin"] if estimate else None

            status = check_transfer(
                previous["endTime"],
                following["startTime"],
                duration,
            )

            if status == "INFEASIBLE":
                end = time_to_minutes(previous["endTime"])
                start = time_to_minutes(following["startTime"])
                gap = start - end if start is not None and end is not None else None

                errors.append(
                    f"TRANSFER_GAP: Day {day['dayNumber']}, "
                    f"{origin} -> {target}: "
                    f"required {duration} minutes, available {gap} minutes. "
                    "Choose closer places or rebuild the daily route."
                )

    return errors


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


MIN_DAILY_DINING = 2


def check_daily_dining(plan: dict) -> list[str]:
    errors = []

    for day in plan["days"]:
        dining_ids = [
            activity["placeId"]
            for activity in day["activities"]
            if activity["type"] == "dining"
        ]
        dining_places = set(dining_ids)

        if len(dining_places) < MIN_DAILY_DINING:
            errors.append(
                f"Day {day['dayNumber']} requires at least "
                f"{MIN_DAILY_DINING} distinct dining places, "
                f"but received {len(dining_places)}."
            )
        elif len(dining_ids) > len(dining_places):
            seen = set()
            dups = []
            for pid in dining_ids:
                if pid in seen and pid not in dups:
                    dups.append(pid)
                seen.add(pid)
            errors.append(
                f"Day {day['dayNumber']} repeats dining placeId(s) "
                f"{', '.join(dups)} on the same day; choose a different restaurant for each meal."
            )

    return errors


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


def prepare_generation_context(
    request,
    dataset,
    *,
    theme_hint=None,
    previous_plans=None,
):
    """Prepare shared or candidate-specific planning data."""

    if theme_hint:
        context = build_context(
            request,
            dataset,
            theme_hint=theme_hint,
            previous_plans=previous_plans,
        )
    else:
        context = build_context(request, dataset)

    context["planningTravelTimes"] = planning_travel_times(
        context, dataset
    )

    from app.services.ai.geographic_context import build_geographic_groups

    context["geographicGroups"] = build_geographic_groups(context)

    from app.services.ai.meal_context import build_meal_options

    context["mealOptions"] = build_meal_options(context)

    return context


def try_grounded_rebuild(plan, request, context, dataset, *,
                         previous_plans=None, check_hours=True,
                         theme_hint=None, force=False):
    """Fast deterministic recovery, accepting only fully grounded plans.

    Try the model's limited catalog first. Large destinations may have enough
    real nearby options only outside that prompt-sized subset; the extended
    catalog is used locally, NEVER added to the model prompt.
    """
    from datetime import date, timedelta

    contexts = [context]
    try:
        extended = build_context(request, dataset, limit_places=False)
        scoped_ids = supported_place_ids(context)
        if supported_place_ids(extended) - scoped_ids:
            contexts.append(extended)
    except (TypeError, ValueError):
        # Invalid catalog does not become fabricated planning evidence.
        pass

    start_date = (request.get("travelPeriod") or {}).get("startDate")
    for repair_context in contexts:
        for variant in range(2):
            candidate = rebuild_candidate(
                plan, request, repair_context, dataset,
                previous_plans=previous_plans, variant=variant, force=force,
            )
            if candidate is None:
                break
            problems = validate_schema(candidate)
            if problems:
                continue
            problems.extend(check_grounding(
                candidate, repair_context, check_hours=check_hours
            ))
            problems.extend(check_daily_places(candidate))
            problems.extend(check_daily_dining(candidate))
            problems.extend(check_accommodation(candidate, request, repair_context))
            problems.extend(check_transfer_gaps(candidate, dataset))
            if theme_hint:
                problems.extend(check_candidate_metadata(candidate))
            must_visit = set(repair_context.get("mustVisitPlaceIds") or [])
            planned_ids = {
                a["placeId"]
                for d in candidate["days"]
                for a in d["activities"]
            }
            if not must_visit.issubset(planned_ids):
                problems.append(
                    "Rebuilt plan excludes mandatory supported places: "
                    + ", ".join(sorted(must_visit - planned_ids))
                )
            if previous_plans:
                from app.algorithms.diversity import too_similar_to_any
                if too_similar_to_any(candidate, previous_plans):
                    problems.append("Rebuilt candidate too similar to previous options")
                elif duplicate_candidate_theme(candidate, previous_plans):
                    # Theme labels are descriptive, not claimed evidence.
                    # Name the genuinely new place to describe the route.
                    prior_ids = {
                        a["placeId"]
                        for p in previous_plans for d in p.get("days", [])
                        for a in d.get("activities", [])
                    }
                    catalog = {
                        p["id"]: p.get("name", p["id"])
                        for p in repair_context.get("attractions", [])
                        + repair_context.get("dining", [])
                    }
                    new_places = [
                        a["placeId"] for d in candidate["days"]
                        for a in d["activities"]
                        if a["placeId"] not in prior_ids
                    ]
                    if new_places:
                        candidate["theme"] = (
                            "Discovering " + catalog.get(new_places[0], new_places[0])
                        )
                        candidate["differenceSummary"] = (
                            "Different supported sights and dining stops "
                            "with schedule-aware travel gaps."
                        )
                    if duplicate_candidate_theme(candidate, previous_plans):
                        problems.append("Rebuilt candidate theme still duplicated")
            if len(candidate["days"]) != request["durationDays"]:
                problems.append("Rebuilt day count does not match durationDays")
            if start_date:
                expected = [
                    (date.fromisoformat(start_date) + timedelta(days=i)).isoformat()
                    for i in range(request["durationDays"])
                ]
                if [d["date"] for d in candidate["days"]] != expected:
                    problems.append("Rebuilt dates do not match request")
                if [d["dayNumber"] for d in candidate["days"]] != list(
                    range(1, request["durationDays"] + 1)
                ):
                    problems.append("Rebuilt day numbers do not match request")
            if not problems and all(
                field in request for field in (
                    "budget", "travelers", "travelPeriod",
                    "departureLocation", "durationDays",
                )
            ):
                # The M4 evaluator is the authority for the user's budget,
                # route/daily limits and visiting-hours constraints. Never
                # return a locally rebuilt plan known to be INFEASIBLE.
                verdict = evaluate_feasibility(request, candidate, dataset)
                if verdict.get("status") == "INFEASIBLE":
                    problems.append("M4 rejects rebuilt candidate as infeasible")
            if not problems:
                return candidate
    return None


def generate_candidate(
        request: dict,
        dataset: dict | None = None,
        *,
        previous_plans: list[dict] | None = None,
        check_hours: bool = True,
        repair_invalid: bool = False,
        trip_history: list[dict] | None = None,
        theme_hint: str | None = None,
        prepared_context: dict | None = None,
    **client_kwargs,
    ) -> dict:
    """Return a schema-valid, dataset-grounded candidate plan (still UNVERIFIED).

    `dataset` defaults to the M2 repository. `client_kwargs` go to freemodel_client.request_text
    (api_key, model, timeout_s, max_retries, client, sleep) - `client` is used by tests.
    """
    dataset = load_dataset(request=request) if dataset is None else dataset
    if theme_hint:
        context = prepare_generation_context(
            request,
            dataset,
            theme_hint=theme_hint,
            previous_plans=previous_plans,
        )

        logging.getLogger("uvicorn.error").info(
            "[AI] CANDIDATE_CONTEXT theme=%s attractions=%s dining=%s",
            theme_hint,
            len(context.get("attractions", [])),
            len(context.get("dining", [])),
        )
    else:
        context = (
            prepare_generation_context(request, dataset)
            if prepared_context is None
            else copy.deepcopy(prepared_context)
        )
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


    start_date = (
        request.get("travelPeriod") or {}
    ).get("startDate")

    use_compact = bool(start_date)

    logging.getLogger("uvicorn.error").info(
        "[AI] OUTPUT_FORMAT=%s",
        "COMPACT" if use_compact else "FULL",
    )

    text = request_text(
        build_prompt(
            request,
            context,
            previous_plans=previous_plans,
            **({"theme_hint": theme_hint} if theme_hint else {}),
            **({"trip_history": trip_history} if trip_history else {}),
            compact_dataset=use_compact,
        ),
        (
            COMPACT_PLAN_SCHEMA
            if use_compact
            else CANDIDATE_PLAN_SCHEMA
        ),
        **client_kwargs,
    )

    try:
        raw = json.loads(text)
    except ValueError:
        raise AIError("MALFORMED", "Model output is not valid JSON") from None

    try:
        if use_compact:
            plan = hydrate_plan(raw, context, start_date)

            if len(plan["days"]) != request["durationDays"]:
                raise ValueError(
                    "Generated day count does not match durationDays"
                )

            raw = plan
        else:
            plan = CandidatePlan.model_validate(raw).model_dump()
    except ValidationError as exc:
        plan = None
        errors = _format_errors(exc)
    except ValueError as exc:
        plan = None
        errors = [str(exc)]
    else:
        errors = check_grounding(
            plan, context, check_hours=check_hours
        )
        errors.extend(check_daily_places(plan))
        errors.extend(check_accommodation(plan, request, context))
        errors.extend(check_daily_dining(plan))
        errors.extend(check_transfer_gaps(plan, dataset))
        if theme_hint:
            errors.extend(check_candidate_metadata(plan))

    # Compact hydration may fail before a CandidatePlan exists (for example
    # a model returning two days for a three-day request). The raw compact
    # JSON is still usable as repair input; avoid silently discarding it.
    # Never accept the raw output without hydrating and validating it again.
    if errors and repair_invalid and plan is None and isinstance(raw, dict):
        logging.getLogger("uvicorn.error").info(
            "[AI] COMPACT_HYDRATION_REPAIR_START errors=%s", errors
        )
        feedback = [
            {"status": "INFEASIBLE", "code": "INVALID_PLAN", "message": str(error)}
            for error in errors
        ]
        repaired = generate_repaired_candidate(
            request,
            previous_plan=raw,
            feedback=feedback,
            dataset=dataset,
            prepared_context=context,
            **({
                "compact_repair": True,
                "previous_plans": previous_plans,
                "theme_hint": theme_hint,
            } if use_compact else {}),
            **client_kwargs,
        )
        # A repaired model output is still untrusted. All normal gates apply.
        repair_errors = validate_schema(repaired)
        if not repair_errors:
            repair_errors.extend(check_grounding(
                repaired, context, check_hours=check_hours
            ))
            repair_errors.extend(check_daily_places(repaired))
            repair_errors.extend(check_accommodation(repaired, request, context))
            repair_errors.extend(check_daily_dining(repaired))
            repair_errors.extend(check_transfer_gaps(repaired, dataset))
            if theme_hint:
                repair_errors.extend(check_candidate_metadata(repaired))
            if use_compact and len(repaired.get("days", [])) != request["durationDays"]:
                repair_errors.append("Repaired day count does not match durationDays")
        if repair_errors:
            locally_fixed = repair_schedule(repaired, context, dataset)
            if locally_fixed is not None:
                local_errors = validate_schema(locally_fixed)
                if not local_errors:
                    local_errors.extend(check_grounding(
                        locally_fixed, context, check_hours=check_hours
                    ))
                    local_errors.extend(check_daily_places(locally_fixed))
                    local_errors.extend(check_accommodation(
                        locally_fixed, request, context
                    ))
                    local_errors.extend(check_daily_dining(locally_fixed))
                    local_errors.extend(check_transfer_gaps(locally_fixed, dataset))
                    if theme_hint:
                        local_errors.extend(check_candidate_metadata(locally_fixed))
                    if use_compact and len(locally_fixed.get("days", [])) != request["durationDays"]:
                        local_errors.append("Repaired day count does not match durationDays")
                if not local_errors:
                    return locally_fixed
            rebuilt = try_grounded_rebuild(
                repaired, request, context, dataset,
                previous_plans=previous_plans,
                check_hours=check_hours, theme_hint=theme_hint,
            )
            if rebuilt is not None:
                return rebuilt
            raise AIError(
                "INVALID_PLAN", "Repair failed validation", 422, repair_errors
            )
        return repaired

    if errors and repair_invalid and plan is not None:
        logger = logging.getLogger("uvicorn.error")

        for error in errors:
            logging.getLogger("uvicorn.error").info(
                "[AI] VALIDATION_ERROR %s", error
            )
        logger.info(
            "[AI] LOCAL_REPAIR_START errors=%s",
            len(errors),
        )

        locally_repaired = repair_schedule(
            plan, context, dataset
        )

        if locally_repaired is not None:
            local_errors = validate_schema(locally_repaired)

            if not local_errors:
                local_errors.extend(
                    check_grounding(
                        locally_repaired,
                        context,
                        check_hours=check_hours,
                    )
                )

                local_errors.extend(
                    check_daily_places(locally_repaired)
                )
                local_errors.extend(
                    check_accommodation(locally_repaired, request, context)
                )

                local_errors.extend(
                    check_daily_dining(locally_repaired)
                )

                local_errors.extend(
                    check_transfer_gaps(locally_repaired, dataset)
                )

                if theme_hint:
                    local_errors.extend(
                        check_candidate_metadata(locally_repaired)
                    )

            if not local_errors:
                logger.info("[AI] LOCAL_REPAIR_SUCCESS")
                return locally_repaired

        logger.info("[AI] LOCAL_REPAIR_FALLBACK")

        # A local beam search can replace out-of-hours venues and fill
        # underfull days without paying for another model repair. Only
        # supported places and available travel evidence are considered.
        rebuilt = try_grounded_rebuild(
            plan, request, context, dataset,
            previous_plans=previous_plans, check_hours=check_hours,
            theme_hint=theme_hint,
        )
        if rebuilt is not None:
            logger.info("[AI] GROUNDED_DAY_REBUILD_SUCCESS")
            return rebuilt

    if errors:
        if repair_invalid and isinstance(raw, dict):
            logging.getLogger("uvicorn.error").info(
                "[AI] LLM_REPAIR_START errors=%s",
                len(errors),
            )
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
                    prepared_context=context,
                    **({
                        "compact_repair": True,
                        "previous_plans": previous_plans,
                        "theme_hint": theme_hint,
                    } if use_compact else {}),
                    **client_kwargs,
                )
            except AIError as exc:
                raise

            def validate_repair_result(candidate):
                """Recheck all deterministic gates, including request dates."""
                problems = validate_schema(candidate)
                if problems:
                    return problems
                problems.extend(check_grounding(
                    candidate, context, check_hours=check_hours
                ))
                problems.extend(check_daily_places(candidate))
                problems.extend(check_accommodation(candidate, request, context))
                problems.extend(check_daily_dining(candidate))
                problems.extend(check_transfer_gaps(candidate, dataset))
                if theme_hint:
                    problems.extend(check_candidate_metadata(candidate))
                if use_compact:
                    from datetime import date, timedelta
                    expected = [
                        (date.fromisoformat(start_date) + timedelta(days=i)).isoformat()
                        for i in range(request["durationDays"])
                    ]
                    if [day["date"] for day in candidate["days"]] != expected:
                        problems.append("Repaired plan dates do not match request")
                    if [day["dayNumber"] for day in candidate["days"]] != list(
                        range(1, request["durationDays"] + 1)
                    ):
                        problems.append("Repaired plan day numbers do not match request")
                return problems

            def attempt_local_schedule(candidate):
                fixed = repair_schedule(candidate, context, dataset)
                if fixed is not None and not validate_repair_result(fixed):
                    logging.getLogger("uvicorn.error").info(
                        "[AI] POST_LLM_LOCAL_REPAIR_SUCCESS"
                    )
                    return fixed
                return None

            remaining = validate_repair_result(repaired)
            if remaining:
                fixed = attempt_local_schedule(repaired)
                if fixed is not None:
                    return fixed

                rebuilt = try_grounded_rebuild(
                    repaired, request, context, dataset,
                    previous_plans=previous_plans,
                    check_hours=check_hours, theme_hint=theme_hint,
                )
                if rebuilt is not None:
                    return rebuilt

                # One targeted retry is reserved for schedule repairs the
                # local timing algorithm cannot solve by shifting activities,
                # e.g. a lunch place opening in the afternoon or a day with
                # too few distinct attractions. Keep every validation gate.
                schedule_errors = (
                    "outside dataset opening hours",
                    "distinct sightseeing places",
                    "TRANSFER_GAP:",
                )
                if any(
                    any(marker in issue for marker in schedule_errors)
                    for issue in remaining
                ):
                    logging.getLogger("uvicorn.error").info(
                        "[AI] TARGETED_REPAIR_START remaining=%s",
                        len(remaining),
                    )
                    second_feedback = [
                        {
                            "status": "INFEASIBLE",
                            "code": "INVALID_PLAN",
                            "message": issue,
                        }
                        for issue in remaining
                    ]
                    try:
                        second = generate_repaired_candidate(
                            request,
                            previous_plan=repaired,
                            feedback=second_feedback,
                            dataset=dataset,
                            prepared_context=context,
                            **({
                                "compact_repair": True,
                                "previous_plans": previous_plans,
                                "theme_hint": theme_hint,
                            } if use_compact else {}),
                            **client_kwargs,
                        )
                    except AIError as exc:
                        # Keep the original errors when a second repair call
                        # fails, while recording the concrete model failure.
                        raise AIError(
                            "INVALID_PLAN",
                            "Repair failed validation",
                            422,
                            remaining + [f"Targeted repair failed: {exc.message}"],
                        ) from exc

                    second_remaining = validate_repair_result(second)
                    if not second_remaining:
                        return second
                    fixed = attempt_local_schedule(second)
                    if fixed is not None:
                        return fixed
                    remaining = second_remaining

                # The LLM may fix place selection but still leave small transfer
                # and opening-hour conflicts. Give the deterministic repair one
                # final chance against the *new* candidate before rejecting it.
                logging.getLogger("uvicorn.error").info(
                    "[AI] REPAIRED_LOCAL_REPAIR_START errors=%s",
                    len(remaining),
                )
                rescheduled = repair_schedule(repaired, context, dataset)
                if rescheduled is not None:
                    rechecked = validate_schema(rescheduled)
                    if not rechecked:
                        rechecked.extend(check_grounding(
                            rescheduled, context, check_hours=check_hours
                        ))
                        rechecked.extend(check_daily_places(rescheduled))
                        rechecked.extend(check_accommodation(rescheduled, request, context))
                        rechecked.extend(check_daily_dining(rescheduled))
                        rechecked.extend(check_transfer_gaps(rescheduled, dataset))
                        if theme_hint:
                            rechecked.extend(check_candidate_metadata(rescheduled))
                    if not rechecked:
                        logging.getLogger("uvicorn.error").info(
                            "[AI] REPAIRED_LOCAL_REPAIR_SUCCESS"
                        )
                        return rescheduled
                    remaining = rechecked

                # For compact output only: replace a restaurant scheduled
                # outside its real hours, or add a reachable sightseeing stop.
                # This never overrides the same full grounding gates.
                if use_compact:
                    from app.services.ai.structural_repair import repair_structure

                    structural = repair_structure(
                        rescheduled if rescheduled is not None else repaired,
                        context, dataset, start_date,
                        previous_plans=previous_plans,
                    )
                    if structural is not None:
                        structural = repair_schedule(
                            structural, context, dataset
                        ) or structural
                        structural_errors = validate_schema(structural)
                        if not structural_errors:
                            structural_errors.extend(check_grounding(
                                structural, context, check_hours=check_hours
                            ))
                            structural_errors.extend(check_daily_places(structural))
                            structural_errors.extend(check_accommodation(
                                structural, request, context
                            ))
                            structural_errors.extend(check_daily_dining(structural))
                            structural_errors.extend(check_transfer_gaps(
                                structural, dataset
                            ))
                            if theme_hint:
                                structural_errors.extend(check_candidate_metadata(
                                    structural
                                ))
                        if not structural_errors:
                            logging.getLogger("uvicorn.error").info(
                                "[AI] STRUCTURAL_REPAIR_SUCCESS"
                            )
                            return structural
                        logging.getLogger("uvicorn.error").info(
                            "[AI] STRUCTURAL_REPAIR_REMAINING errors=%s",
                            len(structural_errors),
                        )

                for error in remaining[:12]:
                    logging.getLogger("uvicorn.error").info(
                        "[AI] REPAIR_VALIDATION_ERROR %s", error
                    )
                raise AIError(
                    "INVALID_PLAN",
                    "Repair failed validation",
                    422,
                    remaining,
                )

            return repaired

        raise AIError(
            "INVALID_PLAN",
            "Plan failed schema/grounding checks",
            422,
            errors
        )

    if previous_plans and theme_hint:
        from app.algorithms.diversity import too_similar_to_any
        if (too_similar_to_any(plan, previous_plans)
                or duplicate_candidate_theme(plan, previous_plans)):
            alternative = try_grounded_rebuild(
                plan, request, context, dataset,
                previous_plans=previous_plans, check_hours=check_hours,
                theme_hint=theme_hint, force=True,
            )
            if alternative is not None:
                logging.getLogger("uvicorn.error").info(
                    "[AI] DIVERSE_GROUNDED_REBUILD_SUCCESS"
                )
                return alternative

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
    prepared_context: dict | None = None,
    *,
    compact_repair: bool = False,
    previous_plans: list[dict] | None = None,
    theme_hint: str | None = None,
    **client_kwargs,
) -> dict:
    """Generate one corrected candidate from M4 feedback, still UNVERIFIED."""
    if not feedback:
        raise ValueError("feedback must not be empty")

    dataset = load_dataset(request=request) if dataset is None else dataset
    context = (
        prepare_generation_context(request, dataset)
        if prepared_context is None
        else copy.deepcopy(prepared_context)
    )

    if not valid_destination_ids(context) or not supported_place_ids(context):
        raise AIError("NO_DATA", "No supported planning data for repair", 422)

    start_date = (
        request.get("travelPeriod") or {}
    ).get("startDate")

    use_compact = compact_repair and bool(start_date)

    repair_input = previous_plan

    if use_compact:
        try:
            repair_input = compact_repair_input(previous_plan)
        except (TypeError, AttributeError):
            repair_input = previous_plan

    logging.getLogger("uvicorn.error").info(
        "[AI] REPAIR_OUTPUT_FORMAT=%s",
        "COMPACT" if use_compact else "FULL",
    )

    prompt = build_prompt(
        request,
        context,
        repair_plan=repair_input,
        repair_feedback=feedback,
        **({
            "compact_repair": True,
            "previous_plans": previous_plans,
            "theme_hint": theme_hint,
        } if use_compact else {}),
    )
    if use_compact:
        prompt += (
            "\n\nREPAIR_DAY_COUNT_REQUIREMENT:\n"
            f"Return EXACTLY {request['durationDays']} days in the days array, "
            "in chronological order, with a complete schedule for each day. "
            "Do not omit, merge, duplicate, or invent days or places. "
            "Each day must satisfy sightseeing, dining, opening-hours, "
            "and transfer requirements independently."
        )

    schema = COMPACT_PLAN_SCHEMA if use_compact else CANDIDATE_PLAN_SCHEMA
    # One additional call only if compact repair returns the wrong number
    # of days. Never invent or clone missing days in Python.
    for attempt in range(2 if use_compact else 1):
        text = request_text(prompt, schema, **client_kwargs)
        try:
            raw = json.loads(text)
        except ValueError:
            raise AIError("MALFORMED", "Repair output is not valid JSON") from None

        days = raw.get("days") if isinstance(raw, dict) else None
        if (
            use_compact and isinstance(days, list)
            and len(days) != request["durationDays"] and attempt == 0
        ):
            logging.getLogger("uvicorn.error").info(
                "[AI] REPAIR_DAY_COUNT_RETRY expected=%s received=%s",
                request["durationDays"], len(days),
            )
            prompt += (
                "\n\nDAY_COUNT_CORRECTION:\n"
                f"The previous output contained {len(days)} day(s) but "
                f"the request requires EXACTLY {request['durationDays']}. "
                "Return a COMPLETE repaired CompactPlan, with every day "
                "properly scheduled using supported DATASET places only. "
                "Do not duplicate days to reach the count."
            )
            continue
        break

    try:
        if use_compact:
            # Check count before hydration; no silent truncation or padding.
            if isinstance(raw, dict) and isinstance(raw.get("days"), list):
                if len(raw["days"]) != request["durationDays"]:
                    raise ValueError("Repaired day count does not match durationDays")
            plan = hydrate_plan(raw, context, start_date)
        else:
            plan = CandidatePlan.model_validate(raw).model_dump()
    except ValidationError as exc:
        raise AIError(
            "INVALID_PLAN",
            "Repaired plan failed schema checks",
            422,
            _format_errors(exc),
        ) from None

    except ValueError as exc:
        # Keep the exact failed contract visible to backend operators. The
        # frontend continues to receive the existing safe generic message.
        logging.getLogger("uvicorn.error").warning(
            "[AI] REPAIR_HYDRATION_ERROR reason=%s",
            str(exc)[:400],
        )
        raise AIError(
            "INVALID_PLAN",
            "Repaired plan failed hydration",
            422,
            [str(exc)],
        ) from None

    errors = check_grounding(plan, context, check_hours=False)
    errors.extend(check_accommodation(plan, request, context))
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
    context = prepare_generation_context(request, dataset)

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
    errors.extend(check_accommodation(plan, request, context))

    if errors:
        raise AIError(
            "INVALID_PLAN", "Revised plan failed grounding checks",
            422, errors,
        )

    return plan
