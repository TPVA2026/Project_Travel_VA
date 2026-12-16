"""Shared presence-based planning price status for M3 and M4.

In the agreed TPVA policy, all numeric dataset prices are usable for planning.
Their old priceStatus/verification labels do not determine budget feasibility.
"""

from app.services.ai.planning_price import planning_cost_status


def price_evidence_status(place: dict, *, dining: bool) -> str:
    return planning_cost_status(place, dining=dining)
