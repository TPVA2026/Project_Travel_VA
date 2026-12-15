"""Hotel, transport and estimated place costs read from the dataset.

Every amount comes from a price written in the dataset; nothing is guessed
here. Hotel and transport prices count when the record is a normal (KNOWN)
price, or an ESTIMATED price that names a source; ESTIMATED amounts are
flagged so the UI can say so. A missing price is never treated as zero.
"""

from math import ceil, isfinite

from app.services.destination_resolution import name_key, resolve_destination_id
from app.services.ai.planning_price import planning_price

# Rooms are shared by this many adults when a hotel record does not say.
DEFAULT_ROOM_CAPACITY = 2

ESTIMATED_COST_NOTE = (
    "Some prices are estimates from the dataset (tickets, meals, hotel or transport), "
    "not booking quotes. Check them before you book."
)

# TPVA-95: the dataset has no taxi / ride-hailing prices, so getting around inside
# the destination is listed as not counted (never as 0) and the total is a minimum.
LOCAL_TRANSPORT_NOT_COUNTED = {
    "category": "localTransport",
    "name": "Local transport in the destination",
    "amountVnd": None,
    "reason": "No taxi or ride-hailing prices in the dataset; this cost is not in the total.",
}

MINIMUM_ESTIMATE_REASONS = {
    "CHEAPEST_FARE": "Transport uses the cheapest matching fare in the dataset.",
    "ROOM_PRICE_FROM": "The hotel uses its lowest listed (\"from\") room price.",
    "LOCAL_TRANSPORT_NOT_INCLUDED": "Local transport in the destination is not included.",
}


def minimum_estimate(dataset_items):
    """(reason codes, uncounted items) explaining why the trip total is a lower bound.

    dataset_items: hotel/transport items that estimated_transport /
    estimated_accommodation returned (a supplied quote is not one of them).
    """
    categories = {item["category"] for item in dataset_items if item.get("amountVnd")}
    reasons = [code for code, category in (("CHEAPEST_FARE", "transport"),
                                           ("ROOM_PRICE_FROM", "accommodation"))
               if category in categories]
    reasons.append("LOCAL_TRANSPORT_NOT_INCLUDED")
    return reasons, [dict(LOCAL_TRANSPORT_NOT_COUNTED)]


def _amount(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not isfinite(value):
        return None
    return value if value >= 0 else None


def has_source(record):
    """True when an estimated price says where it came from."""
    if not isinstance(record, dict):
        return False
    evidence = record.get("diningEstimateEvidence") or {}
    keys = ("sourceUrl", "priceSourceUrl", "source", "priceSourceType", "priceBasis")
    return any(isinstance(record.get(k), str) and record[k].strip() for k in keys) or bool(
        isinstance(evidence, dict) and (evidence.get("sourceUrl") or evidence.get("basis")))


def _estimated(record):
    """Legacy evidence label used by callers requesting an explicit estimate."""
    return (isinstance(record, dict) and record.get("priceStatus") == "ESTIMATED"
            and record.get("currency", "VND") == "VND" and has_source(record))


def _known(record):
    """All numeric dataset prices count, regardless of legacy verification labels."""
    return isinstance(record, dict) and record.get("currency", "VND") == "VND"


def estimated_place_cost(place, travelers):
    """Compatibility helper; M4's evaluator now uses planning_price instead."""
    if not _estimated(place):
        return None
    if place.get("priceVnd") is not None:
        price, scope = _amount(place["priceVnd"]), place.get("priceScope")
    else:
        price, scope = _amount(place.get("avgPricePerPersonVnd")), "perPerson"
    if price is None or scope not in ("perPerson", "group"):
        return None
    basis = place.get("priceBasis") or "Estimated price from the dataset."
    return (price * travelers if scope == "perPerson" else price), basis


def estimated_accommodation(request, plan, dataset):
    """Hotel chosen in the plan: price per room night x rooms x nights.

    Rooms hold capacityAdults guests (DEFAULT_ROOM_CAPACITY when the record says nothing).
    """
    nights = max(0, request["durationDays"] - 1)
    if nights == 0:
        return None  # day trips need no hotel; handled by the caller
    hotel_id = plan.get("hotelId")
    hotels = [h for h in dataset.get("hotels", []) if isinstance(h, dict) and h.get("id") == hotel_id]
    if hotel_id is None or len(hotels) != 1 or not _known(hotels[0]):
        return None
    hotel = hotels[0]
    price = planning_price(hotel, hotel=True)
    if price is None:  # 0 is a real (free) price; only a missing price is unknown
        return None
    capacity = hotel.get("capacityAdults")
    assumed = not (isinstance(capacity, int) and not isinstance(capacity, bool) and capacity > 0)
    capacity = DEFAULT_ROOM_CAPACITY if assumed else capacity
    rooms = ceil(request["travelers"]["count"] / capacity)
    return {
        "category": "accommodation", "name": hotel.get("nameEn") or hotel.get("name") or hotel_id,
        "referenceId": hotel_id, "amountVnd": price * rooms * nights,
        "unitPriceVnd": price, "rooms": rooms, "nights": nights,
        "roomCapacity": capacity, "roomCapacityAssumed": assumed,
        "source": hotel.get("sourceUrl") or hotel.get("source"),
        "basis": hotel.get("priceBasis") or "Price per room night from the dataset.",
        "estimated": False,
    }


def _departure_keys(request, dataset):
    departure = request.get("departureLocation")
    keys = set()
    for value in (departure, *(str(departure or "").split(","))):
        key = name_key(value)
        if key:
            keys |= {key, key.replace(" ", "")}
    destination_id = resolve_destination_id(departure, dataset.get("destinations", []))
    return keys, destination_id


def _fare_price(record):
    """Transport has a legacy price field unlike hotel/activity records."""
    amount = planning_price(record)
    return amount if amount is not None else _amount(record.get("price"))


def estimated_transport(request, plan, dataset):
    """Round trip for the group on the cheapest matching dataset fare.

    A trip that starts in the destination itself needs no intercity fare (0).
    The traveller's preferred modes are respected when given.
    """
    keys, departure_id = _departure_keys(request, dataset)
    if departure_id is not None and departure_id == plan.get("destinationId"):
        return {"category": "transport", "name": "Starts in the destination", "amountVnd": 0,
                "referenceId": None, "source": None, "estimated": False,
                "basis": "The trip starts in the destination, so no intercity fare."}
    aliases = {"plane": "flight", "airplane": "flight", "coach": "bus"}
    modes = {aliases.get(name_key(m), name_key(m))
             for m in (request.get("preferences") or {}).get("transportation") or []}
    modes.discard(None)

    def starts_here(row):
        if departure_id is not None and row.get("fromDestinationId") == departure_id:
            return True
        for value in (row.get("from"), row.get("fromDestinationId")):
            key = name_key(value)
            if key and (key in keys or key.replace(" ", "") in keys):
                return True
        return False

    fares = [r for r in dataset.get("transport", []) if isinstance(r, dict)
             and r.get("destinationId") == plan.get("destinationId") and starts_here(r)
             and _known(r) and _fare_price(r) is not None
             and r.get("priceScope") == "perPerson"
             and (not modes or r.get("kindOfTransport") in modes)]
    if not fares:
        return None
    fare = min(fares, key=lambda r: (_fare_price(r), str(r.get("id"))))
    legs = 1 if fare.get("tripType") == "roundTrip" else 2
    count = request["travelers"]["count"]
    return {
        "category": "transport",
        "name": f'{fare.get("from")} → {fare.get("to")} ({fare.get("kindOfTransport")}, round trip)',
        "referenceId": fare.get("id"), "amountVnd": _fare_price(fare) * count * legs,
        "perPersonOneWayVnd": _fare_price(fare) if legs == 2 else _fare_price(fare) / 2,
        "travelers": count, "source": fare.get("sourceUrl") or fare.get("source"),
        "basis": fare.get("priceBasis") or "One-way fare from the dataset, counted both ways.",
        "estimated": False,
    }
