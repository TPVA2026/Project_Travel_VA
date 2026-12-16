"""Indexed route lookup for M3 context selection."""

from collections import defaultdict

from app.algorithms.validation_common import route_estimate


class IndexedRoutes:

    def __init__(self, dataset):
        self.places = defaultdict(list)
        self.routes = defaultdict(list)

        for key in ("attractions", "dining", "hotels"):
            for place in dataset.get(key, []) or []:
                if isinstance(place, dict):
                    pid = place.get("id")

                    if isinstance(pid, str):
                        self.places[pid].append((key, place))

        rows = dataset.get(
            "travelMatrix",
            dataset.get("travel_matrix", [])
        )

        if isinstance(rows, list):
            for row in rows:
                if not isinstance(row, dict):
                    continue

                origin = row.get("from")
                target = row.get("to")

                if isinstance(origin, str) and isinstance(target, str):
                    self.routes[(origin, target)].append(row)

    def estimate(self, origin, target, transport_mode=None, *, use_coordinates=True):
        scoped = {
            "attractions": [],
            "dining": [],
            "hotels": [],
            "travelMatrix": self.routes.get(
                (origin, target), []
            ),
        }

        for pid in dict.fromkeys((origin, target)):
            for key, place in self.places.get(pid, []):
                scoped[key].append(place)

        if transport_mode is None and use_coordinates:
            return route_estimate(scoped, origin, target)

        return route_estimate(
            scoped, origin, target, transport_mode,
            use_coordinates=use_coordinates,
        )
