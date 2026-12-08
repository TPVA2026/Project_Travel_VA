"""Optional demo estimates, separate from verified cost and feasibility."""

from app.services.destination_resolution import name_key


def _transport_estimate(request, plan, dataset):
    origin = name_key(request.get("departureLocation"))
    if origin is None:
        return None
    aliases = {"plane": "flight", "airplane": "flight"}
    modes = {aliases.get(name_key(m), name_key(m))
             for m in (request.get("preferences") or {}).get("transportation", [])}
    fares = [r for r in dataset.get("transport", [])
             if r.get("destinationId") == plan["destinationId"]
             and origin in {name_key(r.get("from")), name_key(r.get("fromDestinationId"))}
             and (not modes or r.get("kindOfTransport") in modes)
             and r.get("priceStatus") == "ESTIMATED"
             and r.get("currency") == "VND" and r.get("priceScope") == "perPerson"
             and r.get("tripType") == "oneWay" and r.get("passengerType") == "adult"]
    if not fares:
        return None
    fare = min(fares, key=lambda r: (r["price"], r["id"]))
    count = request["travelers"]["count"]
    return {"category": "transport", "name": f'{fare["from"]} → {fare["to"]} ({fare["kindOfTransport"]})',
            "amountVnd": fare["price"] * count, "perPersonVnd": fare["price"], "travelers": count,
            "tripType": "oneWay", "passengerType": "adult", "serviceFeesIncluded": True,
            "status": "ESTIMATED", "sourceUrl": fare.get("sourceUrl"),
            "sourceStatus": fare.get("sourceStatus"), "referenceId": fare["id"],
            "selectionPolicy": "lowest_reference_fare", "excludedCosts": ["terminalTransfers"],
            "note": "Giá cố định MVP, một chiều/người lớn, gồm phí dịch vụ; chưa bổ sung nguồn. "
                    "Chọn giá tham khảo thấp nhất trong các phương tiện phù hợp. "
                    "Không gồm chiều về và trung chuyển đến/rời sân bay, ga, bến xe."}

def project_hue_costs(request, plan, dataset, cost):
    if not dataset.get("demoCostPolicy") or plan.get("destinationId") != "H":
        return None
    count = request["travelers"]["count"]
    nights = max(0, request["durationDays"] - 1)
    hotel_id = plan.get("hotelId")

    hotels = [
        h for h in dataset.get("hotels", [])
        if h.get("destinationId") == plan["destinationId"]
        and (
            h.get("id") == hotel_id
            if "hotelId" in plan
            else h.get("demoDefault")
        )
        and h.get("pricePerRoomNightVnd") is not None
        and (
            "hotelId" not in plan
            or (
                h.get("priceStatus") == "ESTIMATED"
                and h.get("currency") == "VND"
            )
        )
        and isinstance(h.get("capacityAdults"), int)
        and h["capacityAdults"] > 0
    ]
    items, uncovered = [], list(cost.get("missing_costs", []))
    breakdown = cost.get("breakdown", {})
    hotel = hotels[0] if len(hotels) == 1 else None
    if breakdown.get("accommodation") is None:
        if hotel is not None and (nights > 0 or "hotelId" not in plan):
            rooms = (count + hotel["capacityAdults"] - 1) // hotel["capacityAdults"]
            items.append({"category": "accommodation", "name": hotel["name"] + " — " + hotel["roomType"],
                          "amountVnd": rooms * nights * hotel["pricePerRoomNightVnd"],
                          **({"hotelId": hotel["id"]} if "id" in hotel else {}), "rooms": rooms, "nights": nights, "unitPriceVnd": hotel["pricePerRoomNightVnd"],
                          "sourceUrl": hotel["sourceUrl"], "status": "ESTIMATED",
                          "note": hotel["note"]})
            uncovered = [x for x in uncovered if x != "accommodation"]
    dining = {p["id"]: p for p in dataset.get("dining", [])}
    meal_ranges = {
        estimate["activityId"]: estimate
        for estimate in cost.get("estimatedRanges", [])
        if estimate["category"] == "dining"
        and estimate["originalScope"] == "perPerson"
        and estimate["maxVnd"] is not None
    }
    for day in plan["days"]:
        for activity in day["activities"]:
            if activity["type"] != "dining":
                continue
            # Only replace the missing activity, never count known spend twice.
            if activity["activityId"] not in uncovered:
                continue
            place = dining.get(activity["placeId"], {})
            estimate = meal_ranges.get(activity["activityId"])
            if estimate is not None:
                minimum, maximum = estimate["minVnd"], estimate["maxVnd"]
                midpoint = minimum + (maximum - minimum) / 2
                details = {"amountVnd": midpoint, "perPersonVnd": midpoint / count,
                           "minVnd": minimum, "maxVnd": maximum, "sourceUrl": estimate["source"],
                           "checkedOn": estimate.get("checkedOn"), "note": estimate.get("note")}
            else:
                amount = place.get("avgPricePerPersonVnd")
                if amount is None or place.get("priceStatus") != "ESTIMATED":
                    continue
                evidence = place.get("diningEstimateEvidence", {})
                details = {"amountVnd": amount * count, "perPersonVnd": amount,
                           "sourceUrl": evidence.get("sourceUrl"), "note": evidence.get("basis")}
            items.append({"category": "dining", "activityId": activity["activityId"],
                          "name": place["name"], "travelers": count, "status": "ESTIMATED",
                          **details})
            uncovered.remove(activity["activityId"])
    known = cost.get("known_total")
    if "transport" in uncovered and breakdown.get("transport") is None:
        transport = _transport_estimate(request, plan, dataset)
        if transport:
            items.append(transport)
            uncovered.remove("transport")
    subtotal = known + sum(i["amountVnd"] for i in items) if known is not None else None
    subtotal_range = None
    if known is not None and any(i.get("minVnd") != i.get("maxVnd") for i in items):
        subtotal_range = {
            "min": known + sum(i.get("minVnd", i["amountVnd"]) for i in items),
            "max": known + sum(i.get("maxVnd", i["amountVnd"]) for i in items),
        }
    return {"status": "ESTIMATED", "currency": "VND", "items": items,
            "subtotalVnd": subtotal, "totalVnd": subtotal if not uncovered else None,
            "subtotalRangeVnd": subtotal_range,
            "totalRangeVnd": subtotal_range if not uncovered else None,
            "uncovered": uncovered,
            "assumptions": ["Dining ranges use the recorded portion assumptions for each place. The midpoint is a planning estimate.",
                            "Only meals scheduled in this plan are counted; a snack may not be a full meal.",
                            "Hotel nights = durationDays - 1; travelers share rooms as adults up to published capacity.",
                            "Hotel from-price is not a dated booking; taxes, surcharges and availability remain unconfirmed.",
                            "MVP transport fares are fixed for all dates, adult per-person, one-way, service fees included.",
                            "The lowest matching reference fare is used; no return fare or terminal transfer is added.",
                            "Transport sources are pending; feasibility and verified totals are unchanged."]}
