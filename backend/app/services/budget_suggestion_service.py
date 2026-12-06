"""Dataset-driven budget suggestion service for trip intake."""

import math

from app.services.data_service import get_destinations, load_dataset
from app.services.destination_resolution import name_key, resolve_destination_id

_REFERENCE_DAILY_PER_PERSON_VND = (850_000, 1_250_000, 1_850_000)
_REFERENCE_INTERCITY_PER_PERSON_VND = (500_000, 800_000, 1_400_000)
_ATTRACTION_TIER_SCALES = (0.7, 1.0, 1.3)
_LOCAL_TRANSIT_DAILY_VND = 120_000

_DATASET_NOTE = "Estimated from verified local hotel, dining, ticket & transit data"
_REFERENCE_NOTE = "Reference domestic range — local hotel/meal dataset prices pending"


def _is_positive_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _percentile(sorted_values: list[float], q: float) -> float:
    """Linear-interpolated percentile over a sorted non-empty sequence."""
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = (len(sorted_values) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_values[lo])
    frac = pos - lo
    return float(sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac)


def _departure_differs(
    departure: str | None,
    destination: str | None,
    dep_dest_id: str | None,
    destination_id: str | None,
) -> bool:
    dep_key = name_key(departure)
    dest_key = name_key(destination)
    if dep_key is None or (destination_id is None and dest_key is None):
        return False
    if dep_dest_id is not None and destination_id is not None:
        return dep_dest_id != destination_id
    if destination_id is not None:
        return True
    return dep_key != dest_key


def _extract_hotel_nightly_rates(dataset: dict, travelers: int) -> list[float]:
    rates: list[float] = []
    for hotel in dataset.get("hotels", []):
        if not isinstance(hotel, dict):
            continue
        price = hotel.get("pricePerRoomNightVnd")
        if not _is_positive_number(price) and hotel.get("priceStatus") != "UNVERIFIED":
            price = hotel.get("pricePerNightVnd")
        if not _is_positive_number(price):
            continue
        cap = hotel.get("capacityAdults")
        capacity = cap if isinstance(cap, int) and not isinstance(cap, bool) and cap > 0 else 2
        rooms = math.ceil(travelers / capacity)
        rates.append(float(rooms * price))
    rates.sort()
    return rates


def _extract_dining_prices(dataset: dict) -> list[float]:
    prices: list[float] = []
    for place in dataset.get("dining", []):
        if not isinstance(place, dict):
            continue
        price = place.get("avgPricePerPersonVnd")
        if not _is_positive_number(price):
            evidence = place.get("diningEstimateEvidence")
            if isinstance(evidence, dict):
                lo = evidence.get("min")
                hi = evidence.get("max")
                if _is_positive_number(lo) and _is_positive_number(hi):
                    price = (float(lo) + float(hi)) / 2.0
        if _is_positive_number(price):
            prices.append(float(price))
    prices.sort()
    return prices


def _extract_intercity_tiers(
    dataset: dict,
    departure: str | None,
    dep_dest_id: str | None,
    travelers: int,
    differs: bool,
) -> list[float]:
    if not differs:
        return [0.0, 0.0, 0.0]

    dep_key = name_key(departure)
    matched_fares: list[float] = []
    all_fares: list[float] = []

    for row in dataset.get("transport", []):
        if not isinstance(row, dict):
            continue
        price = row.get("price")
        if not _is_positive_number(price):
            continue
        if row.get("currency", "VND") != "VND":
            continue
        one_way = float(price) / 2.0 if row.get("tripType") == "roundTrip" else float(price)
        all_fares.append(one_way)

        row_from_id = row.get("fromDestinationId")
        row_from_key = name_key(row.get("from"))
        if (dep_dest_id is not None and row_from_id == dep_dest_id) or (
            dep_key is not None and dep_key in {row_from_key, name_key(row_from_id)}
        ):
            matched_fares.append(one_way)

    if matched_fares:
        matched_fares.sort()
        fares = (
            matched_fares[0],
            _percentile(matched_fares, 0.50),
            _percentile(matched_fares, 0.75),
        )
        return [2.0 * fare * travelers for fare in fares]

    if all_fares:
        all_fares.sort()
        median_fare = _percentile(all_fares, 0.50)
        return [2.0 * median_fare * travelers] * 3

    return [float(amt * travelers) for amt in _REFERENCE_INTERCITY_PER_PERSON_VND]


def suggest_trip_budget(
    *,
    destination: str | None = None,
    departure: str | None = None,
    duration_days: int = 2,
    travelers: int = 2,
) -> dict:
    """Estimate economical, suggested, and comfortable VND budget tiers for a trip."""
    clamped_days = max(1, min(30, int(duration_days)))
    clamped_travelers = max(1, min(99, int(travelers)))

    destinations = get_destinations()
    destination_id = resolve_destination_id(destination, destinations)
    dep_dest_id = resolve_destination_id(departure, destinations) if name_key(departure) else None
    differs = _departure_differs(departure, destination, dep_dest_id, destination_id)

    dataset = load_dataset(destination=destination_id) if destination_id is not None else {}
    hotel_rates = _extract_hotel_nightly_rates(dataset, clamped_travelers) if destination_id else []
    dining_prices = _extract_dining_prices(dataset) if destination_id else []

    if hotel_rates or dining_prices:
        basis = "dataset"
        nights = max(0, clamped_days - 1)
        hotel_tiers = (
            [_percentile(hotel_rates, q) * nights for q in (0.25, 0.50, 0.75)]
            if hotel_rates and nights > 0
            else [0.0, 0.0, 0.0]
        )
        dining_tiers = (
            [
                _percentile(dining_prices, q) * 2.5 * clamped_days * clamped_travelers
                for q in (0.25, 0.50, 0.75)
            ]
            if dining_prices
            else [0.0, 0.0, 0.0]
        )
        ticket_prices = [
            float(a["priceVnd"])
            for a in dataset.get("attractions", [])
            if isinstance(a, dict) and _is_positive_number(a.get("priceVnd"))
        ]
        if ticket_prices:
            mean_ticket = sum(ticket_prices) / len(ticket_prices)
            base_attr = mean_ticket * 2.5 * clamped_days * clamped_travelers
            attr_tiers = [base_attr * scale for scale in _ATTRACTION_TIER_SCALES]
        else:
            attr_tiers = [0.0, 0.0, 0.0]

        local_transit = float(_LOCAL_TRANSIT_DAILY_VND * clamped_days * math.ceil(clamped_travelers / 3))
        intercity_tiers = _extract_intercity_tiers(
            dataset, departure, dep_dest_id, clamped_travelers, differs
        )
        raw_econ, raw_sugg, raw_comf = (
            hotel_tiers[i] + dining_tiers[i] + attr_tiers[i] + local_transit + intercity_tiers[i]
            for i in range(3)
        )
        note = _DATASET_NOTE
    else:
        basis = "reference_band"
        intercity_per_pax = _REFERENCE_INTERCITY_PER_PERSON_VND if differs else (0, 0, 0)
        raw_econ, raw_sugg, raw_comf = (
            float((daily * clamped_days + intercity) * clamped_travelers)
            for daily, intercity in zip(_REFERENCE_DAILY_PER_PERSON_VND, intercity_per_pax)
        )
        note = _REFERENCE_NOTE

    econ_m = max(1, round(raw_econ / 1_000_000))
    sugg_m = max(econ_m + 1, round(raw_sugg / 1_000_000))
    comf_m = max(sugg_m + 1, round(raw_comf / 1_000_000))

    amounts = (econ_m * 1_000_000, sugg_m * 1_000_000, comf_m * 1_000_000)
    tier_defs = (
        ("economical", "Economical", amounts[0]),
        ("suggested", "Suggested", amounts[1]),
        ("comfortable", "Comfortable", amounts[2]),
    )
    tiers = [
        {
            "id": tier_id,
            "label": label,
            "amountVnd": amount_vnd,
            "perPersonVnd": round(amount_vnd / clamped_travelers),
        }
        for tier_id, label, amount_vnd in tier_defs
    ]

    return {
        "basis": basis,
        "destinationId": destination_id,
        "currency": "VND",
        "durationDays": clamped_days,
        "travelers": clamped_travelers,
        "recommendedAmountVnd": amounts[1],
        "minAmountVnd": amounts[0],
        "maxAmountVnd": amounts[2],
        "tiers": tiers,
        "note": note,
    }
