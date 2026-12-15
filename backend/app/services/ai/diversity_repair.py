"""Try grounded sightseeing substitutions for otherwise valid but similar plans.

All variants are fully rehydrated, checked by M3 and evaluated by M4.
No samples, relaxed similarity thresholds, invented travel times, or skipped checks.
"""
from copy import deepcopy
import logging

from app.algorithms.diversity import jaccard, plan_place_ids, TOO_SIMILAR_THRESHOLD
from app.services.ai.compact_plan import compact_repair_input, hydrate_plan
from app.services.ai.itinerary_generator import (
    check_grounding, check_daily_places, check_daily_dining,
    check_accommodation, check_transfer_gaps,
    prepare_generation_context, duplicate_candidate_theme,
    _candidate_signature,
)
from app.services.planning_service import PlanningError, evaluate_plan

logger = logging.getLogger("uvicorn.error")


def diversify_candidate(request, plan, earlier, dataset, *, limit=360):
    """Return a verified distinct candidate, or None when none can be proven.

    Only replace sightseeing activities; preserve meal and must-visit IDs,
    dates, times, group budget, and hotel. Each candidate goes through both
    the M3 grounding gates and M4 evaluation.
    """
    if not earlier or not (request.get("travelPeriod") or {}).get("startDate"):
        return None

    start_date = request["travelPeriod"]["startDate"]
    context = prepare_generation_context(request, dataset)
    attractions = context.get("attractions") or []
    if not attractions:
        return None
    previous_union = set().union(*(set(plan_place_ids(p)) for p in earlier))
    must_visits = set(context.get("mustVisitPlaceIds") or [])
    original = deepcopy(plan)
    current = deepcopy(plan)
    checked = 0

    def similarity(candidate):
        return max(jaccard(plan_place_ids(candidate), plan_place_ids(p)) for p in earlier)

    def admissible(candidate):
        problems = check_grounding(candidate, context)
        problems.extend(check_daily_places(candidate))
        problems.extend(check_daily_dining(candidate))
        problems.extend(check_accommodation(candidate, request, context))
        problems.extend(check_transfer_gaps(candidate, dataset))
        if problems:
            return False
        try:
            return evaluate_plan(request, candidate).get("status") == "FEASIBLE"
        except PlanningError:
            return False

    # Replacements must improve the actual maximum Jaccard, not just change order.
    for _ in range(6):
        baseline = similarity(current)
        if baseline < TOO_SIMILAR_THRESHOLD:
            if _candidate_signature(current) != _candidate_signature(original):
                return current
            return None

        best = None
        best_score = baseline
        round_checked = 0
        already = set(plan_place_ids(current))
        available = [
            p for p in attractions
            if p["id"] not in already
        ]
        # Prefer places not already in previously selected itineraries.
        available.sort(key=lambda p: (p["id"] in previous_union, p["id"]))

        for day_index, day in enumerate(current["days"]):
            for activity_index, activity in enumerate(day["activities"]):
                if activity["type"] != "sightseeing" or activity["placeId"] in must_visits:
                    continue
                if activity["placeId"] not in previous_union:
                    continue
                for place in available:
                    if checked >= limit or round_checked >= 100:
                        break
                    checked += 1
                    round_checked += 1
                    try:
                        raw = compact_repair_input(current)
                        target = raw["days"][day_index]["activities"][activity_index]
                        target["placeId"] = place["id"]
                        target["reason"] = "Supported alternative attraction fitting this visit."
                        trial = hydrate_plan(raw, context, start_date)
                    except (TypeError, KeyError, ValueError):
                        continue
                    score = similarity(trial)
                    if score >= best_score or not admissible(trial):
                        continue
                    best, best_score = trial, score
                if checked >= limit or round_checked >= 100:
                    break
            if checked >= limit or round_checked >= 100:
                break

        if best is None:
            break
        current = best

    if similarity(current) >= TOO_SIMILAR_THRESHOLD:
        logger.info("[AI] DIVERSITY_REPAIR_EXHAUSTED checked=%s", checked)
        return None

    # A changed route also needs an accurate distinct theme descriptor.
    added = list(set(plan_place_ids(current)) - set(plan_place_ids(original)))
    if added:
        label = next(
            (str(p.get("name") or p["id"]) for p in attractions if p["id"] == added[0]),
            added[0],
        )
        if duplicate_candidate_theme(current, earlier):
            current["theme"] = f"{current['theme']} via {label}"
        current["differenceSummary"] = (
            f"Uses a different supported sightseeing route including {label}."
        )
    if duplicate_candidate_theme(current, earlier):
        return None
    logger.info("[AI] DIVERSITY_REPAIR_SUCCESS checked=%s max_jaccard=%.3f",
                checked, similarity(current))
    return current
