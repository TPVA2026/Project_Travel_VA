import logging

from fastapi import APIRouter, Depends
from app.auth import AuthenticatedUser, get_optional_user
from app.services.ai.trip_history import get_trip_history
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.algorithms.constraint_conflict import attach_constraint_conflict
from app.algorithms.presentation import presentation, primary_candidate
from app.services.ai.freemodel_client import AIError
from app.services.ai.itinerary_generator import generate_candidate
from app.services.ai.repair_service import generate_with_repair
from app.services.ai.revision_service import revise_with_ai
from app.services.input_service import request_problems, validate_travel_request
from app.services.trip_store import save_plans, trip_owner

from app.services.planning_service import (
    PlanningError,
    evaluate_plan,
    rank_candidate_plans,
    revise_and_evaluate,
    run_itinerary_pipeline,
)

router = APIRouter()
logger = logging.getLogger("uvicorn.error")


def _trip_target(request: dict, user) -> tuple[str | None, JSONResponse | None]:
    """TPVA-89: the trip to save generated plans into, or a 404 response.

    Plans are saved only for a signed-in user whose request carries `tripId`.
    An id owned by another account is answered with 404, like /api/trips.
    """
    trip_id = request.get("tripId") if isinstance(request, dict) else None
    if not isinstance(user, AuthenticatedUser) or not trip_id:
        return None, None
    owner = trip_owner(trip_id)
    if owner is not None and owner != user.id:
        return None, JSONResponse(
            {"error": "TRIP_NOT_FOUND", "message": "Trip not found"}, status_code=404
        )
    return trip_id, None


def _save_trip_plans(user, trip_id, request, candidates, result=None) -> bool:
    """Store server-evaluated plans; a storage failure never breaks generation."""
    preferences = request.get("preferences") or {}
    # `result` without the parts already stored beside it, to avoid saving them twice.
    # The full pipeline result is {...result, request, candidates}.
    rest = None if result is None else {
        key: value for key, value in result.items() if key not in {"request", "candidates"}
    }
    try:
        saved = save_plans(
            user.id, trip_id,
            {"request": request, "candidates": candidates, "result": rest,
             "complete": result is not None},
            name=request.get("tripName"), destination=preferences.get("destination"),
        )
    except Exception:
        return False
    return saved is not None


def _with_trip(result: dict, trip_id: str | None, saved: bool) -> dict:
    if trip_id is None:
        return result
    if saved:
        return {**result, "savedTripId": trip_id}
    return {**result, "tripSaveError": "TRIP_SAVE_FAILED"}


@router.post("/generate")  # candidate generation (Thiện / M3)
def generate(body: dict):
    auto_repair = body.get("autoRepair", False)

    if not isinstance(auto_repair, bool):
        return JSONResponse(
            status_code=422,
            content={"detail": "autoRepair must be a boolean"},
        )

    request_body = {
        key: value
        for key, value in body.items()
        if key != "autoRepair"
    }

    try:
        validated_request = validate_travel_request(request_body)
    except ValidationError as exc:
        return JSONResponse(
            status_code=422,
            content={"detail": request_problems(request_body, exc)},
        )

    normalized_body = validated_request.model_dump(
        mode="json",
        by_alias=True,
    )

    try:
        if auto_repair:
            result = generate_with_repair(normalized_body)
        else:
            plan = generate_candidate(normalized_body)

    except AIError as exc:
        if exc.status == 429:
            http = 429
            code = "RATE_LIMIT"
        elif exc.code == "TIMEOUT":
            http = 504
            code = exc.code
        elif exc.code == "CONFIG":
            http = 500
            code = exc.code
        elif exc.status == 422:
            http = 422
            code = exc.code
        else:
            http = 502
            code = exc.code

        return JSONResponse(
            {
                "error": code,
                "message": exc.message,
                "details": exc.details,
            },
            status_code=http,
        )

    except PlanningError as exc:
        return JSONResponse(
            {
                "error": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
            status_code=exc.status_code,
        )

    except Exception:
        return JSONResponse(
            {"error": "INTERNAL"},
            status_code=500,
        )

    if auto_repair:
        return result

    return {"status": "UNVERIFIED", "plan": plan}


class EvaluateBody(BaseModel):
    """Endpoint envelope; shared TravelRequest/CandidatePlan schemas are unchanged."""

    model_config = ConfigDict(extra="forbid")
    request: dict
    plan: dict


@router.post("/evaluate")
def evaluate(body: EvaluateBody):
    try:
        return evaluate_plan(body.request, body.plan)
    except PlanningError as exc:
        return JSONResponse(
            {"error": exc.code, "message": exc.message, "details": exc.details},
            status_code=exc.status_code,
        )
    except Exception:
        return JSONResponse({"error": "INTERNAL"}, status_code=500)


class RankBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: dict
    plans: list[dict] = Field(min_length=1, max_length=20)


def _history_kwargs(user) -> dict:
    """TPVA-140: the verified account whose saved trips personalize ranking.

    Anonymous callers get no extra argument, so their call is unchanged (alpha 0).
    """
    return {"history_owner_id": user.id} if isinstance(user, AuthenticatedUser) else {}


@router.post("/rank")
def rank(
    body: RankBody,
    user: AuthenticatedUser | None = Depends(get_optional_user),
):
    # Sign-in is optional. History, tags and alpha are never read from the body
    # (RankBody forbids extra fields); they come from this user's saved trips.
    try:
        return rank_candidate_plans(
            body.request, body.plans, **_history_kwargs(user),
        )
    except PlanningError as exc:
        return JSONResponse(
            {"error": exc.code, "message": exc.message, "details": exc.details},
            status_code=exc.status_code,
        )
    except Exception:
        return JSONResponse({"error": "INTERNAL"}, status_code=500)


class PipelineBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: dict
    count: int = Field(default=3, ge=1, le=3, strict=True)


@router.post("/pipeline")
def pipeline(
    body: PipelineBody,
    user: AuthenticatedUser | None = Depends(get_optional_user),
):
    try:
        try:
            normalized = validate_travel_request(body.request).model_dump(mode="json", by_alias=True)
        except ValidationError:
            normalized = None  # run_itinerary_pipeline reports the 422.
        trip_id, refused = _trip_target(normalized, user) if normalized else (None, None)
        if refused is not None:
            return refused
        result = run_itinerary_pipeline(
            body.request, body.count, **_history_kwargs(user),
        )
        if trip_id is None:
            return result
        saved = _save_trip_plans(user, trip_id, result["request"], result["candidates"], result)
        return _with_trip(result, trip_id, saved)
    except AIError as exc:
        if exc.status == 429:
            http = 429
            code = "RATE_LIMIT"
        elif exc.code == "TIMEOUT":
            http = 504
            code = exc.code
        elif exc.code == "CONFIG":
            http = 500
            code = exc.code
        elif exc.code == "NO_DATA" or exc.status == 422:
            http = 422
            code = exc.code
        else:
            http = 502
            code = (
                "NO_CANDIDATES"
                if exc.code in {"EMPTY", "INSUFFICIENT_CANDIDATES"}
                else exc.code
            )
        return JSONResponse(
            {"error": code, "message": exc.message, "details": exc.details},
            status_code=http,
        )
    except PlanningError as exc:
        return JSONResponse(
            {"error": exc.code, "message": exc.message, "details": exc.details},
            status_code=exc.status_code,
        )
    except Exception:
        return JSONResponse({"error": "INTERNAL"}, status_code=500)


class ReviseBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: dict
    plan: dict
    revision: dict
    autoRegenerate: bool = False


@router.post("/revise")
def revise(body: ReviseBody):
    try:
        if body.autoRegenerate:
            return revise_with_ai(body.request, body.plan, body.revision)
        return revise_and_evaluate(body.request, body.plan, body.revision)
    except PlanningError as exc:
        return JSONResponse(
            {"error": exc.code, "message": exc.message, "details": exc.details},
            status_code=exc.status_code,
        )
    except AIError as exc:
        if exc.code == "TIMEOUT":
            http = 504
        elif exc.code == "CONFIG":
            http = 500
        elif exc.status == 422:
            http = 422
        else:
            http = 502

        return JSONResponse(
            {
                "error": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
            status_code=http,
        )

    except Exception:
        return JSONResponse({"error": "INTERNAL"}, status_code=500)


# Selection remains browser-local for the no-account MVP.


@router.post('/pipeline-stream')
def pipeline_stream(
    body: PipelineBody,
    user: AuthenticatedUser | None = Depends(get_optional_user),
):
    """Stream each COMPLETE candidate after evaluation, without splitting days."""
    import json
    from fastapi.responses import StreamingResponse
    from app.services.ai.itinerary_generator import _candidate_signature
    from app.services.planning_service import _load_planning_dataset

    try:
        request = validate_travel_request(body.request).model_dump(mode='json', by_alias=True)
        if not 1 <= request['durationDays'] <= 3:
            return JSONResponse({'error': 'INVALID_DURATION', 'message': 'MVP supports 1 to 3 days'}, status_code=422)
        dataset = _load_planning_dataset(request)
    except ValidationError as exc:
        return JSONResponse({'error': 'VALIDATION_ERROR', 'details': request_problems(body.request, exc)}, status_code=422)
    except PlanningError as exc:
        return JSONResponse({'error': exc.code, 'message': exc.message}, status_code=exc.status_code)

    trip_id, refused = _trip_target(request, user)
    if refused is not None:
        return refused

    from app.services.destination_resolution import (
        request_destination,
        resolve_destination_id,
    )

    history = []

    if isinstance(user, AuthenticatedUser):
        destination = resolve_destination_id(
            request_destination(request),
            dataset.get("destinations", []),
        )

        if destination:
            history = get_trip_history(user.id, destination)

        logger.info("[TRIP HISTORY] Matched trips: %d", len(history))

    from app.services.ai.must_visit import (
        resolve_must_visits,
        check_must_visit_plan,
    )

    must_visit_ids, must_visit_warnings = resolve_must_visits(
        request, dataset.get("attractions", []), dataset.get("destinations")
    )

    def events():
        def emit(kind, **fields):
            return json.dumps({'type': kind, **fields}, ensure_ascii=False) + '\n'

        from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
        from app.services.ai.itinerary_generator import (
            _unique_plan_id, candidate_theme_hint,
            duplicate_candidate_theme
        )
        from app.algorithms.diversity import (
            compare_plans, too_similar_to_any
        )
        from app.services.ai.repair_service import (
            MAX_REPAIRS, build_repair_info, repair_until_feasible, settle_repair,
        )

        plans, candidates, warnings, seen = [], [], [], set()
        # TPVA-141: futures repairing an INFEASIBLE plan -> (plan, evaluation).
        # A repair occupies a worker and a candidate slot like a generation.
        repair_jobs = {}
        seen_ids = set()
        attempts = 0
        max_attempts = body.count * 4
        # Reserve a small, bounded recovery budget for invalid model output.
        # Duplicate-only requests keep the original attempt cap.
        validation_retries_left = body.count
        concurrency = min(2, body.count)
        transient_failures = 0
        stop_generation = False
        last_generation_error = None
        pool = ThreadPoolExecutor(max_workers=concurrency)
        pending = set()

        def refill():
            nonlocal attempts
            while (
                len(pending) < concurrency
                and len(pending) + len(candidates) < body.count
                and attempts < max_attempts
                and not stop_generation
            ):
                pending.add(pool.submit(generate_candidate, request, dataset,
                                        previous_plans=plans.copy(),
                                        theme_hint=candidate_theme_hint(attempts),
                                        repair_invalid=True,
                                        **({"trip_history": history} if history else {}),
                                        max_retries=1))
                attempts += 1

        def deliver(plan, evaluation, repair=None):
            """Emit one final, M4-evaluated candidate and save it to the trip."""
            status = 'UNVERIFIED' if evaluation is None else evaluation.get('status', 'UNVERIFIED')
            if status not in {'FEASIBLE', 'UNVERIFIED', 'INFEASIBLE'}:
                status = 'UNVERIFIED'
            visit_warnings = check_must_visit_plan(
                plan, must_visit_ids
            )

            candidate = {'planId': plan['planId'], 'plan': plan, 'status': status, 'evaluation': evaluation,
                         'presentation': presentation(evaluation)}
            if repair is not None:
                candidate['repair'] = repair
            if visit_warnings:
                candidate['mustVisitWarnings'] = visit_warnings
            candidates.append(candidate)
            trip_fields = {}
            if trip_id is not None:
                # Save each plan as it arrives, so Back or a reload mid-stream keeps it.
                saved = _save_trip_plans(user, trip_id, request, candidates)
                trip_fields = {'tripId': trip_id, 'tripSaved': saved}
            yield emit('candidate', candidateIndex=len(candidates), requestedCount=body.count,
                       candidate=candidate, **trip_fields)
            if len(candidates) < body.count and (pending or (not stop_generation and attempts < max_attempts)):
                yield emit('progress', candidateIndex=len(candidates) + 1, requestedCount=body.count)

        try:
            refill()
            yield emit('progress', candidateIndex=1, requestedCount=body.count)
            while pending or (
                not stop_generation
                and len(candidates) < body.count
                and attempts < max_attempts
            ):
                refill()

                if not pending:
                    break

                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                # Process one completed future at a time; retain the other futures.
                future = next(iter(done))
                pending.remove(future)
                if future in repair_jobs:
                    original, original_evaluation = repair_jobs.pop(future)
                    try:
                        repaired, repaired_evaluation, info = future.result()
                    except Exception:
                        logger.exception("[AI] REPAIR_ERROR planId=%s", original.get('planId'))
                        repaired, repaired_evaluation = original, original_evaluation
                        info = build_repair_info(
                            original_evaluation, original_evaluation, 0, MAX_REPAIRS,
                            {'code': 'INTERNAL', 'message': 'Unexpected repair error'},
                        )
                    others = [other for other in plans if other is not original]
                    final, evaluation, info, repair_warnings = settle_repair(
                        original, original_evaluation, repaired, repaired_evaluation, info,
                        other_plans=others,
                    )
                    warnings.extend(repair_warnings)
                    if final is not original:
                        # The stream's verdict is always M4's own, recomputed here.
                        plans[next(i for i, other in enumerate(plans) if other is original)] = final
                        seen.discard(_candidate_signature(original))
                        seen.add(_candidate_signature(final))
                        try:
                            evaluation = evaluate_plan(request, final)
                        except PlanningError as exc:
                            evaluation = None
                            warnings.append({'code': 'EVALUATION_UNAVAILABLE', 'planId': final['planId'],
                                             'message': exc.message})
                    yield from deliver(final, evaluation, info)
                    continue
                try:
                    plan = future.result()
                    signature = _candidate_signature(plan)
                    rejection_reasons = []

                    if signature in seen:
                        rejection_reasons.append("DUPLICATE_SIGNATURE")

                    if too_similar_to_any(plan, plans):
                        rejection_reasons.append("HIGH_JACCARD")

                    if duplicate_candidate_theme(plan, plans):
                        rejection_reasons.append("DUPLICATE_THEME")

                    if rejection_reasons and plans and 'HIGH_JACCARD' in rejection_reasons:
                        # Keep M4's 0.6 diversity threshold. Try a bounded set
                        # of real, reachable sightseeing substitutions rather
                        # than lowering the threshold or duplicating a route.
                        from app.services.ai.diversity_repair import diversify_candidate
                        diverse = diversify_candidate(request, plan, plans, dataset)
                        if diverse is not None:
                            plan = diverse
                            signature = _candidate_signature(plan)
                            rejection_reasons = []
                            if signature in seen:
                                rejection_reasons.append("DUPLICATE_SIGNATURE")
                            if too_similar_to_any(plan, plans):
                                rejection_reasons.append("HIGH_JACCARD")
                            if duplicate_candidate_theme(plan, plans):
                                rejection_reasons.append("DUPLICATE_THEME")

                    if rejection_reasons:
                        logger.info(
                            "[AI] CANDIDATE_REJECTED reasons=%s",
                            rejection_reasons,
                        )
                        refill()
                        continue

                    _unique_plan_id(plan, seen_ids)
                    seen.add(signature)
                    plans.append(plan)
                    try:
                        evaluation = evaluate_plan(request, plan)
                    except PlanningError as exc:
                        evaluation = None
                        warnings.append({'code': 'EVALUATION_UNAVAILABLE', 'planId': plan['planId'], 'message': exc.message})
                    if evaluation is not None and evaluation.get('status') == 'INFEASIBLE':
                        # TPVA-141: repair from M4 feedback in a worker, so other plans keep
                        # streaming; the plan stays in `plans` to hold its slot meanwhile.
                        job = pool.submit(
                            repair_until_feasible, request, plan, evaluation, dataset,
                            previous_plans=[other for other in plans if other is not plan],
                            max_retries=1,
                        )
                        repair_jobs[job] = (plan, evaluation)
                        pending.add(job)
                        yield emit('progress', phase='repairing', candidateIndex=len(candidates) + 1,
                                   requestedCount=body.count, planId=plan['planId'])
                        continue
                    yield from deliver(plan, evaluation)
                except AIError as exc:
                    if exc.code == 'INVALID_PLAN' and validation_retries_left > 0:
                        # A failed schema/grounding repair should not consume a
                        # candidate slot permanently. Retry with the next theme.
                        validation_retries_left -= 1
                        max_attempts += 1
                        logger.warning(
                            '[AI] VALIDATION_RECOVERY remaining=%s errors=%s',
                            validation_retries_left, exc.details,
                        )
                    error_code = (
                        'RATE_LIMIT' if exc.status == 429
                        else exc.code
                    )

                    last_generation_error = {
                        'code': error_code,
                        'message': exc.message,
                        'details': exc.details,
                    }

                    transient = (
                        exc.status in {429, 500, 502, 503, 504}
                        or exc.code in {'TIMEOUT', 'NETWORK'}
                    )

                    if exc.code in {'TIMEOUT', 'NETWORK'}:
                        stop_generation = True

                        logger.warning(
                            "[AI] PIPELINE_STOP code=%s reason=transport_failure",
                            error_code,
                        )

                    elif transient:
                        transient_failures += 1
                        concurrency = 1

                        # Preserve completed candidates and retry only
                        # the missing candidates within max_attempts.
                        if transient_failures >= 3:
                            stop_generation = True

                    elif exc.code not in {
                        'MALFORMED', 'INVALID_PLAN', 'EMPTY'
                    }:
                        stop_generation = True
                        warnings.append({
                            'code': error_code,
                            'message': exc.message
                        })

                except PlanningError as exc:
                    stop_generation = True
                    warnings.append({
                        'code': exc.code,
                        'message': exc.message
                    })

                except Exception:
                    stop_generation = True
                    warnings.append({
                        'code': 'INTERNAL',
                        'message': 'Unexpected generation error'
                    })
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

        if len(candidates) < body.count:
            if last_generation_error and not any(
                w['code'] == last_generation_error['code']
                for w in warnings
            ):
                warning = {
                    'code': last_generation_error['code'],
                    'message': last_generation_error['message'],
                }
                if last_generation_error['code'] == 'INVALID_PLAN' and last_generation_error.get('details'):
                    warning['details'] = last_generation_error['details']
                warnings.append(warning)

            warnings.append({'code': 'INSUFFICIENT_CANDIDATES',
                             'message': f'Only {len(candidates)} distinct candidate(s) generated; requested {body.count}.'})
        if not candidates:
            fatal_error = next(
                (
                    warning for warning in warnings
                    if warning['code'] != 'INSUFFICIENT_CANDIDATES'
                ),
                None
            )

            error = fatal_error or last_generation_error or {
                'code': 'NO_CANDIDATES',
                'message': 'No usable candidates'
            }

            if (
                last_generation_error
                and error['code'] == last_generation_error['code']
            ):
                error = last_generation_error

            if must_visit_warnings:
                error = {
                    **error,
                    'mustVisitWarnings': must_visit_warnings,
                }

            yield emit('error', **error)
            return
        try:
            rankable = [c['plan'] for c in candidates if c['evaluation'] is not None]
            ranking = rank_candidate_plans(
                request, rankable, **_history_kwargs(user),
            ) if rankable else {'ranked': [], 'unscored': [], 'excluded': []}
        except PlanningError as exc:
            ranking = {'ranked': [], 'unscored': [], 'excluded': []}
            warnings.append({'code': 'RANKING_UNAVAILABLE', 'message': exc.message})
        warnings.extend(must_visit_warnings)

        for candidate in candidates:
            for warning in candidate.get('mustVisitWarnings', []):
                warnings.append({
                    **warning,
                    'planId': candidate['planId'],
                })

        primary = primary_candidate(candidates)
        result = {'pipelineStatus': 'PARTIAL' if warnings else 'COMPLETE',
                  'generator': 'ai', 'candidates': candidates, 'ranking': ranking,
                  'warnings': warnings, 'request': request,
                  'status': primary['status'], 'plan': primary['plan'], 'evaluation': primary['evaluation']}
        result["diversity"] = compare_plans(plans)
        result = attach_constraint_conflict(result)
        if trip_id is not None:
            result = _with_trip(result, trip_id, _save_trip_plans(user, trip_id, request, candidates, result))
        yield emit('complete', result=result)

    return StreamingResponse(events(), media_type='application/x-ndjson',
                             headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


# TPVA-107: replace one stop and revalidate the edited itinerary.
class ReplacePlaceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: dict
    plan: dict
    dayNumber: int = Field(ge=1, strict=True)
    activityId: str = Field(min_length=1)
    newPlaceId: str = Field(min_length=1)
    candidatePlans: list[dict] | None = Field(default=None, min_length=1, max_length=3)


@router.post("/replace-place")
def replace_place_endpoint(body: ReplacePlaceBody):
    from app.services.place_replacement import (
        ReplacementError,
        replace_place,
    )

    try:
        return replace_place(
            body.request,
            body.plan,
            body.dayNumber,
            body.activityId,
            body.newPlaceId,
            candidate_plans=body.candidatePlans,
        )

    except ReplacementError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.code,
                "message": exc.message,
            },
        )

    except ValidationError:
        return JSONResponse(
            status_code=422,
            content={
                "error": "INVALID_INPUT",
                "message": "Invalid itinerary data.",
            },
        )
