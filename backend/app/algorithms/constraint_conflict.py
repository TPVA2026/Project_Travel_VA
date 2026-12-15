"""M4-10: explain hard-constraint conflicts when no candidate plan is feasible.

Goal rule: if no plan satisfies every mandatory constraint, explain the conflict
and ask the user which constraint to relax. This module never relaxes anything
itself; it only reports, from the evaluations M4 already computed:

- conflicts: one entry per user constraint (BUDGET, TRAVEL_LIMIT) that some plan
  breaks, with what was requested, the closest value any plan reached and the gap;
- adjustOptions: per plan, the exact relaxations that plan needs. An option is
  ``resolvesPlan: true`` only when the plan has no other confirmed violation, so
  the UI never promises a plan that would still fail;
- planIssues: violations that are not user constraints (opening hours, timing,
  repeated stops...). They are fixed by repairing the plan (M3), not by asking
  the user to relax anything.

Values come only from the evaluations. Budget gaps from a plan with missing
costs are lower bounds (``atLeast: true``), because unknown costs are never 0.
"""

from math import ceil

USER_CONSTRAINTS = ("BUDGET", "TRAVEL_LIMIT")
BUDGET_STEP_VND = 10_000  # Round up so the suggestion is readable and never below what is needed.


def _round_up(amount, step=BUDGET_STEP_VND):
    return int(ceil(amount / step) * step)


def _budget_need(evaluation):
    """{requested, needed, atLeast} when known costs exceed the budget, otherwise None."""
    cost = ((evaluation.get("components") or {}).get("cost")) or {}
    if cost.get("status") != "INFEASIBLE":
        return None
    budget, known = cost.get("budget"), cost.get("known_total")
    if not isinstance(budget, (int, float)) or not isinstance(known, (int, float)) or known <= budget:
        return None
    need = {"requested": budget, "needed": known, "atLeast": bool(cost.get("missing_costs"))}
    travelers = cost.get("travelers")
    if cost.get("budgetScope") == "perPerson" and travelers:
        need["travelers"] = travelers
    return need


def _budget_change(need):
    """The new value for budget.amount, in the unit the user entered it.

    M4 compares whole-group totals, but a perPerson request stores the amount for
    one traveller. Suggesting the group total there would multiply it twice.
    """
    travelers = need.get("travelers", 1)
    return {"constraint": "BUDGET", "field": "budget.amount",
            "from": need["requested"] / travelers if travelers > 1 else need["requested"],
            "to": _round_up(need["needed"] / travelers), "atLeast": need["atLeast"],
            **({"scope": "perPerson"} if "travelers" in need else {})}


def _travel_needs(evaluation):
    """{limitField: (limit, largest measured, estimated)} from TRAVEL_LIMIT checks."""
    needs = {}
    for check in evaluation.get("reasons") or []:
        if check.get("code") != "TRAVEL_LIMIT" or check.get("status") != "INFEASIBLE":
            continue
        field, measured, limit = check.get("limitField"), check.get("measured"), check.get("limit")
        if field is None or not isinstance(measured, (int, float)) or not isinstance(limit, (int, float)):
            continue
        previous = needs.get(field)
        if previous is None or measured > previous[1]:
            needs[field] = (limit, measured, bool(check.get("estimated")))
        elif check.get("estimated"):
            needs[field] = (previous[0], previous[1], True)
    return needs


def _other_violations(evaluation):
    return [check for check in evaluation.get("reasons") or []
            if check.get("status") == "INFEASIBLE" and check.get("code") not in USER_CONSTRAINTS]


def summarize_conflicts(evaluations):
    """evaluations: list of {planId, evaluation}. None unless every one is INFEASIBLE.

    A plan with no evaluation, or one that is FEASIBLE/UNVERIFIED, means there is
    still a plan to show, so no conflict block is produced.
    """
    if not evaluations:
        return None
    if any(not isinstance((item or {}).get("evaluation"), dict)
           or item["evaluation"].get("status") != "INFEASIBLE" for item in evaluations):
        return None

    budget_rows, travel_rows, options, issues = [], {}, [], []
    for item in evaluations:
        plan_id, evaluation = item.get("planId"), item["evaluation"]
        changes = []
        budget = _budget_need(evaluation)
        if budget:
            budget_rows.append({"planId": plan_id, **budget})
            changes.append(_budget_change(budget))
        for field, (limit, measured, estimated) in _travel_needs(evaluation).items():
            travel_rows.setdefault(field, []).append(
                {"planId": plan_id, "requested": limit, "needed": measured, "estimated": estimated})
            changes.append({"constraint": "TRAVEL_LIMIT", "field": f"limits.{field}",
                            "from": limit, "to": int(ceil(measured)), "estimated": estimated})
        others = _other_violations(evaluation)
        if others:
            issues.append({"planId": plan_id, "codes": sorted({c.get("code") for c in others}),
                           "fixes": [{"code": c.get("code"), "path": c.get("path"),
                                      "userMessage": c.get("userMessage"),
                                      **({"fixSuggestion": c["fixSuggestion"]}
                                         if c.get("fixSuggestion") else {})} for c in others]})
        if changes:
            options.append({"planId": plan_id, "changes": changes, "resolvesPlan": not others})

    conflicts = []
    if budget_rows:
        closest = min(budget_rows, key=lambda row: row["needed"])
        conflicts.append({
            "constraint": "BUDGET", "requested": closest["requested"],
            "closestPlanValue": closest["needed"], "closestPlanId": closest["planId"],
            "gap": closest["needed"] - closest["requested"], "atLeast": closest["atLeast"],
            "plansAffected": len(budget_rows),
            **({"requestedPerPerson": closest["requested"] / closest["travelers"]}
               if "travelers" in closest else {}),
        })
    for field, rows in travel_rows.items():
        closest = min(rows, key=lambda row: row["needed"])
        conflicts.append({
            "constraint": "TRAVEL_LIMIT", "field": field, "requested": closest["requested"],
            "closestPlanValue": closest["needed"], "closestPlanId": closest["planId"],
            "gap": closest["needed"] - closest["requested"], "estimated": closest["estimated"],
            "plansAffected": len(rows),
        })

    # Plans fully fixed by the change first, then the fewest changes.
    options.sort(key=lambda option: (not option["resolvesPlan"], len(option["changes"])))
    return {
        "status": "NO_FEASIBLE_PLAN",
        "conflicts": conflicts,
        "adjustOptions": options,
        "planIssues": issues,
        "userMessage": _summary_text(conflicts, issues),
        "askUser": bool(options),
    }


def _summary_text(conflicts, issues):
    """One English sentence for the UI; numbers come from conflicts."""
    from app.algorithms.user_messages import format_vnd
    parts = []
    for conflict in conflicts:
        if conflict["constraint"] == "BUDGET":
            more = "at least " if conflict["atLeast"] else ""
            each = (f" ({format_vnd(conflict['requestedPerPerson'])} per person)"
                    if "requestedPerPerson" in conflict else "")
            parts.append(f"the cheapest plan costs {more}{format_vnd(conflict['closestPlanValue'])}, "
                         f"above your budget of {format_vnd(conflict['requested'])}{each}")
        else:
            about = "about " if conflict["estimated"] else ""
            needed, limit = conflict["closestPlanValue"], conflict["requested"]
            if conflict["field"] == "maxTravelTimeMinutes":
                measure, cap = f"{needed:g} minutes", f"{limit:g}-minute"
            else:
                measure, cap = f"{needed:g} km", f"{limit:g} km"
            parts.append(f"the closest plan needs {about}{measure} of travel, above your {cap} limit")
    if parts:
        return ("No plan fits all your requirements: " + "; ".join(parts)
                + ". Choose which requirement you would like to relax.")
    if issues:
        return "No plan passed all checks. The plans need to be adjusted before they can be shown."
    return "No plan passed all checks."


def attach_constraint_conflict(result):
    """Add result['constraintConflict'] when no candidate is shown in the main list.

    One call for each pipeline response (planning_service and the streaming API),
    so M6 can keep changing how candidates are produced without touching this rule.
    """
    candidates = result.get("candidates") or []
    conflict = summarize_conflicts(
        [{"planId": c.get("planId"), "evaluation": c.get("evaluation")} for c in candidates])
    if conflict is not None:
        result["constraintConflict"] = conflict
        # Legacy fields still point to a hidden plan; this flag tells the UI not to show it as the main plan.
        result["primaryHidden"] = True
    return result
