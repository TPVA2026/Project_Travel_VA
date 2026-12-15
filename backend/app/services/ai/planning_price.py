"""M3 planning-price adapter pending the shared M2/M4 price contract.

A numeric planning price means the amount is available, NOT that a vendor
has verified it. Keep raw evidence fields for M4 and the UI.
"""
from math import isfinite

from app.services.price_evidence import price_evidence_status


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if isfinite(value) and value >= 0 else None


def planning_price(place: dict, *, dining: bool = False):
    """Representative VND amount; never fabricate a value for missing data."""
    explicit = _number(place.get("planningPriceVnd"))
    if explicit is not None:
        return explicit

    price_type = str(place.get("priceType") or "").upper()
    raw_range = place.get("priceRangeVnd")
    bounds = raw_range if isinstance(raw_range, dict) else {}
    low = _number(bounds.get("min"))
    high = _number(bounds.get("max"))

    if price_type == "RANGE" and low is not None and high is not None:
        return (low + high) / 2
    if price_type == "FROM" and low is not None:
        return low

    field = "avgPricePerPersonVnd" if dining else "priceVnd"
    direct = _number(place.get(field))
    if direct is not None:
        return direct
    # Legacy range-only inputs without a priceType are still usable when
    # both bounds are present; preserve the evidence for the UI/M4.
    if not price_type and low is not None and high is not None:
        return (low + high) / 2
    return None


def planning_cost_status(place: dict, *, dining: bool = False) -> str:
    """Preserve evidence status until M4 adopts the shared representative-price policy."""
    if planning_price(place, dining=dining) is None:
        return "NO_DATA"
    status = price_evidence_status(place, dining=dining)
    # An explicit price range can provide a provisional planning number
    # even when legacy priceVnd / avgPricePerPersonVnd is absent.
    return "UNVERIFIED" if status == "NO_DATA" else status
