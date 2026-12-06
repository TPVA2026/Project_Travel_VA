"""M4-5: how an evaluated candidate is presented (coordinated with M3 and M5).

Rule: an INFEASIBLE plan never sits next to plans that passed. It is either
repaired by M3 using the fixSuggestion of its violations, or kept out of the
main list (display HIDDEN) with the reasons, so the UI does not offer
"not feasible, but try it anyway". FEASIBLE and UNVERIFIED plans stay in the
main list (UNVERIFIED shows what could not be confirmed).
"""


def repair_fixes(evaluation):
    """Confirmed violations with the text M3 and the UI need to fix them."""
    fixes = []
    for check in (evaluation or {}).get("reasons") or []:
        if not isinstance(check, dict) or check.get("status") != "INFEASIBLE":
            continue
        fixes.append({
            "code": check.get("code"),
            "path": check.get("path"),
            "userMessage": check.get("userMessage"),
            **({"fixSuggestion": check["fixSuggestion"]} if check.get("fixSuggestion") else {}),
            **({"fixOptions": check["fixOptions"]} if check.get("fixOptions") else {}),
        })
    return fixes


def presentation(evaluation):
    """{display: MAIN|HIDDEN, ...}; HIDDEN plans carry repairable and fixes."""
    if not isinstance(evaluation, dict) or evaluation.get("status") != "INFEASIBLE":
        return {"display": "MAIN"}
    fixes = repair_fixes(evaluation)
    return {
        "display": "HIDDEN",
        "hiddenReason": "INFEASIBLE",
        "repairable": any("fixSuggestion" in fix for fix in fixes),
        "fixes": fixes,
    }


def primary_candidate(candidates):
    """First candidate shown in the main list, else the first candidate."""
    for candidate in candidates:
        if (candidate.get("presentation") or {}).get("display") != "HIDDEN":
            return candidate
    return candidates[0]
