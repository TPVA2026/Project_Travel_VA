"""Resolve requested visits using supported destination places."""

import re
import unicodedata

from app.services.destination_resolution import name_key


KNOWN_ALIASES = {
    "OTM_VN_68_N6861462190": (
        "Hồ Xuân Hương",
        "Ho Xuan Huong",
    ),
}

INTENT_PATTERN = re.compile(
    r"\b(?:muon\s+di|muon\s+den|phai\s+ghe|"
    r"must\s+visit|want\s+to\s+visit)\s+"
)

SEPARATOR_PATTERN = re.compile(
    r"\s+(?:va|and)\s+|[,;]"
)


def _normalize_notes(value):
    """Remove accents while preserving list separators."""
    folded = unicodedata.normalize(
        "NFKD", value
    ).casefold()

    folded = "".join(
        char for char in folded
        if not unicodedata.combining(char)
    ).replace("đ", "d")

    return re.sub(
        r"[^a-z0-9,;.]+", " ", folded
    ).strip()


def _names(place):
    values = [
        place.get("name"),
        place.get("nameVi"),
        place.get("nameEn"),
        place.get("rowName"),
    ]

    aliases = place.get("aliases") or []

    if isinstance(aliases, list):
        values.extend(aliases)

    values.extend(
        KNOWN_ALIASES.get(place.get("id"), ())
    )

    return {
        normalized
        for value in values
        if isinstance(value, str)
        if (normalized := name_key(value))
    }


def _requested_names(notes):
    normalized = _normalize_notes(notes)
    intents = list(INTENT_PATTERN.finditer(normalized))
    selections = []

    for i, match in enumerate(intents):
        end = (
            intents[i + 1].start()
            if i + 1 < len(intents)
            else len(normalized)
        )

        phrase = normalized[match.end():end]

        # Separate itinerary metadata from requested places.
        phrase = re.split(
            r"\b(?:trip pace|budget|ngan sach)\b",
            phrase,
            maxsplit=1,
        )[0]

        for part in SEPARATOR_PATTERN.split(phrase):
            candidate = name_key(part.strip(" ."))

            if candidate:
                selections.append(candidate)

    return selections


def resolve_must_visits(request, attractions, destinations=None):
    if destinations is not None:
        from app.services.destination_resolution import (
            request_destination,
            resolve_destination_id,
        )

        selection = request_destination(request)

        if selection is not None:
            destination_id = resolve_destination_id(
                selection, destinations
            )

            attractions = [
                place for place in attractions
                if destination_id is not None
                and place.get("destinationId") == destination_id
            ]

    notes = request.get("additionalRequirements") or ""

    if not isinstance(notes, str) or not notes.strip():
        return [], []

    selections = _requested_names(notes)

    if not selections:
        return [], []

    matched = []
    warnings = []

    for phrase in selections:
        candidates = [
            place
            for place in attractions
            if phrase in _names(place)
        ]

        unique_ids = {
            place["id"] for place in candidates
        }

        if len(unique_ids) == 1:
            place_id = next(iter(unique_ids))

            if place_id in matched:
                warnings.append({
                    "code": "DUPLICATE_MUST_VISIT",
                    "message":
                        "Must-visit place was requested more than once.",
                    "placeId": place_id,
                })
            else:
                matched.append(place_id)

        elif not unique_ids:
            warnings.append({
                "code": "MUST_VISIT_NO_DATA",
                "message":
                    "No data available for requested place.",
                "requested": phrase,
            })

        else:
            warnings.append({
                "code": "MUST_VISIT_AMBIGUOUS",
                "message":
                    "Multiple supported places match the request.",
                "requested": phrase,
            })

    return matched, warnings


def check_must_visit_plan(plan, required_ids):
    """Report missing must-visits and repeated visits."""
    visits = {}

    for day in plan.get("days", []):
        for activity in day.get("activities", []):
            place_id = activity.get("placeId")
            if place_id:
                visits[place_id] = visits.get(place_id, 0) + 1

    warnings = []

    for place_id in required_ids:
        if place_id not in visits:
            warnings.append({
                "code": "MUST_VISIT_MISSING",
                "placeId": place_id,
                "message": "Requested place is missing from the itinerary.",
            })
        elif visits[place_id] > 1:
            warnings.append({
                "code": "DUPLICATE_MUST_VISIT",
                "placeId": place_id,
                "message": "Requested place appears more than once.",
            })

    return warnings
