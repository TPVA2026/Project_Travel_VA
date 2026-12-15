"""Geographic planning hints for M3 candidate generation."""

MAX_TRAVEL_MINUTES = 30
MAX_GROUPS = 6
MAX_ATTRACTIONS = 6
MAX_DINING = 3


def build_geographic_groups(context):
    attractions = [
        p["id"] for p in context.get("attractions", [])
    ]

    dining = [
        p["id"] for p in context.get("dining", [])
    ]

    routes = {}

    for origin, target, duration, estimated in (
        context.get("planningTravelTimes", {}).get("rows", [])
    ):
        if duration is not None:
            routes[(origin, target)] = duration

    def nearby(anchor, candidates, limit):
        result = []

        for target in candidates:
            if target == anchor:
                continue

            outward = routes.get((anchor, target))
            inward = routes.get((target, anchor))

            # Do not assume a missing reverse route.
            if outward is None or inward is None:
                continue

            duration = max(outward, inward)

            if duration <= MAX_TRAVEL_MINUTES:
                result.append((duration, target))

        result.sort()

        return result[:limit]

    groups = []
    seen = set()

    for anchor in attractions:
        nearby_attractions = nearby(
            anchor, attractions, MAX_ATTRACTIONS - 1
        )

        nearby_dining = nearby(
            anchor, dining, MAX_DINING
        )

        # Anchor-only proximity can put two far-away places in the same
        # cluster (each near the anchor but distant from each other).
        # Require directed travel evidence in BOTH directions for every
        # pair of suggested stops. Never interpret missing route as zero.
        chosen = [anchor]

        def compatible(target):
            return all(
                target == other or (
                    routes.get((target, other)) is not None
                    and routes.get((other, target)) is not None
                    and max(
                        routes[(target, other)],
                        routes[(other, target)],
                    ) <= MAX_TRAVEL_MINUTES
                )
                for other in chosen
            )

        attraction_ids = [anchor]
        for _, pid in nearby_attractions:
            if compatible(pid):
                chosen.append(pid)
                attraction_ids.append(pid)

        dining_ids = []
        for _, pid in nearby_dining:
            if compatible(pid):
                chosen.append(pid)
                dining_ids.append(pid)

        if len(attraction_ids) < 4 or len(dining_ids) < 2:
            continue

        signature = (
            frozenset(attraction_ids),
            frozenset(dining_ids),
        )

        if signature in seen:
            continue

        seen.add(signature)

        durations = [
            duration
            for duration, _ in (
                nearby_attractions + nearby_dining
            )
        ]

        groups.append({
            "anchorId": anchor,
            "attractionIds": attraction_ids,
            "diningIds": dining_ids,
            "maxAnchorTravelMin": max(durations),
        })

    # Prefer groups that add new geographic choices.
    selected = []
    covered = set()

    while groups and len(selected) < MAX_GROUPS:
        def score(group):
            ids = set(
                group["attractionIds"] + group["diningIds"]
            )

            return (
                -len(ids - covered),
                group["maxAnchorTravelMin"],
                group["anchorId"],
            )

        best = min(groups, key=score)

        selected.append(best)
        covered.update(best["attractionIds"])
        covered.update(best["diningIds"])

        groups.remove(best)

    return selected
