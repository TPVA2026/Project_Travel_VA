def to_compact(plan):
    return {
        "title": plan["title"],
        "theme": plan.get("theme") or "Travel discovery",
        "differenceSummary": (
            plan.get("differenceSummary") or "Local experiences"
        ),
        "destinationId": plan["destinationId"],
        "hotelId": plan.get("hotelId"),
        "days": [
            {
                "activities": [
                    {
                        key: activity[key]
                        for key in (
                            "placeId",
                            "startTime",
                            "endTime",
                            "reason",
                        )
                    }
                    for activity in day["activities"]
                ]
            }
            for day in plan["days"]
        ],
        "missingData": plan["missingData"],
        "assumptions": plan["assumptions"],
    }
