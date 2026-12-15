"""Bounded itinerary repair using deterministic M4 feedback."""

import logging

from app.services.ai.itinerary_generator import (
    generate_candidate,
    generate_repaired_candidate,
)
from app.services.ai.freemodel_client import AIError
from app.services.planning_service import PlanningError, evaluate_plan


logger = logging.getLogger("uvicorn.error")

MAX_REPAIRS = 2


def generate_with_repair(
    request: dict,
    *,
    max_repairs: int = MAX_REPAIRS,
    **client_kwargs,
) -> dict:
    """Generate, evaluate, and repair an itinerary with bounded M4 feedback."""
    if isinstance(max_repairs, bool) or not isinstance(max_repairs, int):
        raise ValueError("max_repairs must be a non-negative integer")
    if max_repairs < 0:
        raise ValueError("max_repairs must be a non-negative integer")

    plan = generate_candidate(request, check_hours=False, **client_kwargs)
    evaluation = evaluate_plan(request, plan)
    repairs_used = 0

    while evaluation["status"] == "INFEASIBLE" and repairs_used < max_repairs:
        feedback = select_repair_feedback(evaluation)

        if not feedback:
            break

        repairs_used += 1

        try:
            repaired_plan = generate_repaired_candidate(
                request,
                previous_plan=plan,
                feedback=feedback,
                **client_kwargs,
            )
        except AIError as exc:
            if exc.code in ("MALFORMED", "INVALID_PLAN"):
                break
            raise

        plan = repaired_plan
        evaluation = evaluate_plan(request, plan)

    return {
        "status": evaluation["status"],
        "plan": plan,
        "evaluation": evaluation,
        "repairsUsed": repairs_used,
        "repairExhausted": (
            evaluation["status"] == "INFEASIBLE"
            and repairs_used >= max_repairs
        ),
    }


HARD_CONSTRAINT_CODES = (
    "OUTSIDE_OPENING_HOURS",
    "TRANSFER_GAP",
    "TRAVEL_LIMIT",
)


def select_repair_feedback(evaluation: dict, max_items: int = 10) -> list[dict]:
    """Select confirmed M4 violations, prioritizing hard constraints."""
    if not isinstance(max_items, int) or isinstance(max_items, bool) or max_items < 1:
        raise ValueError("max_items must be a positive integer")

    checks = evaluation.get("checks", [])
    violations = [
        item for item in checks
        if isinstance(item, dict) and item.get("status") == "INFEASIBLE"
    ]

    violations.sort(
        key=lambda item: (
            item.get("code") not in HARD_CONSTRAINT_CODES,
            HARD_CONSTRAINT_CODES.index(item["code"])
            if item.get("code") in HARD_CONSTRAINT_CODES else len(HARD_CONSTRAINT_CODES),
        )
    )

    return [
        {
            "status": item["status"],
            "code": item.get("code"),
            "path": item.get("path"),
            "message": item.get("message"),
            # M4-3/M4-5: concrete, numeric fix hints guide the repair.
            **{key: item[key] for key in ("userMessage", "fixSuggestion") if item.get(key)},
            **({"evidence": item["evidence"]} if "evidence" in item else {}),
        }
        for item in violations[:max_items]
    ]


def _infeasible_codes(evaluation: dict | None) -> set[str]:
    """Codes of the confirmed (INFEASIBLE) M4 checks in one evaluation."""
    if not isinstance(evaluation, dict):
        return set()
    return {
        item["code"] for item in evaluation.get("checks", [])
        if isinstance(item, dict)
        and item.get("status") == "INFEASIBLE"
        and isinstance(item.get("code"), str)
    }


def build_repair_info(initial: dict, final: dict, repairs_used: int, max_repairs: int,
                 failure: dict | None = None) -> dict:
    initial_codes = _infeasible_codes(initial)
    final_codes = _infeasible_codes(final)
    info = {
        "initialStatus": initial.get("status"),
        "repairsUsed": repairs_used,
        "repairExhausted": (
            final.get("status") == "INFEASIBLE" and repairs_used >= max_repairs
        ),
        "fixedCodes": sorted(initial_codes - final_codes),
        "remainingCodes": sorted(final_codes),
    }
    if failure is not None:
        info["failure"] = failure
    return info


def repair_until_feasible(
    request: dict,
    plan: dict,
    evaluation: dict,
    dataset: dict | None = None,
    *,
    previous_plans: list[dict] | None = None,
    max_repairs: int = MAX_REPAIRS,
    **client_kwargs,
) -> tuple[dict, dict, dict]:
    """Repair an INFEASIBLE plan from M4 feedback, at most `max_repairs` LLM calls.

    Every repaired plan is evaluated again from scratch by M4 (`evaluate_plan`)
    with the caller's ORIGINAL request: the request is never changed here, and
    the AI never sets a status. The repaired plan keeps the original planId.

    An AI or evaluation error during a repair stops repairing and keeps the last
    evaluated plan (the original one if no repair succeeded); the error is
    reported in `repair_info["failure"]` instead of being raised.

    Returns (final plan, its M4 evaluation, repair_info).
    """
    if isinstance(max_repairs, bool) or not isinstance(max_repairs, int) or max_repairs < 0:
        raise ValueError("max_repairs must be a non-negative integer")

    initial = evaluation
    repairs_used = 0
    failure = None

    while evaluation.get("status") == "INFEASIBLE" and repairs_used < max_repairs:
        feedback = select_repair_feedback(evaluation)
        if not feedback:
            break

        repairs_used += 1
        try:
            repaired = generate_repaired_candidate(
                request,
                previous_plan=plan,
                feedback=feedback,
                dataset=dataset,
                **({"previous_plans": list(previous_plans)} if previous_plans else {}),
                **client_kwargs,
            )
            if plan.get("planId"):
                repaired["planId"] = plan["planId"]
            repaired_evaluation = evaluate_plan(request, repaired)
        except AIError as exc:
            failure = {"code": exc.code, "message": exc.message}
            break
        except PlanningError as exc:
            failure = {"code": exc.code, "message": exc.message}
            break
        except Exception:
            # Never lose an already evaluated plan to an unexpected repair error.
            logger.exception("[AI] REPAIR_ERROR planId=%s", plan.get("planId"))
            failure = {"code": "INTERNAL", "message": "Unexpected repair error"}
            break

        plan, evaluation = repaired, repaired_evaluation

    return plan, evaluation, build_repair_info(
        initial, evaluation, repairs_used, max_repairs, failure
    )


def is_duplicate_candidate(plan: dict, others: list[dict]) -> bool:
    """The duplicate rules applied to generated candidates, for a repaired one."""
    from app.algorithms.diversity import too_similar_to_any
    from app.services.ai.itinerary_generator import (
        _candidate_signature,
        duplicate_candidate_theme,
    )

    signature = _candidate_signature(plan)
    return (
        any(_candidate_signature(other) == signature for other in others)
        or too_similar_to_any(plan, others)
        or duplicate_candidate_theme(plan, others)
    )


def settle_repair(
    original_plan: dict,
    original_evaluation: dict,
    final_plan: dict,
    final_evaluation: dict,
    info: dict,
    *,
    other_plans: list[dict],
    max_repairs: int = MAX_REPAIRS,
) -> tuple[dict, dict, dict, list[dict]]:
    """Accept a repair result among the other candidates, or keep the original.

    A repaired plan that duplicates another candidate (same places, too similar,
    or same theme) is discarded: the original, still INFEASIBLE and hidden, plan
    is kept so the user never gets the same plan twice.

    Returns (plan, evaluation, repair_info, warnings).
    """
    warnings = []
    plan_id = original_plan.get("planId")

    if final_plan is not original_plan and is_duplicate_candidate(final_plan, other_plans):
        info = {
            **build_repair_info(original_evaluation, original_evaluation,
                                info["repairsUsed"], max_repairs, info.get("failure")),
            "discardedDuplicate": True,
        }
        final_plan, final_evaluation = original_plan, original_evaluation
        warnings.append({
            "code": "REPAIR_DUPLICATE",
            "planId": plan_id,
            "message": "The repaired plan duplicated another candidate; "
                       "the original plan was kept.",
        })

    if "failure" in info:
        warnings.append({
            "code": "REPAIR_FAILED",
            "planId": plan_id,
            "errorCode": info["failure"]["code"],
            "message": info["failure"]["message"],
        })

    return final_plan, final_evaluation, info, warnings


def repair_candidate(
    request: dict,
    plan: dict,
    evaluation: dict,
    dataset: dict | None = None,
    *,
    other_plans: list[dict],
    max_repairs: int = MAX_REPAIRS,
    **client_kwargs,
) -> tuple[dict, dict, dict, list[dict]]:
    """Pipeline step after M4: repair one INFEASIBLE candidate, then settle it.

    /itineraries/pipeline calls this; /itineraries/pipeline-stream runs
    `repair_until_feasible` in a worker and `settle_repair` on its main thread,
    so both apply the same rules.
    """
    final_plan, final_evaluation, info = repair_until_feasible(
        request, plan, evaluation, dataset,
        previous_plans=other_plans, max_repairs=max_repairs, **client_kwargs,
    )
    return settle_repair(
        plan, evaluation, final_plan, final_evaluation, info,
        other_plans=other_plans, max_repairs=max_repairs,
    )


def generate_candidates_with_repair(
    request: dict,
    *,
    count: int = 3,
    max_repairs: int = MAX_REPAIRS,
    **client_kwargs,
) -> dict:
    """Generate distinct candidates, evaluate and repair each with bounded calls."""
    from app.services.ai.itinerary_generator import (
        _candidate_signature,
        load_dataset,
    )

    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("count must be a positive integer")

    if isinstance(max_repairs, bool) or not isinstance(max_repairs, int) or max_repairs < 0:
        raise ValueError("max_repairs must be a non-negative integer")

    dataset = load_dataset(request=request)
    results = []
    seen = set()
    previous_plans = []
    warnings = []

    max_attempts = count * 3

    for _ in range(max_attempts):
        if len(results) >= count:
            break

        try:
            plan = generate_candidate(
                request,
                dataset,
                previous_plans=previous_plans.copy(),
                check_hours=False,
                **client_kwargs,
            )
        except AIError as exc:
            if results and exc.code in ("MALFORMED", "INVALID_PLAN", "EMPTY"):
                warnings.append(f"Candidate generation stopped: {exc.code}")
                break
            raise

        if _candidate_signature(plan) in seen:
            continue

        evaluation = evaluate_plan(request, plan)
        plan, evaluation, info = repair_until_feasible(
            request, plan, evaluation, dataset,
            previous_plans=previous_plans, max_repairs=max_repairs, **client_kwargs,
        )
        if "failure" in info:
            warnings.append(f"Candidate repair stopped: {info['failure']['code']}")

        signature = _candidate_signature(plan)

        if signature in seen:
            warnings.append("Duplicate candidate after repair was skipped")
            continue

        seen.add(signature)
        previous_plans.append(plan)

        results.append({
            "status": evaluation["status"],
            "plan": plan,
            "evaluation": evaluation,
            "repairsUsed": info["repairsUsed"],
            "repairExhausted": info["repairExhausted"],
            "repair": info,
        })

    if len(results) < count:
        warnings.append(
            f"Only {len(results)} distinct candidates generated; requested {count}"
        )

    return {
        "candidates": results,
        "warnings": warnings,
    }
