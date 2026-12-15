"""M4-7: cost as a {min, max} range that tells "free" apart from "unknown".

A single total hides two different cases: 0 VND means the place is free
(for example Dong Ba Market, priceVnd: 0), while null means nobody knows the
price. The range keeps them apart:

- RANGE: published priceRangeVnd -> {min, max} (max may be null). Checked first,
  so the highest price stays visible although the budget check uses the midpoint.
- KNOWN: one numeric dataset price -> {a, a}.
- FREE: price 0 in the dataset -> {0, 0}.
- ESTIMATED: an amount the cost check did not accept, or a projection -> {a, a}.
- UNKNOWN: no price at all -> {null, null}.

Trip min adds every known lower bound (an unknown cost is at least 0). Trip max
is null as soon as one item has no upper bound, so the UI can say
"from X VND" instead of inventing a ceiling. The budget verdict
(status/total_cost) uses representative prices; max only feeds budgetWarning.
"""

from math import isfinite

KNOWN, FREE, RANGE, ESTIMATED, UNKNOWN = "KNOWN", "FREE", "RANGE", "ESTIMATED", "UNKNOWN"


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if isfinite(value) and value >= 0 else None


def item_range(*, verified=None, dataset_price=None, price_range=None, estimate=None):
    """{min, max, priceStatus} for one cost item, from the strongest evidence.

    verified: group amount proven by the cost validator.
    dataset_price: group amount from the dataset, verified or not.
    price_range: (min, max) group amounts from priceRangeVnd.
    estimate: group amount from the cost projection.
    """
    verified, dataset_price, estimate = _number(verified), _number(dataset_price), _number(estimate)
    # Keep the original published interval for budget warnings even when
    # its midpoint is the trusted representative amount used for FEASIBLE.
    if price_range is not None:
        low, high = _number(price_range[0]), _number(price_range[1])
        if low is not None and (high is None or high >= low):
            return {"min": low, "max": high, "priceStatus": RANGE}
    if verified is not None:
        return {"min": verified, "max": verified, "priceStatus": FREE if verified == 0 else KNOWN}
    if dataset_price == 0:
        return {"min": 0.0, "max": 0.0, "priceStatus": FREE}
    for amount in (estimate, dataset_price):
        if amount is not None:
            return {"min": amount, "max": amount, "priceStatus": ESTIMATED}
    return {"min": None, "max": None, "priceStatus": UNKNOWN}


def trip_range(items):
    """{min, max, currency, complete, free, unknown} over all cost items."""
    low, high = 0.0, 0.0
    free, unknown = [], []
    for item in items:
        if item["priceStatus"] == UNKNOWN:
            unknown.append(item["name"])
        elif item["priceStatus"] == FREE:
            free.append(item["name"])
        low += item["min"] or 0.0
        high = None if high is None or item["max"] is None else high + item["max"]
    if not isfinite(low) or (high is not None and not isfinite(high)):
        return {"min": None, "max": None, "currency": "VND", "complete": False,
                "free": free, "unknown": unknown, "items": items}
    return {"min": low, "max": high, "currency": "VND", "complete": not unknown,
            "free": free, "unknown": unknown, "items": items}
