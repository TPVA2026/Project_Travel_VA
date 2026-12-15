"""Retrieve the dataset context sent to the LLM (M3).

Input : the curated dataset as returned by data_service.load_dataset()
        ({destinations, attractions, dining, travel_matrix}; a camelCase `travelMatrix` is also accepted).
Output: the prompt shape {destinations, attractions, dining, travelMatrix}.

Rules (so the LLM can only reference real, supported data):
- Only records with a well-formed, unique string `id` are kept. Others are dropped (and logged).
  Ids are never generated, repaired or guessed.
- Read `preferences.destination`; legacy `preferredDestination` is a fallback only.
  Resolve exact IDs or unambiguous dataset name/city/city_name values.
  Filter places using explicit destinationId only; never infer membership from ID prefixes.
  Missing destination IDs or unsupported/ambiguous selections yield an EMPTY context.
- Each place type keeps only its own price field (attractions: priceVnd, dining: avgPricePerPersonVnd);
  the other type's price key is dropped so an unvalidated value can never be read as a price.
- Costs, durations and distances are copied as-is. Missing, non-numeric, negative or non-finite
  values become None (= "No data available"); they are never defaulted to 0 or estimated.
- Travel legs are kept only between retrieved places; no leg is ever invented.
"""
import logging
import math
import re
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError, field_validator, model_validator

from app.algorithms.validation_common import route_estimate
from app.services.ai.indexed_routes import IndexedRoutes
from app.services.ai.opening_hours import normalize_opening_hours
from app.services.ai.planning_price import planning_price
from app.services.destination_resolution import request_destination, resolve_destination_id

log = logging.getLogger(__name__)

PlaceId = Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")]

# Each day needs this many distinct sightseeing places (checked in itinerary_generator).
MIN_DAILY_PLACES = 4
# Most imported (OpenTripMap) places sent to the model for one destination.
IMPORTED_PLACE_LIMIT = 30


def _imported_limit(request: dict, curated_count: int) -> int:
    """How many imported places to add after the curated ones.

    With no curated places, send up to IMPORTED_PLACE_LIMIT. With some, top up only
    when they cannot fill the trip: aim for twice MIN_DAILY_PLACES per day so the
    model still has a choice when opening hours rule some places out.
    """
    if curated_count == 0:
        return IMPORTED_PLACE_LIMIT
    days = request.get("durationDays") if isinstance(request, dict) else None
    if isinstance(days, bool) or not isinstance(days, int) or days < 1:
        days = 1
    needed = MIN_DAILY_PLACES * days
    if curated_count >= needed:
        return 0
    return min(IMPORTED_PLACE_LIMIT, 2 * needed - curated_count)


def _num_or_none(value: Any):
    """Keep a valid non-negative finite number (0 is a real value); anything else is unknown."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return value


class _Record(BaseModel):
    # extra="allow": curated fields we do not know about (name, category, source, ...) pass through untouched.
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    id: PlaceId


class _Destination(_Record):
    pass


class _Place(_Record):
    durationMin: int | float | None = None
    openHours: Any = None  # structure not fixed yet: pass through, never invent

    @field_validator("durationMin", mode="before")
    @classmethod
    def _duration(cls, v):
        return _num_or_none(v)


def _without(data: Any, key: str) -> Any:
    """Copy of a raw record minus `key` (input is never mutated); non-dicts fail validation later."""
    return {k: v for k, v in data.items() if k != key} if isinstance(data, dict) else data


class _Attraction(_Place):
    priceVnd: int | float | None = None

    @model_validator(mode="before")
    @classmethod
    def _no_dining_price(cls, data):
        return _without(data, "avgPricePerPersonVnd")

    @field_validator("priceVnd", mode="before")
    @classmethod
    def _price(cls, v):
        return _num_or_none(v)


class _Dining(_Place):
    avgPricePerPersonVnd: int | float | None = None

    @model_validator(mode="before")
    @classmethod
    def _no_attraction_price(cls, data):
        return _without(data, "priceVnd")

    @field_validator("avgPricePerPersonVnd", mode="before")
    @classmethod
    def _price(cls, v):
        return _num_or_none(v)


class _Leg(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    from_: PlaceId = Field(alias="from")
    to: PlaceId
    durationMin: int | float | None = None
    distanceKm: int | float | None = None

    @field_validator("durationMin", "distanceKm", mode="before")
    @classmethod
    def _num(cls, v):
        return _num_or_none(v)


def _parse(model, raw_items, kind: str) -> list:
    out = []
    for raw in raw_items or []:
        try:
            out.append(model.model_validate(raw))
        except ValidationError:
            label = raw.get("id") if isinstance(raw, dict) else raw
            log.warning("context_builder: dropped %s record with invalid id/shape: %r", kind, label)
    return out


def _unique(records: list, seen: set, kind: str) -> list:
    out = []
    for r in records:
        if r.id in seen:
            log.warning("context_builder: dropped duplicate %s id %s", kind, r.id)
            continue
        seen.add(r.id)
        out.append(r)
    return out


def valid_destination_ids(dataset: dict) -> set[str]:
    """Only explicit, well-formed dataset IDs can establish a destination."""
    return {
        d["id"] for d in dataset.get("destinations", [])
        if isinstance(d, dict) and isinstance(d.get("id"), str)
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", d["id"])
    }


def _destination_of(record: _Record) -> str | None:
    dest = (record.model_extra or {}).get("destinationId")
    return dest if isinstance(dest, str) and dest else None


def _empty() -> dict:
    return {"destinations": [], "attractions": [], "dining": [], "travelMatrix": []}


def _rank_places(
    places: list,
    request: dict,
    *,
    is_dining: bool = False,
) -> list:
    """Rank supported places by preferences, evidence and completeness."""

    preferences = request.get("preferences") or {}
    if not isinstance(preferences, dict):
        preferences = {}

    interests = preferences.get(
        "interests", request.get("interests", [])
    )
    if not isinstance(interests, list):
        interests = []

    terms = []
    for value in interests:
        if isinstance(value, dict):
            value = value.get("type")
        if isinstance(value, str) and value.strip():
            terms.append(value.casefold().strip())

    avoid_terms = []

    if is_dining:
        dining_preferences = preferences.get("dining")

        # Support legacy requests when standard dining is absent.
        if dining_preferences is None:
            dining_preferences = request.get("dining") or {}

        if isinstance(dining_preferences, dict):
            preferred = dining_preferences.get(
                "preferred", dining_preferences.get("likes", [])
            )
            avoid = dining_preferences.get("avoid", [])

            if isinstance(preferred, list):
                terms.extend(
                    value.casefold().strip()
                    for value in preferred
                    if isinstance(value, str) and value.strip()
                )

            if isinstance(avoid, list):
                avoid_terms = [
                    value.casefold().strip()
                    for value in avoid
                    if isinstance(value, str) and value.strip()
                ]

    def score(place):
        data = place.model_dump(by_alias=True)
        searchable = " ".join(
            str(data.get(key) or "")
            for key in (
                "name", "category", "description", "tags",
                "interestTags", "interests", "kinds"
            )
        ).casefold()

        matches = sum(term in searchable for term in terms)
        avoided = sum(term in searchable for term in avoid_terms)

        source = str(data.get("source") or "")
        curated = source != "OpenTripMap"

        has_price = planning_price(data, dining=is_dining) is not None
        completeness = sum(
            data.get(key) is not None
            for key in ("durationMin", "priceVnd", "avgPricePerPersonVnd")
        )

        return (
            avoided,
            -matches,
            -int(curated),
            -int(has_price),
            -completeness,
            place.id,
        )

    return sorted(places, key=score)


def _rank_imported_by_accessibility(
    places, dining, dataset
):
    """Prefer imported places with practical dining access.

    Routing estimates are selection hints, not verified evidence.
    Preserve the existing preference ranking within each tier.
    """
    if not dining:
        return places

    from app.services.ai.indexed_routes import IndexedRoutes

    indexed = IndexedRoutes(dataset)

    def accessibility(place):
        durations = []

        for restaurant in dining:
            outward = indexed.estimate(
                place.id, restaurant.id
            )

            inward = indexed.estimate(
                restaurant.id, place.id
            )

            if outward is None or inward is None:
                continue

            a = outward.get("durationMin")
            b = inward.get("durationMin")

            if a is None or b is None:
                continue

            durations.append(max(a, b))

        if not durations:
            return (3, float("inf"))

        nearest = min(durations)

        if nearest <= 30:
            return (0, 0)

        if nearest <= 60:
            return (1, nearest)

        return (2, nearest)

    return sorted(places, key=accessibility)


def _planning_place(place) -> dict:
    data = place.model_dump(by_alias=True)
    data["openingHours"] = normalize_opening_hours(data)
    data["planningPriceVnd"] = planning_price(
        data, dining="avgPricePerPersonVnd" in data
    )
    # Legacy place-level route estimates are not accepted routing evidence.
    # The travel matrix is the sole source of inter-place measurements.
    for key in ("distancesToAttractions", "distancesToRestaurants", "distanceFromCenter",
                "distanceKm", "distance_from_center"):
        data.pop(key, None)
    return data


def build_context(
    request: dict,
    dataset: dict,
    *,
    limit_places: bool = True,
    theme_hint: str | None = None,
    previous_plans: list[dict] | None = None,
) -> dict:
    wanted = request_destination(request) if isinstance(request, dict) else None

    destinations = _unique(_parse(_Destination, dataset.get("destinations"), "destination"), set(), "destination")
    if not destinations:
        return _empty()
    nationwide = any(destination.id.startswith("VN_") for destination in destinations)
    if nationwide and wanted is None:
        return _empty()  # a country-wide snapshot cannot fit in one model prompt
    if wanted is not None:
        if not isinstance(wanted, str) or not wanted.strip():
            return _empty()
        wanted = resolve_destination_id(wanted, [d.model_dump() for d in destinations])
        if wanted is None:
            return _empty()  # never guess a destination or broaden the search
        destinations = [d for d in destinations if d.id == wanted]

    seen: set[str] = set()  # place ids must be unique across attractions AND dining
    attractions = _unique(_parse(_Attraction, dataset.get("attractions"), "attraction"), seen, "place")
    dining = _unique(_parse(_Dining, dataset.get("dining"), "dining"), seen, "place")
    if wanted is not None:
        attractions = [p for p in attractions if _destination_of(p) == wanted]
        dining = [p for p in dining if _destination_of(p) == wanted]
    from app.services.ai.must_visit import resolve_must_visits

    eligible_places = [
        p.model_dump(by_alias=True)
        for p in attractions
    ]
    must_visit_ids, must_visit_warnings = resolve_must_visits(
        request, eligible_places
    )

    must_visit_places = {
        p.id: p for p in attractions if p.id in must_visit_ids
    }

    if limit_places and attractions:
        curated = [
            p for p in attractions
            if (p.model_extra or {}).get("source") != "OpenTripMap"
        ]
        imported = [
            p for p in attractions
            if (p.model_extra or {}).get("source") == "OpenTripMap"
        ]

        curated = _rank_places(curated, request)
        imported = _rank_places(imported, request)

        if theme_hint and imported:
            from app.services.ai.prompt_templates import (
                theme_place_preferences,
            )

            ranked = theme_place_preferences(
                {
                    "attractions": [
                        p.model_dump(by_alias=True)
                        for p in imported
                    ],
                    "dining": [],
                },
                theme_hint,
                previous_plans=previous_plans,
                attraction_limit=len(imported),
                include_unmatched=True,
            )

            positions = {
                pid: i
                for i, pid in enumerate(
                    ranked["preferredAttractionIds"]
                )
            }

            imported = sorted(
                imported,
                key=lambda p: positions.get(
                    p.id, len(positions)
                ),
            )

        imported = _rank_imported_by_accessibility(
            imported, dining, dataset
        )
        # Price completeness is a soft preference: preserve accessibility
        # and theme order within each tier, but avoid unpriced imported POIs
        # when priced alternatives exist.
        imported = sorted(
            imported,
            key=lambda p: planning_price(
                p.model_dump(by_alias=True)
            ) is None,
        )

        # Curated places come first. Imported POIs are added only when there are
        # too few curated places to fill MIN_DAILY_PLACES on every day.
        from app.services.ai.poi_deduplication import (
            deduplicate_imported,
        )

        imported = deduplicate_imported(
            curated, imported
        )

        attractions = curated + imported[:_imported_limit(request, len(curated))]

    # Must-visits must survive imported-place ranking and limits.
    included = {p.id for p in attractions}
    for place_id in must_visit_ids:
        if place_id not in included:
            attractions.append(must_visit_places[place_id])
            included.add(place_id)

    dining = _rank_places(dining, request, is_dining=True)

    hotels = _unique(
        _parse(_Record, dataset.get("hotels"), "hotel"),
        seen,
        "hotel",
    )

    destination_ids = {d.id for d in destinations}
    hotels = [
        h for h in hotels
        if _destination_of(h) in destination_ids
    ]

    ids = {p.id for p in attractions} | {p.id for p in dining}
    matrix_raw = dataset.get("travel_matrix", dataset.get("travelMatrix"))
    modes = (request.get("preferences") or {}).get("transportation") or []
    transport_mode = modes[0] if modes and isinstance(modes[0], str) else None
    indexed = IndexedRoutes(dataset)
    legs, pairs = [], set()
    for leg in _parse(_Leg, matrix_raw, "travel leg"):
        pair = (leg.from_, leg.to)
        if leg.from_ == leg.to or leg.from_ not in ids or leg.to not in ids or pair in pairs:
            continue  # only legs between retrieved places; never invent or repeat one
        pairs.add(pair)
        # Verified and estimated legs keep their numbers so the model plans enough gap.
        if indexed.estimate(
            leg.from_, leg.to, transport_mode,
            use_coordinates=False,
        ) is None:
            leg = leg.model_copy(update={"durationMin": None, "distanceKm": None})
        legs.append(leg)

    return {
        "destinations": [d.model_dump(by_alias=True) for d in destinations],
        "attractions": [_planning_place(p) for p in attractions],
        "dining": [_planning_place(p) for p in dining],
        "travelMatrix": [leg.model_dump(by_alias=True) for leg in legs],
        **({"mustVisitPlaceIds": must_visit_ids}
           if must_visit_ids else {}),
        **({"mustVisitWarnings": must_visit_warnings}
           if must_visit_warnings else {}),
        **({"hotels": [h.model_dump() for h in hotels]} if hotels else {}),
    }


def planning_travel_times(context: dict, dataset: dict) -> dict:
    """Supply compact M4-compatible travel estimates for scheduling only."""

    attractions = sorted({
        p["id"] for p in context.get("attractions", [])
    })

    dining = sorted({
        p["id"] for p in context.get("dining", [])
    })

    from app.services.ai.indexed_routes import IndexedRoutes

    indexed = IndexedRoutes(dataset)

    ids = sorted(supported_place_ids(context))
    rows = []

    for origin in ids:
        for targets, limit in [(attractions, 5), (dining, 3)]:
            nearby = []

            for target in targets:
                if origin == target:
                    continue

                estimate = indexed.estimate(origin, target)

                if estimate is None:
                    continue

                duration = estimate.get("durationMin")

                if duration is None:
                    continue

                nearby.append([
                    origin,
                    target,
                    duration,
                    estimate.get("estimated", True),
                ])

            nearby.sort(key=lambda row: (
                row[2], row[3], row[1]
            ))

            rows.extend(nearby[:limit])

    return {
        "columns": ["from", "to", "durationMin", "estimated"],
        "rows": rows,
    }


def supported_place_ids(context: dict) -> set[str]:
    """Ids of every place the LLM is allowed to reference."""
    return {p["id"] for p in [*context.get("attractions", []), *context.get("dining", [])]}
