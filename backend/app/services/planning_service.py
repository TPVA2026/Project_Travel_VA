"""Backend orchestration for evaluation, ranking and deterministic revalidation.

Candidate evaluation validates and grounds data before M4. Revision helpers
from TPVA-26 then re-run feasibility and ranking without trusting stale state.
"""
import logging
from copy import deepcopy

from pydantic import ValidationError

from app.algorithms.feasibility import evaluate_feasibility
from app.algorithms.cost_validator import trusted_supplemental_costs
from app.algorithms.constraint_conflict import attach_constraint_conflict
from app.algorithms.diversity import compare_plans, too_similar_to_any
from app.algorithms.presentation import presentation, primary_candidate
from app.algorithms.ranking import rank_candidates
from app.algorithms.validation_common import result_from_checks
from app.schemas.candidate_plan import CandidatePlan
from app.schemas.revision import RevisionRequest
from app.services.ai.context_builder import build_context, supported_place_ids, valid_destination_ids
from app.services.ai.freemodel_client import AIError
from app.services.ai.itinerary_generator import _candidate_signature, _unique_plan_id, check_grounding, generate_candidate
from app.services.data_service import load_dataset
from app.services.ranking_history import selected_history_for_request
from app.services.input_service import (
    request_problems,
    validate_revision_request,
    validate_travel_request,
)


class PlanningError(Exception):
    """Public evaluation error, containing no raw internal exception."""

    def __init__(self, code, message, details=None, status_code=422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details
        self.status_code = status_code


def _load_planning_dataset(request: dict) -> dict:
    """Load and validate dataset containers without exposing internal errors."""
    try:
        dataset = load_dataset(request=request)
    except Exception:
        raise PlanningError(
            "DATASET_ERROR", "Unable to load planning data.", status_code=500
        ) from None
    if (not isinstance(dataset, dict)
            or any(not isinstance(dataset.get(key, []), list)
                   for key in ("destinations", "attractions", "dining"))
            or not isinstance(
                dataset.get("travel_matrix", dataset.get("travelMatrix", [])),
                (list, dict),
            )):
        raise PlanningError(
            "DATASET_ERROR", "Invalid planning data structure.", status_code=500
        )
    return dataset


def _prepare_evaluation_inputs(
    request: dict, plans: list[dict], *, single: bool
) -> tuple[dict, list[dict], dict]:
    """Validate and ground one or more candidates against one dataset snapshot."""
    try:
        normalized_request = validate_travel_request(request).model_dump(mode="json", by_alias=True)
    except ValidationError as exc:
        raise PlanningError("VALIDATION_ERROR", "Invalid travel request.", request_problems(request, exc)) from None

    validated_plans = []
    for index, plan in enumerate(plans):
        try:
            validated_plans.append(
                CandidatePlan.model_validate(plan).model_dump(mode="json")
            )
        except ValidationError as exc:
            message = (
                "Plan failed schema checks." if single
                else f"Candidate plan at index {index} failed schema checks."
            )
            raise PlanningError(
                "INVALID_PLAN", message,
                exc.errors(include_input=False, include_context=False, include_url=False),
            ) from None

    dataset = _load_planning_dataset(normalized_request)
    context = build_context(normalized_request, dataset, limit_places=False)
    if not valid_destination_ids(context):
        message = (
            "The selected destination is not supported by the current dataset."
            if single else "No supported planning data is available for this request."
        )
        raise PlanningError("NO_DATA", message)
    if not supported_place_ids(context):
        message = (
            "No supported places in the curated dataset for this request"
            if single else "No supported planning data is available for this request."
        )
        raise PlanningError("NO_DATA", message)
    for index, plan in enumerate(validated_plans):
        errors = check_grounding(plan, context, check_hours=False)
        if errors:
            message = (
                "Plan failed schema/grounding checks" if single
                else f"Candidate plan at index {index} failed grounding checks."
            )
            raise PlanningError("INVALID_PLAN", message, errors)
    return normalized_request, validated_plans, dataset


def _evaluate_candidate(
    request: dict, plan: dict, dataset: dict,
    supplemental_costs: dict | None = None,
) -> dict:
    """Apply the deterministic M4 policy using the dataset's travel matrix."""
    if supplemental_costs is None:
        supplemental_costs = trusted_supplemental_costs(request, plan, dataset)
    if supplemental_costs:
        return evaluate_feasibility(request, plan, dataset, supplemental_costs)
    return evaluate_feasibility(request, plan, dataset)


def _evaluate_prepared_plans(
    request: dict, plans: list[dict], dataset: dict,
    supplemental_costs_by_plan: dict | None = None,
) -> tuple[dict, dict]:
    """TPVA-46: the one evaluation step shared by /evaluate and /rank.

    Takes the output of `_prepare_evaluation_inputs` (validated, grounded, one
    dataset snapshot). For each plan it resolves supplemental costs from the
    caller (server-side only) or from the dataset's trusted fares, then runs M4.
    Returns (evaluations by planId, costs used by planId). No AI, no routing
    service, and no status/score taken from the client.
    """
    if supplemental_costs_by_plan is None:
        supplemental_costs_by_plan = {}
    if not isinstance(supplemental_costs_by_plan, dict):
        raise PlanningError("RANKING_ERROR", "Candidates could not be ranked.")
    resolved_costs_by_plan = dict(supplemental_costs_by_plan)
    for plan in plans:
        plan_id = plan["planId"]
        if plan_id not in resolved_costs_by_plan:
            quote = trusted_supplemental_costs(request, plan, dataset)
            if quote:
                resolved_costs_by_plan[plan_id] = quote
    evaluations_by_plan_id = {
        plan["planId"]: _evaluate_candidate(
            # `or {}`: costs were already resolved above; do not look them up twice.
            request, plan, dataset, resolved_costs_by_plan.get(plan["planId"]) or {},
        )
        for plan in plans
    }
    return evaluations_by_plan_id, resolved_costs_by_plan


def evaluate_plan(request: dict, plan: dict) -> dict:
    """Evaluate a submitted pair without AI, inferred data, or ranking.

    The destination dataset is passed to M4 to retain opening hours, price scopes and
    departure routes. The filtered context is used for the existing M3 gate.
    Transport/accommodation costs remain unknown until a trusted source exists.
    """
    normalized_request, validated_plans, dataset = _prepare_evaluation_inputs(
        request, [plan], single=True
    )
    evaluations, _ = _evaluate_prepared_plans(normalized_request, validated_plans, dataset)
    return evaluations[validated_plans[0]["planId"]]


def apply_revision(request: dict, revision: dict) -> dict:
    """Thay đúng trường changeType và kiểm tra lại TravelRequest hoàn chỉnh.

    Thay toàn bộ đối tượng của trường được chọn (ví dụ budget/preferences),
    giữ nguyên các trường khác. Không tự đoán số ngày hoặc sửa ngày kết thúc.
    Nếu thay đổi làm request mâu thuẫn, Pydantic sẽ phát sinh ValidationError.
    """
    updated = validate_travel_request(request).model_dump(mode="json", by_alias=True)
    change = validate_revision_request(revision).model_dump(
        mode="json", by_alias=True, exclude_none=True,
    )
    field = change["changeType"]
    updated[field] = change[field]
    # model_dump tạo dict mới; không ghi thay đổi vào request của bên gọi.
    return validate_travel_request(updated).model_dump(mode="json", by_alias=True)


def _replace_candidate(candidate_plans, revised_plan):
    """Thay lịch cũ cùng planId trong tập so sánh, hoặc thêm nếu chưa có.

    Mỗi planId chỉ xuất hiện một lần; schema loại score/status do AI tự thêm.
    Không sửa danh sách hoặc các lịch ban đầu của bên gọi.
    """
    if candidate_plans is None:
        candidate_plans = []
    if not isinstance(candidate_plans, list):
        raise ValueError("candidate_plans must be a list")
    pool, seen = [], set()
    for candidate in candidate_plans:
        plan = CandidatePlan.model_validate(candidate).model_dump(mode="json")
        plan_id = plan["planId"]
        if plan_id in seen:
            raise ValueError("candidate_plans must have unique planId values")
        seen.add(plan_id)
        pool.append(deepcopy(revised_plan) if plan_id == revised_plan["planId"] else plan)
    if revised_plan["planId"] not in seen:
        pool.append(deepcopy(revised_plan))
    return pool


def revalidate_plan(request: dict, revised_plan: dict, *, dataset: dict | None = None,
                    supplemental_costs_by_plan: dict | None = None,
                    candidate_plans: list | None = None,
                    selected_history: list | None = None,
                    trip_time_limit_minutes: float | None = None) -> dict:
    """Tính lại chi phí, lịch, chặng, giới hạn và điểm khi hoạt động thay đổi.

    Dấu * yêu cầu các đối số phía sau phải viết tên khi gọi để tránh truyền nhầm.
    Chi phí bổ sung phải được bên gọi xác nhận cho phiên bản lịch hiện tại;
    thiếu thì giữ UNVERIFIED, không lấy lại chi phí/kết quả đánh giá cũ.
    Toàn bộ tập so sánh được đánh giá lại, nên thứ hạng không dùng kết quả cũ.
    """
    updated_request = validate_travel_request(request).model_dump(mode="json", by_alias=True)
    plan = CandidatePlan.model_validate(revised_plan).model_dump(mode="json")
    if supplemental_costs_by_plan is None:
        supplemental_costs_by_plan = {}
    if not isinstance(supplemental_costs_by_plan, dict):
        raise ValueError("supplemental_costs_by_plan must be a dictionary")
    pool = _replace_candidate(candidate_plans, plan)
    dataset = load_dataset(request=updated_request) if dataset is None else dataset
    evaluation = evaluate_feasibility(
        updated_request, plan, dataset, supplemental_costs_by_plan.get(plan["planId"]),
    )
    ranking = rank_candidates(
        updated_request, pool, dataset, supplemental_costs_by_plan,
        selected_history=selected_history,
        trip_time_limit_minutes=trip_time_limit_minutes,
    )
    # Giới hạn phút cả chuyến được kiểm tra bổ sung trong ranking. Phản ánh lỗi
    # này vào đánh giá trả về để không có hai trạng thái trái nhau cho cùng lịch.
    for excluded in ranking["excluded"]:
        if excluded["planId"] == plan["planId"]:
            additional = [reason for reason in excluded["reasons"]
                          if reason["code"] == "TRIP_TIME_LIMIT"]
            if additional:
                combined = result_from_checks(evaluation["checks"] + additional)
                evaluation = {**evaluation, **combined}
    return {
        "request": updated_request,
        "plan": plan,
        "status": evaluation["status"],
        "evaluation": evaluation,
        "ranking": ranking,
    }


def revalidate_revision(request: dict, original_plan: dict, revision: dict, *,
                        revised_plan: dict | None = None,
                        dataset: dict | None = None,
                        supplemental_costs_by_plan: dict | None = None,
                        candidate_plans: list | None = None,
                        selected_history: list | None = None,
                        trip_time_limit_minutes: float | None = None) -> dict:
    """Áp dụng RevisionRequest cho đúng lịch rồi gọi lại toàn bộ bộ kiểm tra.

    Nếu có lịch mới do người dùng/M3 chỉnh sửa, truyền revised_plan cùng planId.
    Nếu chưa có lịch mới, kiểm tra lịch cũ với yêu cầu mới; không tự kéo dài ngày,
    di chuyển hoạt động hoặc hứa rằng yêu cầu mới chắc chắn khả thi.
    """
    original = CandidatePlan.model_validate(original_plan).model_dump(mode="json")
    change = validate_revision_request(revision)
    if change.plan_id != original["planId"]:
        raise ValueError("revision.planId must match original_plan.planId")
    plan = original if revised_plan is None else CandidatePlan.model_validate(revised_plan).model_dump(mode="json")
    if plan["planId"] != original["planId"]:
        raise ValueError("revised_plan must keep the original planId")
    updated_request = apply_revision(request, revision)
    return revalidate_plan(
        updated_request, plan, dataset=dataset,
        supplemental_costs_by_plan=supplemental_costs_by_plan,
        candidate_plans=candidate_plans, selected_history=selected_history,
        trip_time_limit_minutes=trip_time_limit_minutes,
    )


def rank_candidate_plans(
    request: dict, plans: list[dict], limit: int = 3, *,
    supplemental_costs_by_plan: dict | None = None,
    selected_history: list | None = None,
    history_owner_id: str | None = None,
) -> dict:
    """Validate, ground and re-evaluate candidates before using Sand's ranking.

    TPVA-140: `history_owner_id` is the verified id of a signed-in user. Their
    saved trips become `selected_history` using the same dataset snapshot as the
    evaluation, so /rank and both pipelines score a user identically. A list
    passed as `selected_history` is used as is. Neither ever comes from a client
    body; without both, alpha stays 0.
    """
    if not isinstance(plans, list) or not plans:
        raise PlanningError("INVALID_PLANS", "At least one candidate plan is required.")
    normalized_request, validated_plans, dataset = _prepare_evaluation_inputs(
        request, plans, single=False
    )
    evaluations_by_plan_id, resolved_costs_by_plan = _evaluate_prepared_plans(
        normalized_request, validated_plans, dataset, supplemental_costs_by_plan,
    )
    if selected_history is None and history_owner_id:
        try:
            selected_history = selected_history_for_request(
                history_owner_id, normalized_request, dataset,
            )
        except Exception:
            # History only personalizes the score: never fail ranking over it.
            logging.getLogger("uvicorn.error").warning(
                "[RANKING] trip history unavailable; ranking without it", exc_info=True,
            )
            selected_history = None
    try:
        result = rank_candidates(
            normalized_request, validated_plans, dataset=dataset,
            supplemental_costs_by_plan=resolved_costs_by_plan,
            evaluations_by_plan_id=evaluations_by_plan_id,
            selected_history=selected_history,
        )
    except (ValidationError, ValueError, TypeError) as exc:
        raise PlanningError("RANKING_ERROR", "Candidates could not be ranked.") from None
    # M4-4: how much the candidates overlap, and what only each plan offers.
    result["diversity"] = compare_plans(validated_plans)
    result["totalRanked"] = len(result["ranked"])
    result["ranked"] = result["ranked"][:limit]
    result["limit"] = limit
    return result


def run_itinerary_pipeline(
    request: dict,
    count: int = 3,
    *,
    history_owner_id: str | None = None,
) -> dict:
    """Generate distinct candidates, evaluate them, and rank eligible plans."""
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 3:
        raise PlanningError(
            "INVALID_CANDIDATE_COUNT",
            "Candidate count must be an integer from 1 to 3.",
        )
    try:
        normalized_request = validate_travel_request(request).model_dump(
            mode="json", by_alias=True
        )
    except ValidationError as exc:
        raise PlanningError(
            "VALIDATION_ERROR",
            "Invalid travel request.",
            request_problems(request, exc),
        ) from None

    dataset = _load_planning_dataset(normalized_request)

    from app.services.ai.must_visit import (
        resolve_must_visits,
        check_must_visit_plan,
    )

    must_visit_ids, must_visit_warnings = resolve_must_visits(
        normalized_request, dataset.get("attractions", []), dataset.get("destinations")
    )
    plans = []
    seen = set()
    seen_ids: set[str] = set()
    similar_backups = []
    warnings = list(must_visit_warnings)
    generation_error = None
    consecutive_failures = 0
    max_attempts = count * 3
    validation_retries_left = count
    attempts = 0
    while attempts < max_attempts:
        if len(plans) == count:
            break
        attempts += 1
        try:
            plan = generate_candidate(
                normalized_request,
                dataset,
                previous_plans=plans.copy(),
            )
        except AIError as exc:
            generation_error = exc
            if exc.code == "INVALID_PLAN" and validation_retries_left > 0:
                validation_retries_left -= 1
                max_attempts += 1
            if exc.code in {"MALFORMED", "INVALID_PLAN", "EMPTY"} and consecutive_failures < count * 2:
                consecutive_failures += 1
                continue
            break

        if not any(day.get("activities") for day in plan.get("days", [])):
            generation_error = AIError(
                "INVALID_PLAN", "Plan has no activities", 422
            )
            if validation_retries_left > 0:
                validation_retries_left -= 1
                max_attempts += 1
            if consecutive_failures < count * 2:
                consecutive_failures += 1
                continue
            break

        signature = _candidate_signature(plan)
        if signature in seen:
            continue
        seen.add(signature)
        consecutive_failures = 0
        # TPVA-88: a plan sharing most places with an earlier one is generated
        # again; it is used only if the attempts run out (see below).
        if too_similar_to_any(plan, plans):
            similar_backups.append(plan)
            continue
        _unique_plan_id(plan, seen_ids)
        plans.append(plan)

    while len(plans) < count and similar_backups:
        plan = similar_backups.pop(0)
        _unique_plan_id(plan, seen_ids)
        plans.append(plan)
        warnings.append({
            "code": "TOO_SIMILAR_CANDIDATES",
            "planId": plan["planId"],
            "message": "No more distinct plan could be generated; this plan shares most "
                       "places with another candidate.",
        })

    if not plans and generation_error:
        raise generation_error
    if not plans:
        raise AIError(
            "INSUFFICIENT_CANDIDATES",
            "No distinct candidate itineraries could be generated.",
        )
    if generation_error:
        warning = {
            "code": "PARTIAL_GENERATION",
            "message": generation_error.message,
        }
        if generation_error.code == "INVALID_PLAN" and generation_error.details:
            warning["details"] = generation_error.details
        warnings.append(warning)
    if len(plans) < count:
        warnings.append({
            "code": "INSUFFICIENT_CANDIDATES",
            "message": f"Only {len(plans)} distinct candidate(s) generated; requested {count}.",
        })

    # Imported here: repair_service itself imports evaluate_plan from this module.
    from app.services.ai.repair_service import repair_candidate

    candidates = []
    rankable_plans = []
    for index, plan in enumerate(plans):
        repair_info = None
        try:
            evaluation = evaluate_plan(normalized_request, plan)
            if evaluation.get("status") == "INFEASIBLE":
                # TPVA-141: repair from M4 feedback; the result is M4's verdict on
                # the final plan, for the unchanged request.
                plan, evaluation, repair_info, repair_warnings = repair_candidate(
                    normalized_request, plan, evaluation, dataset,
                    other_plans=[other for other in plans if other is not plan],
                )
                plans[index] = plan
                warnings.extend(repair_warnings)
            status = evaluation.get("status")
            if status not in {"FEASIBLE", "UNVERIFIED", "INFEASIBLE"}:
                status = "UNVERIFIED"
            rankable_plans.append(plan)
        except PlanningError as exc:
            evaluation = None
            status = "UNVERIFIED"
            warnings.append({
                "code": "EVALUATION_UNAVAILABLE",
                "planId": plan["planId"],
                "message": exc.message,
            })
        visit_warnings = check_must_visit_plan(
            plan, must_visit_ids
        )

        candidate = {
            "planId": plan["planId"],
            "status": status,
            "plan": plan,
            "evaluation": evaluation,
            "presentation": presentation(evaluation),
        }
        if repair_info is not None:
            candidate["repair"] = repair_info

        if visit_warnings:
            candidate["mustVisitWarnings"] = visit_warnings
            warnings.extend({
                **warning,
                "planId": plan["planId"],
            } for warning in visit_warnings)

        candidates.append(candidate)

    ranking = {"ranked": [], "unscored": [], "excluded": []}
    if rankable_plans:
        try:
            ranking = rank_candidate_plans(
                normalized_request, rankable_plans, history_owner_id=history_owner_id,
            )
        except PlanningError as exc:
            warnings.append({
                "code": "RANKING_UNAVAILABLE",
                "message": exc.message,
            })
    elif candidates:
        warnings.append({
            "code": "RANKING_UNAVAILABLE",
            "message": "No evaluated candidates were available for ranking.",
        })

    primary = primary_candidate(candidates)
    return attach_constraint_conflict({
        "pipelineStatus": "PARTIAL" if warnings else "COMPLETE",
        "generator": "ai",
        "candidates": candidates,
        "ranking": ranking,
        "warnings": warnings,
        "request": normalized_request,
        # Keep the former single-candidate response fields for existing clients.
        "status": primary["status"],
        "plan": primary["plan"],
        "evaluation": primary["evaluation"],
    })


def revise_and_evaluate(request: dict, plan: dict, revision: dict) -> dict:
    """Apply one request change and always evaluate the unchanged plan again."""
    try:
        current = validate_travel_request(request).model_dump(mode="json", by_alias=True)
        validated_plan = CandidatePlan.model_validate(plan).model_dump(mode="json")
        change = RevisionRequest.model_validate(revision)
    except ValidationError as exc:
        raise PlanningError(
            "VALIDATION_ERROR", "Invalid revision request.",
            exc.errors(include_input=False, include_context=False, include_url=False),
        ) from None
    if change.plan_id != validated_plan["planId"]:
        raise PlanningError("PLAN_MISMATCH", "Revision planId does not match the candidate plan.")

    updated_request = deepcopy(current)
    public_change = change.model_dump(mode="json", by_alias=True, exclude_none=True)
    field = public_change["changeType"]
    updated_request[field] = public_change[field]
    try:
        normalized = validate_travel_request(updated_request).model_dump(mode="json", by_alias=True)
    except ValidationError as exc:
        raise PlanningError(
            "VALIDATION_ERROR", "The revised request is invalid.",
            request_problems(updated_request, exc),
        ) from None
    evaluation = evaluate_plan(normalized, validated_plan)
    return {"request": normalized, "plan": validated_plan, "evaluation": evaluation}
