"""Estimated costs from the dataset, used when no verified price exists.

Rule (goal: "costs ... are estimates based on the dataset"): a price marked
priceStatus ESTIMATED counts toward the trip total only when the record names
a source. The result is flagged as estimated so the UI can say so; a missing
price is never treated as zero and a price without a source is never used.
"""

from math import ceil, isfinite

from app.services.destination_resolution import name_key, resolve_destination_id

# Rooms are shared by this many adults when a hotel record does not say.
DEFAULT_ROOM_CAPACITY = 2

ESTIMATED_COST_NOTE = (
    "Some prices are estimates from the dataset (tickets, meals, hotel or transport), "
    "not booking quotes. Check them before you book."
)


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
    return (isinstance(record, dict) and record.get("priceStatus") == "ESTIMATED"
            and record.get("currency", "VND") == "VND" and has_source(record))


# OpenTripMap places carry no price. Their "kinds" decide a rule-based estimate:
# public sites (temples, parks, viewpoints, monuments, beaches) are free to
# enter, a museum ticket is about MUSEUM_TICKET_VND, and paid attractions whose
# price varies too much (theme parks, zoos, spas) stay unknown.
MUSEUM_TICKET_VND = 40000
_UNKNOWN_KINDS = {"amusements", "amusement_parks", "water_parks", "zoos", "aquariums",
                  "baths_and_saunas", "ferris_wheels", "roller_coasters", "sport",
                  "theatres_and_entertainments", "casino", "adult"}
_FREE_KINDS = {"religion", "natural", "view_points", "architecture", "historic",
               "monuments_and_memorials", "gardens_and_parks", "urban_environment",
               "beaches", "bridges", "squares", "historic_architecture", "fountains",
               "churches", "buddhist_temples", "pagodas", "other_temples", "lakes", "waterfalls",
               "nature_reserves", "islands", "geological_formations", "caves"}
MEALS_PER_DAY = 2  # lunch and dinner; breakfast is often included with the room
DEFAULT_MEAL_VND = 80000  # a casual sit-down meal per person when the dataset has too few restaurants


def kind_based_price(place):
    """(perPersonVnd, basis) for an unpriced imported place, or None."""
    if not isinstance(place, dict) or place.get("priceVnd") is not None:
        return None
    kinds = place.get("kinds")
    if not isinstance(kinds, str) or not kinds.strip():
        return None
    kinds = {k.strip() for k in kinds.split(",")}
    if kinds & _UNKNOWN_KINDS:
        return None
    if "museums" in kinds:
        return MUSEUM_TICKET_VND, "Typical museum ticket in Vietnam (OpenTripMap lists it as a museum)."
    if kinds & _FREE_KINDS:
        return 0, "Public site with no entry ticket (OpenTripMap lists it as a temple, park, viewpoint or monument)."
    return None


def estimated_place_cost(place, travelers):
    """(groupAmountVnd, basis) for one ticket or meal from an estimate, or None.

    Order: a sourced ESTIMATED price; the midpoint of a sourced ESTIMATED
    price range; the kind-based rule for imported places.
    """
    if not isinstance(place, dict):
        return None
    if _estimated(place):
        if place.get("priceVnd") is not None:
            price, scope = _amount(place["priceVnd"]), place.get("priceScope")
        elif place.get("avgPricePerPersonVnd") is not None:
            price, scope = _amount(place["avgPricePerPersonVnd"]), "perPerson"
        else:
            price, scope = None, None
            band = place.get("priceRangeVnd")
            if isinstance(band, dict):
                low, high = _amount(band.get("min")), _amount(band.get("max"))
                if low is not None and high is not None and high >= low:
                    price = round((low + high) / 2, -3)
                    scope = band.get("scope", place.get("priceScope"))
        if price is not None and scope in ("perPerson", "group"):
            basis = place.get("priceBasis") or "Estimated price from the dataset."
            return (price * travelers if scope == "perPerson" else price), basis
        return None
    if place.get("priceStatus") in (None, "UNKNOWN") and place.get("priceRangeVnd") is None:
        rule = kind_based_price(place)
        if rule is not None:
            return rule[0] * travelers, rule[1]
    return None


def meal_allowance(request, dataset):
    """Meals for the whole group when the plan schedules none."""
    prices = sorted(p for p in (_amount(d.get("avgPricePerPersonVnd")) for d in dataset.get("dining", [])
                                if isinstance(d, dict) and d.get("priceStatus") in ("ESTIMATED", "KNOWN", "VERIFIED"))
                    if p)
    if len(prices) >= 3:
        per_meal = prices[len(prices) // 2]
        basis = "Median meal price of restaurants in the dataset"
    else:
        per_meal = DEFAULT_MEAL_VND
        basis = "Typical casual meal price in Vietnam (the dataset has too few restaurants here)"
    days, count = request["durationDays"], request["travelers"]["count"]
    meals = MEALS_PER_DAY * days
    return {
        "category": "dining", "name": f"Meals ({meals} meals x {count} travellers)",
        "referenceId": None, "amountVnd": per_meal * meals * count, "unitPriceVnd": per_meal,
        "meals": meals, "travelers": count, "basis": basis + f", {MEALS_PER_DAY} meals a day.",
        "source": None,
    }


def estimated_accommodation(request, plan, dataset):
    """Hotel chosen in the plan: price per room night x rooms x nights."""
    nights = max(0, request["durationDays"] - 1)
    if nights == 0:
        return None  # day trips need no hotel; handled by the caller
    hotel_id = plan.get("hotelId")
    hotels = [h for h in dataset.get("hotels", []) if isinstance(h, dict) and h.get("id") == hotel_id]
    if hotel_id is None or len(hotels) != 1 or not _estimated(hotels[0]):
        return None
    hotel = hotels[0]
    price = _amount(hotel.get("pricePerRoomNightVnd"))
    if not price:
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
        "basis": hotel.get("priceBasis") or "Published from-price per room night.",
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


def estimated_transport(request, plan, dataset):
    """Round trip for the group on the cheapest matching ESTIMATED fare.

    A trip that starts in the destination itself needs no intercity fare (0).
    The traveller's preferred modes are respected when given.
    """
    keys, departure_id = _departure_keys(request, dataset)
    if departure_id is not None and departure_id == plan.get("destinationId"):
        return {"category": "transport", "name": "Starts in the destination", "amountVnd": 0,
                "referenceId": None, "source": None,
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
             and _estimated(r) and _amount(r.get("price"))
             and r.get("priceScope") == "perPerson"
             and (not modes or r.get("kindOfTransport") in modes)]
    if not fares:
        return None
    fare = min(fares, key=lambda r: (r["price"], str(r.get("id"))))
    legs = 1 if fare.get("tripType") == "roundTrip" else 2
    count = request["travelers"]["count"]
    return {
        "category": "transport",
        "name": f'{fare.get("from")} → {fare.get("to")} ({fare.get("kindOfTransport")}, round trip)',
        "referenceId": fare.get("id"), "amountVnd": fare["price"] * count * legs,
        "perPersonOneWayVnd": fare["price"] if legs == 2 else fare["price"] / 2,
        "travelers": count, "source": fare.get("sourceUrl") or fare.get("source"),
        "basis": fare.get("priceBasis") or "Reference one-way fare, counted both ways.",
    }
