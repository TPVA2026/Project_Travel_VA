"""M4-3: user-facing explanations for M4 checks, in English to match the UI.

Each check keeps `code` and the technical `message` for developers. Checks
that are not FEASIBLE also get `userMessage` (what is wrong, with numbers when
known) and, when there is a concrete action, `fixSuggestion`.
Validators pass specific texts; codes without one fall back to DEFAULT_TEXTS.
"""

from math import ceil, floor, isfinite

from app.services.ai.planning_price import planning_price

DEFAULT_TEXTS = {
    "INVALID_INPUT": ("The request or plan is incomplete or malformed.",
                      "Check the trip details and try again."),
    "DESTINATION_ID": ("This plan's destination is not in our data.",
                       "Choose a supported destination."),
    "BUDGET": ("The cost of this plan could not be checked against your budget.", None),
    "DAY_COUNT": ("The plan does not have the number of days you asked for.",
                  "Regenerate the plan for the right number of days."),
    "TRAVEL_MONTH": ("The plan starts outside the month you chose.",
                     "Regenerate the plan for your travel month."),
    "DAY_NUMBER": ("The days in this plan are not numbered in order.",
                   "Regenerate the plan."),
    "TRAVEL_DATE": ("The plan's dates do not match your travel dates.",
                    "Regenerate the plan for your travel dates."),
    "DAY_SCHEDULE": ("Some activities on this day overlap or have invalid times.",
                     "Give each activity its own time slot."),
    "ACTIVITY_ORDER": ("Activities on this day are not listed in time order.",
                       "Reorder the activities by start time."),
    "PLACE_DATA": ("A place in this plan is not in our data.",
                   "Replace it with a place from the suggestions."),
    "PLACE_SOURCE": ("Details for this place come from an unverified source.",
                     "Check the place's details before you go."),
    "OPENING_HOURS": ("Opening hours for this place are not available, so we could not "
                      "confirm it is open at that time.",
                      "Check the opening hours before you go."),
    "OUTSIDE_OPENING_HOURS": ("This activity is scheduled while the place is closed.",
                              "Move it into the place's opening hours."),
    "VISIT_DURATION_DATA": ("The minimum visit time for this place is not available.", None),
    "VISIT_DURATION": ("This visit is shorter than the place needs.",
                       "Allow more time for this visit."),
    "REPEATED_STOP": ("The same place is visited twice in a row.",
                      "Remove one of the visits or replace it with another place."),
    "TRANSFER_GAP": ("There may not be enough time to travel between these activities.",
                     "Leave more time between them."),
    "LEG_ENDPOINTS": ("A travel leg does not connect consecutive activities.",
                      "Regenerate the travel legs for this day."),
    "MISSING_LEG": ("Travel between some activities is missing from the plan.",
                    "Regenerate the travel legs for this day."),
    "LEG_ORDER": ("Travel legs are not in the same order as the activities.",
                  "Regenerate the travel legs for this day."),
    "UNSUPPORTED_LEG": ("No travel time is available between these places.",
                        "Leave extra time between these stops."),
    "TRAVEL_DATA": ("Travel time or distance is missing for part of this day.",
                    "Leave extra time between these stops."),
    "TRAVEL_MISMATCH": ("The plan's travel time or distance does not match our data.",
                        "Regenerate the plan."),
    "TRAVEL_LIMIT": ("Some travel is longer than the limit you set.",
                     "Choose closer stops or raise the limit."),
    "LIMIT_DATA": ("Travel data is incomplete, so your travel limit could not be fully checked.",
                   None),
    "DAILY_LIMIT_DATA": ("Travel data for this day is incomplete, so the daily travel limit "
                         "could not be fully checked.", None),
}
GENERIC_TEXT = ("This part of the plan could not be confirmed.", None)


def fill_user_text(check):
    """Add default userMessage/fixSuggestion to a non-FEASIBLE check missing them."""
    if check.get("status") == "FEASIBLE" or "userMessage" in check:
        return check
    message, fix = DEFAULT_TEXTS.get(check.get("code"), GENERIC_TEXT)
    check["userMessage"] = message
    if fix is not None and "fixSuggestion" not in check:
        check["fixSuggestion"] = fix
    return check


def format_vnd(amount, rounding=round):
    """1200000 -> '1.2 million VND'; 350000 -> '350,000 VND'.

    Millions are shown to one decimal. Pass rounding=ceil for "at least" amounts
    and rounding=floor for "at most" amounts, so that following the advice always
    covers the real number (1,240,000 needed -> "at least 1.3 million").
    """
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not isfinite(amount):
        return "an unknown amount"
    if abs(amount) >= 1_000_000:
        # rounding=round keeps the usual one-decimal formatting of the exact value.
        value = amount / 1_000_000 if rounding is round else rounding(amount / 100_000) / 10
        millions = f"{value:.1f}".rstrip("0").rstrip(".")
        return f"{millions} million VND"
    return f"{amount:,.0f} VND"


def hhmm(minutes):
    """510 -> '08:30'; 1440 -> '24:00'."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def minutes_text(value):
    value = round(value)
    return f"{value} minute" if value == 1 else f"{value} minutes"


def place_label(place, fallback):
    """English display name when available, otherwise the original name or id."""
    if isinstance(place, dict):
        for key in ("nameEn", "name"):
            value = place.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return fallback


def opening_hours_text(name, windows, start, end):
    """Explain a visit outside opening hours and suggest the nearest fitting slot."""
    length = end - start
    shown = ", ".join(f"{hhmm(a)}-{hhmm(b)}" for a, b in windows)
    fitting = [(a, b) for a, b in windows if b - a >= length]
    if not fitting:
        return (f"{name} is open {shown}, which is shorter than this "
                f"{length}-minute visit.",
                f"Shorten the visit to fit {shown} or choose another place.")
    containing = [w for w in fitting if w[0] <= start < w[1]]
    if containing:
        # Starts while open but runs past closing.
        opening, closing = containing[0]
        return (f"{name} closes at {hhmm(closing)}, but this visit ends at {hhmm(end)}.",
                f"Start the visit by {hhmm(closing - length)} or end it by {hhmm(closing)}.")
    upcoming = [w for w in fitting if w[0] > start]
    if upcoming:
        opening = min(upcoming)[0]
        return (f"{name} opens at {hhmm(opening)}, but this visit starts at {hhmm(start)}.",
                f"Move the visit to start at {hhmm(opening)} or later.")
    opening, closing = max(fitting)
    return (f"{name} closes at {hhmm(closing)}, but this visit starts at {hhmm(start)}.",
            f"Start the visit by {hhmm(closing - length)}.")


def _positive(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        return None
    return value if value > 0 else None


def _find(records, record_id):
    for record in records or []:
        if isinstance(record, dict) and record.get("id") == record_id:
            return record
    return None


def _cheaper_hotels(hotels, current, rooms, nights, limit_vnd):
    """Other hotels at the same destination whose stay fits limit_vnd, dearest first."""
    fitting = []
    for hotel in hotels or []:
        if not isinstance(hotel, dict) or hotel.get("id") == current.get("id"):
            continue
        price = _positive(planning_price(hotel, hotel=True))
        if (price is None or hotel.get("destinationId") != current.get("destinationId")
                or hotel.get("currency", "VND") != "VND"):
            continue
        stay = price * rooms * nights
        if stay <= limit_vnd:
            fitting.append({"hotelId": hotel.get("id"), "name": place_label(hotel, hotel.get("id")),
                            "pricePerRoomNightVnd": price, "stayCostVnd": stay})
    return sorted(fitting, key=lambda h: -h["pricePerRoomNightVnd"])[:2]


def budget_fix_options(cost, request=None, plan=None, dataset=None):
    """TPVA-88: concrete, structured ways to bring an over-budget plan under budget.

    Returns [] unless the BUDGET check is INFEASIBLE with known numbers. Options:
    DROP_NIGHT, CHEAPER_HOTEL, DROP_ACTIVITIES and RAISE_BUDGET (always last).
    Each has savingVnd and coversOverBudget; options that cover the overrun
    come first. Only amounts the cost check counted (verified) are used.
    """
    budget, known = cost.get("budget"), cost.get("known_total")
    if cost.get("status") != "INFEASIBLE" or budget is None or known is None or known <= budget:
        return []
    over = known - budget
    request, plan, dataset = request or {}, plan or {}, dataset or {}
    breakdown = cost.get("breakdown") or {}
    duration = request.get("durationDays")
    nights = max(0, duration - 1) if isinstance(duration, int) and not isinstance(duration, bool) else 0
    options = []

    accommodation = _positive(breakdown.get("accommodation"))
    hotel = _find(dataset.get("hotels"), plan.get("hotelId")) or {}
    hotel_name = place_label(hotel, "your hotel")
    if accommodation and nights >= 2:
        saving = accommodation / nights
        options.append({"action": "DROP_NIGHT", "hotelId": plan.get("hotelId"), "hotelName": hotel_name,
                        "nights": nights, "savingVnd": round(saving), "coversOverBudget": saving >= over})
    if accommodation and nights >= 1 and accommodation > over:
        option = {"action": "CHEAPER_HOTEL", "hotelId": plan.get("hotelId"), "hotelName": hotel_name,
                  "currentPerNightVnd": round(accommodation / nights),
                  "maxPerNightVnd": int((accommodation - over) // nights),
                  "savingVnd": round(over), "coversOverBudget": True, "alternatives": []}
        room_price = _positive(planning_price(hotel, hotel=True))
        if room_price:
            rooms = max(1, round(accommodation / (room_price * nights)))
            option["alternatives"] = _cheaper_hotels(dataset.get("hotels"), hotel, rooms, nights,
                                                     accommodation - over)
        options.append(option)

    places = {}
    for collection, kind in (("attractions", "activities"), ("dining", "dining")):
        for place in dataset.get(collection) or []:
            if isinstance(place, dict):
                places[(kind, place.get("id"))] = place
    place_of = {a.get("activityId"): a.get("placeId")
                for day in plan.get("days") or [] for a in (day or {}).get("activities") or []}
    paid = sorted((e for e in cost.get("costEvidence") or []
                   if _positive(e.get("knownGroupAmountVnd"))),
                  key=lambda e: -e["knownGroupAmountVnd"])
    dropped, saved = [], 0
    for entry in paid:
        if saved >= over:
            break
        place_id = place_of.get(entry.get("activityId"))
        dropped.append({"activityId": entry.get("activityId"), "placeId": place_id,
                        "name": place_label(places.get((entry.get("category"), place_id)),
                                            place_id or entry.get("activityId")),
                        "savingVnd": round(entry["knownGroupAmountVnd"])})
        saved += entry["knownGroupAmountVnd"]
    if dropped:
        options.append({"action": "DROP_ACTIVITIES", "activities": dropped,
                        "savingVnd": round(saved), "coversOverBudget": saved >= over})

    options.sort(key=lambda option: not option["coversOverBudget"])
    options.append({"action": "RAISE_BUDGET", "budgetIncreaseVnd": round(over),
                    "savingVnd": None, "coversOverBudget": True})
    return options


def _option_text(option):
    action = option["action"]
    if action == "DROP_NIGHT":
        return (f"stay one night fewer at {option['hotelName']} "
                f"(saves about {format_vnd(option['savingVnd'])})")
    if action == "CHEAPER_HOTEL":
        if option["alternatives"]:
            alt = option["alternatives"][0]
            return (f"switch from {option['hotelName']} to {alt['name']} "
                    f"({format_vnd(alt['pricePerRoomNightVnd'])} per room night)")
        return (f"choose a hotel costing at most {format_vnd(option['maxPerNightVnd'], floor)} per night "
                f"instead of {option['hotelName']} ({format_vnd(option['currentPerNightVnd'])})")
    if action == "DROP_ACTIVITIES":
        names = ", ".join(item["name"] for item in option["activities"])
        return f"drop {names} (saves {format_vnd(option['savingVnd'])})"
    return f"raise your budget by at least {format_vnd(option['budgetIncreaseVnd'], ceil)}"


def budget_fix_text(options):
    """One sentence from the options: up to two that cover the overrun, else a combination."""
    changes = [o for o in options if o["action"] != "RAISE_BUDGET"]
    covering = [o for o in changes if o["coversOverBudget"]][:2]
    if covering:
        text = ", or ".join(_option_text(o) for o in covering)
    else:
        text = _option_text(options[-1])
        if changes:
            text += "; " + " and ".join(_option_text(o) for o in changes) + " would help but is not enough"
    return text[0].upper() + text[1:] + "."


def budget_warning_text(over):
    """The plan fits at representative prices but not at the highest listed ones."""
    return ("At the highest listed prices, this trip could go over your budget "
            f"by about {format_vnd(over)}.")


def budget_text(cost, request=None, plan=None, dataset=None):
    """userMessage/fixSuggestion for the BUDGET check from the cost result.

    With request/plan/dataset the over-budget suggestion names the hotel,
    activities and amounts (TPVA-88); without them it stays generic.
    """
    status = cost.get("status")
    budget = cost.get("budget")
    known = cost.get("known_total")
    breakdown = cost.get("breakdown") or {}
    if status == "INFEASIBLE" and budget is not None and known is not None:
        over = known - budget
        message = (f"This plan is over budget by {format_vnd(over)} "
                   f"({format_vnd(known)} of {'known and estimated' if cost.get('estimated') else 'known'} costs against a "
                   f"{format_vnd(budget)} budget).")
        if plan is not None:
            return message, budget_fix_text(budget_fix_options(cost, request, plan, dataset))
        if (breakdown.get("accommodation") or 0) > 0:
            fix = "Drop one hotel night or choose a cheaper hotel."
        elif (breakdown.get("activities") or 0) > 0 or (breakdown.get("dining") or 0) > 0:
            fix = "Replace some paid activities or meals with cheaper or free ones."
        else:
            fix = f"Raise your budget by at least {format_vnd(over, ceil)}."
        return message, fix
    if status == "UNVERIFIED":
        if budget is None:
            return "Your budget is missing, so costs could not be checked.", "Enter a budget amount."
        missing = cost.get("missing_costs") or []
        named = [label for key, label in (("transport", "transport"),
                                         ("accommodation", "accommodation"))
                 if key in missing]
        items = len(missing) - len(named)
        if items:
            named.append(f"{items} activit{'y' if items == 1 else 'ies'} or meal{'' if items == 1 else 's'}")
        listed = ", ".join(named) if named else "some items"
        known_part = (f" Known costs so far are {format_vnd(known)} of your "
                      f"{format_vnd(budget)} budget." if known is not None else "")
        return (f"Some prices are not available yet ({listed}), so the total could not be "
                f"checked against your budget.{known_part}",
                "Treat the total as a minimum and keep some budget in reserve.")
    return None, None
