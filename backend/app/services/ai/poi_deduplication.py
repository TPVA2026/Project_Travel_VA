"""Conservative POI deduplication for M3 planning context."""

import logging
import math
import re
import unicodedata

from app.algorithms.validation_common import _coordinates

log = logging.getLogger(__name__)

EXACT_NAME_DISTANCE_M = 100
ALIAS_DISTANCE_M = 300
COMPLEX_DISTANCE_M = 700

GENERIC_WORDS = {
    "the", "of", "a", "an", "and",
    "royal", "entrance", "to",
}

COMPLEX_PHRASES = (
    "abandoned water park",
)


def normalize_name(value):
    if not isinstance(value, str):
        return ""

    value = unicodedata.normalize("NFKD", value.casefold())

    value = "".join(
        c for c in value
        if not unicodedata.combining(c)
    )

    value = value.replace("đ", "d")
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    value = re.sub(r"\bwaterpark\b", "water park", value)

    return " ".join(value.split())


def canonical_name(value):
    name = normalize_name(value)

    name = re.sub(
        r"\bimperial citadel\b",
        "imperial city",
        name,
    )

    words = [
        word for word in name.split()
        if word not in GENERIC_WORDS
    ]

    return frozenset(words)


def distance_m(a, b):
    start = _coordinates(a)
    end = _coordinates(b)

    if start is None or end is None:
        return None

    lat1, lon1, lat2, lon2 = map(
        math.radians, (*start, *end)
    )

    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin((lon2 - lon1) / 2) ** 2
    )

    return 2 * 6371000 * math.asin(
        min(1.0, math.sqrt(h))
    )


def duplicate_poi(a, b):
    destination_a = a.get("destinationId")
    destination_b = b.get("destinationId")

    if not destination_a or destination_a != destination_b:
        return False

    distance = distance_m(a, b)

    if distance is None or distance > COMPLEX_DISTANCE_M:
        return False

    name_a = normalize_name(a.get("name"))
    name_b = normalize_name(b.get("name"))

    if not name_a or not name_b:
        return False

    # Exact normalized names.
    if (
        name_a == name_b
        and distance <= EXACT_NAME_DISTANCE_M
    ):
        return True

    # Equivalent names and aliases.
    if distance <= ALIAS_DISTANCE_M:
        words_a = canonical_name(name_a)
        words_b = canonical_name(name_b)

        if len(words_a) >= 2 and words_a == words_b:
            return True

        # A destination prefix may appear in only one name.
        shorter, longer = sorted(
            (words_a, words_b),
            key=len,
        )

        if (
            len(shorter) >= 2
            and shorter < longer
            and len(longer - shorter) == 1
        ):
            extra = next(iter(longer - shorter))

            city_words = set(
                normalize_name(a.get("city")).split()
                + normalize_name(b.get("city")).split()
            )

            if extra in city_words:
                return True

    # Multiple components of one named attraction complex.
    for phrase in COMPLEX_PHRASES:
        if phrase in name_a and phrase in name_b:
            return True

    return False


def deduplicate_imported(curated, imported):
    """Preserve curated records and existing imported ranking."""

    kept = []

    references = [
        p.model_dump(by_alias=True)
        for p in curated
    ]

    for place in imported:
        record = place.model_dump(by_alias=True)

        duplicate = next(
            (
                existing
                for existing in references
                if duplicate_poi(record, existing)
            ),
            None,
        )

        if duplicate is not None:
            log.debug(
                "POI_DUPLICATE removed=%s kept=%s",
                record.get("id"),
                duplicate.get("id"),
            )
            continue

        kept.append(place)
        references.append(record)

    return kept
