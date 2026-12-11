"""Meal-aware planning hints for M3."""

import math
import re

from app.services.ai.opening_hours import (
    normalize_opening_hours,
)

MEAL_WINDOWS = {
    "breakfast": (390, 540, 30),
    "lunch": (660, 840, 60),
    "dinner": (1020, 1230, 60),
}


def minutes(value):
    if not isinstance(value, str):
        return None

    if not re.fullmatch(
        r"(?:[01]\d|2[0-3]):[0-5]\d",
        value,
    ):
        return None

    hour, minute = map(int, value.split(":"))

    return hour * 60 + minute


def meal_duration(place, default):
    value = place.get("durationMin")

    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    ):
        return math.ceil(value)

    return default


def classify_meal(place, meal):
    start, end, default = MEAL_WINDOWS[meal]

    duration = meal_duration(place, default)

    if duration > end - start:
        return "incompatible"

    hours = normalize_opening_hours(place)

    schedule = hours.get("scheduleType")
    status = hours.get("status")

    if schedule == "ALWAYS":
        opening, closing = 0, 1440

    elif schedule == "DAILY":
        opening = minutes(hours.get("open"))
        closing = minutes(hours.get("close"))

        if (
            opening is None
            or closing is None
            or opening >= closing
        ):
            return "unknown"

    else:
        return "unknown"

    available_start = max(start, opening)
    available_end = min(end, closing)

    if available_end - available_start < duration:
        return "incompatible"

    if status in ("REPORTED", "VERIFIED"):
        return "reported"

    if status == "UNVERIFIED":
        return "unverified"

    return "unknown"


def build_meal_options(context):
    result = {}

    for meal in MEAL_WINDOWS:
        groups = {
            "reportedIds": [],
            "unverifiedIds": [],
            "unknownIds": [],
        }

        for place in context.get("dining", []):
            pid = place.get("id")

            if not isinstance(pid, str) or not pid:
                continue

            status = classify_meal(place, meal)

            if status == "reported":
                groups["reportedIds"].append(pid)

            elif status == "unverified":
                groups["unverifiedIds"].append(pid)

            elif status == "unknown":
                groups["unknownIds"].append(pid)

        result[meal] = groups

    return result
