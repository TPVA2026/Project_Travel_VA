"""TPVA-140: turn a signed-in user's saved trips into ranking history.

`algorithms.ranking.build_history_profile` needs records shaped
``{"planId", "interestTags", "source"}``. Saved trips only store the chosen
itinerary, so the tags are derived here from its sightseeing stops with the
same per-place rules as `ranking._candidate_tags`. Nothing comes from the
client: the owner id is the verified Google `sub` and the trips are read from
`trip_store` on the server.

`services.ai.trip_history.get_trip_history` stays unchanged: the AI prompt uses
its place-id shape.
"""

from app.algorithms.ranking import (
    attraction_index,
    attraction_interest_tags,
    verified_attraction,
)
from app.services.destination_resolution import request_destination, resolve_destination_id
from app.services.trip_store import get_trip, list_trips

HISTORY_SOURCE = "saved_trip"
# alpha stops growing at 3 usable plans (ranking.build_history_profile).
MAX_HISTORY_RECORDS = 3


def itinerary_interest_tags(itinerary: dict, dataset: dict) -> list[str]:
    """Tags of one chosen itinerary; stops that cannot be tagged are skipped.

    Only `sightseeing` activities count. A stop must be a verified attraction of
    this dataset (in `attractions`, unique id, source not UNVERIFIED) and carry
    valid `interestTags` metadata; otherwise it adds nothing. No tag is guessed
    from names or AI text.
    """
    places, duplicate_ids = attraction_index(dataset)
    tags = set()
    for day in itinerary.get("days") or []:
        if not isinstance(day, dict):
            continue
        for activity in day.get("activities") or []:
            if not isinstance(activity, dict) or activity.get("type") != "sightseeing":
                continue
            place = verified_attraction(activity.get("placeId"), places, duplicate_ids)
            if place is None:
                continue
            place_tags = attraction_interest_tags(place)
            if place_tags is None:
                continue
            tags.add("sightseeing")
            tags.update(place_tags)
    return sorted(tags)


def build_selected_history(owner_id: str | None, destination_id: str | None,
                           dataset: dict, limit: int = MAX_HISTORY_RECORDS) -> list[dict]:
    """Ranking history of `owner_id` for one destination, newest trip first.

    Reads only trips with a chosen itinerary (`selected`). Trips whose stops give
    no tag are skipped and do not use up the limit, so up to `limit` usable trips
    are returned.
    """
    if not owner_id or not destination_id or limit <= 0:
        return []
    history = []
    for summary in list_trips(owner_id):
        trip = get_trip(owner_id, summary["id"])
        itinerary = (trip or {}).get("itinerary")
        if not isinstance(itinerary, dict) or itinerary.get("destinationId") != destination_id:
            continue
        tags = itinerary_interest_tags(itinerary, dataset)
        if not tags:
            continue
        history.append({"planId": str(trip["id"]), "interestTags": tags,
                        "source": HISTORY_SOURCE})
        if len(history) >= limit:
            break
    return history


def selected_history_for_request(owner_id: str | None, request: dict,
                                 dataset: dict) -> list[dict] | None:
    """History for a validated request, or None when there is no signed-in owner."""
    if not owner_id:
        return None
    destination_id = resolve_destination_id(
        request_destination(request), dataset.get("destinations", []),
    )
    return build_selected_history(owner_id, destination_id, dataset)
