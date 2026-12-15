"""TPVA-23: kiểm tra ngân sách, không quyết định khả thi của toàn lịch trình.

validate_cost_budget: dùng các nhóm chi phí đã quy đổi về tổng tiền cả chuyến.
evaluate_candidate_costs: chuyển TravelRequest/CandidatePlan sang các nhóm đó.
"""

from math import isfinite

from app.algorithms.cost_estimates import (MINIMUM_ESTIMATE_REASONS, estimated_accommodation,
                                           estimated_place_cost, estimated_transport,
                                           minimum_estimate)
from app.algorithms.cost_range import item_range, trip_range
from app.services.ai.planning_price import planning_price



REQUIRED_COSTS = ("transport", "accommodation", "dining", "activities")


def _amount(value):
    """Đổi số/chuỗi số thành float; trả None nếu thiếu hoặc không hợp lệ.

    None nghĩa là chưa biết, khác với 0 (đã xác nhận miễn phí).
    Tên bắt đầu bằng _ thể hiện đây là hàm hỗ trợ nội bộ của module.
    """
    # bool là lớp con của int trong Python, nên phải loại trước khi đổi số.
    if isinstance(value, bool) or value is None:
        return None
    if not isinstance(value, (int, float, str)):
        return None
    # try/except bắt lỗi chuyển kiểu để dữ liệu sai không làm chương trình dừng.
    try:
        amount = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    # Biểu thức điều kiện: trả amount nếu điều kiện đúng, ngược lại trả None.
    return amount if isfinite(amount) and amount >= 0 else None



def validate_cost_budget(request: dict, plan: dict) -> dict:
    """Tính chi phí cả chuyến và so với ngân sách dạng số.
    """
    request = request if isinstance(request, dict) else {}
    plan = plan if isinstance(plan, dict) else {}
    # dict.get(key) trả None khi không có key, thay vì phát sinh KeyError.
    budget = _amount(request.get("budget"))
    costs = plan.get("costs")
    costs = costs if isinstance(costs, dict) else {}

    known_total = 0.0
    breakdown = {}
    missing_costs = []

    # for duyệt từng nhóm; list [] lưu khoản thiếu, dict {} lưu kết quả theo tên.
    for category in REQUIRED_COSTS:
        value = costs.get(category)
        if isinstance(value, list):
            category_total = 0.0
            complete = True
            # enumerate cung cấp cả vị trí (bắt đầu từ 0) và phần tử trong list.
            for index, item in enumerate(value):
                if not isinstance(item, dict):
                    # append thêm phần tử; f-string chèn giá trị biến vào chuỗi.
                    missing_costs.append(f"{category}[{index}]")
                    complete = False
                    continue
                amount = _amount(item.get("amount"))
                if amount is None:
                    name = item.get("name")
                    missing_costs.append(name if isinstance(name, str) and name else f"{category}[{index}]")
                    complete = False
                else:
                    category_total += amount  # Tương đương category_total = category_total + amount.
            breakdown[category] = category_total if complete else None
            known_total += category_total
        else:
            amount = _amount(value)
            breakdown[category] = amount
            if amount is None:
                missing_costs.append(category)
            else:
                known_total += amount

    # Các số đầu vào hữu hạn vẫn có thể tràn float khi cộng quá lớn.
    if not isfinite(known_total):
        return {
            "status": "UNVERIFIED", "budget": budget, "known_total": None,
            "total_cost": None, "remaining_budget": None,
            "breakdown": {key: value if value is None or isfinite(value) else None
                          for key, value in breakdown.items()},
            "missing_costs": missing_costs,
            "reasons": ["Cost total exceeds the supported numeric range."],
        }

    if budget is not None and known_total > budget:
        status = "INFEASIBLE"
        reasons = ["Known costs exceed budget."]
    elif budget is None or missing_costs:
        status = "UNVERIFIED"
        reasons = []
        if budget is None:
            reasons.append("Budget is missing or invalid.")
        if missing_costs:
            reasons.append("Required costs are missing or invalid: " + ", ".join(missing_costs))
    else:
        status = "FEASIBLE"
        reasons = []

    total_cost = known_total if not missing_costs else None
    return {
        "status": status,
        "budget": budget,
        "known_total": known_total,
        "total_cost": total_cost,
        "remaining_budget": budget - total_cost if budget is not None and total_cost is not None else None,
        "breakdown": breakdown,
        "missing_costs": missing_costs,
        "reasons": reasons,
    }


def _verified_activity_cost(activity: dict, place: dict, travelers: int):
    """Representative dataset amount for the whole group (not a source quote)."""
    dining = activity.get("type") == "dining"
    price = planning_price(place, dining=dining)
    proposed = _amount(activity.get("estimatedCostVnd"))
    # M4 trusts the dataset, not an AI-declared status. A missing proposal
    # does not erase a known price; a conflicting proposal is rejected.
    if price is None or (proposed is not None and proposed != price):
        return None
    scope = place.get("priceScope")
    if scope is None and dining and "avgPricePerPersonVnd" in place:
        scope = "perPerson"  # legacy dining records already specify per person in field name
    if scope == "perPerson":
        return price * travelers
    if scope == "group":
        return price
    return None


def _dataset_group_price(place: dict, travelers: int, *, dining: bool = False):
    """Representative price converted to a group amount; unknown never means free."""
    price = planning_price(place, dining=dining)
    if price is None:
        return None
    scope = place.get("priceScope")
    if scope is None and dining and "avgPricePerPersonVnd" in place:
        scope = "perPerson"
    if scope == "perPerson":
        return price * travelers
    if scope == "group":
        return price
    return None


def evaluate_candidate_costs(request: dict, plan: dict, dataset: dict,
                             supplemental_costs: dict | None = None) -> dict:
    """Kiểm tra chi phí bằng schema chung TravelRequest và CandidatePlan.

    Pydantic kiểm tra cấu trúc; dữ liệu sai sẽ phát sinh ValidationError để
    bên gọi xử lý. Không gọi AI, không tự đọc file và không sửa đầu vào.
    supplemental_costs chứa transport/accommodation đã xác nhận cho cả nhóm,
    cả chuyến; có thể là số hoặc list {name, amount}. Bỏ qua các nhóm khác
    để không ghi đè giá hoạt động đã được kiểm chứng từ dataset.
    'dict | None' nghĩa là có thể truyền dictionary hoặc None; '= None'
    cho phép bỏ qua đối số này khi gọi hàm.
    """
    # Import trong hàm: validator độc lập phía trên không cần tải Pydantic.
    from app.schemas.candidate_plan import CandidatePlan
    from app.schemas.travel_request import TravelRequest

    travel_request = TravelRequest.model_validate(request)
    candidate = CandidatePlan.model_validate(plan).model_dump()
    travelers = travel_request.travelers.count
    budget = travel_request.budget.amount
    if travel_request.budget.scope == "perPerson":
        budget *= travelers  # Ngân sách theo người -> ngân sách cả nhóm.

    supplemental_costs = supplemental_costs or {}
    costs = {
        "transport": supplemental_costs.get("transport"),
        "accommodation": supplemental_costs.get("accommodation"),
        "dining": [],
        "activities": [],
    }
    if travel_request.duration_days == 1 and "hotelId" in candidate:
        if candidate["hotelId"] is None and costs["accommodation"] is None:
            costs["accommodation"] = 0

    # Bảng tra cứu dùng tuple (loại, id) làm key để không nhầm loại địa điểm.
    places = {}
    for collection, kind in (("attractions", "sightseeing"), ("dining", "dining")):
        for place in dataset.get(collection, []):
            if isinstance(place, dict) and isinstance(place.get("id"), str):
                places[(kind, place["id"])] = place

    # All numerical dataset prices use one representative-price contract.
    estimated_items = []
    estimates, evidence, range_inputs = [], [], []
    for day in candidate["days"]:
        for activity in day["activities"]:
            category = "dining" if activity["type"] == "dining" else "activities"
            place = places.get((activity["type"], activity["placeId"]), {})
            verified = _verified_activity_cost(activity, place, travelers)
            estimate = None  # no verified-versus-estimated fallback under unified policy
            if estimate is not None:
                estimated_items.append({"category": category, "name": place.get("nameEn") or place.get("name") or activity["placeId"],
                                        "referenceId": activity["placeId"], "activityId": activity["activityId"],
                                        "amountVnd": estimate[0], "basis": estimate[1],
                                        "source": place.get("sourceUrl") or place.get("source")})
            costs[category].append({
                "name": activity["activityId"],
                "amount": verified if estimate is None else estimate[0],
            })
            evidence.append({"activityId": activity["activityId"],
                             "category": category, "currency": "VND",
                             "scope": place.get("priceScope", "perPerson" if "avgPricePerPersonVnd" in place else None),
                             "source": place.get("source"),
                             "knownGroupAmountVnd": verified,
                             **({"estimatedGroupAmountVnd": estimate[0]} if estimate is not None else {})})
            range_input = {"name": activity["activityId"], "category": category,
                           "verified": verified,
                           "dataset_price": _dataset_group_price(place, travelers, dining=activity["type"] == "dining"),
                           "estimate": estimate[0] if estimate is not None else None}
            range_inputs.append(range_input)
            price_range = place.get("priceRangeVnd")
            if isinstance(price_range, dict):
                low, high = _amount(price_range.get("min")), _amount(price_range.get("max"))
                scope = price_range.get("scope", place.get("priceScope"))
                source = price_range.get("source", place.get("source"))
                if low is not None and (high is None or high >= low):
                    factor = travelers if scope == "perPerson" else 1
                    estimates.append({"activityId": activity["activityId"], "category": category,
                                      "minVnd": low * factor, "maxVnd": high * factor if high is not None else None,
                                      "scope": "group" if scope in ("perPerson", "group") else scope,
                                      "originalScope": scope, "source": source, "currency": "VND"})
                    if scope in ("perPerson", "group"):
                        range_input["price_range"] = (estimates[-1]["minVnd"], estimates[-1]["maxVnd"])

    # Không có hoạt động của một nhóm không chứng minh cả chuyến không tốn tiền.
    for category in ("dining", "activities"):
        if not costs[category]:
            costs[category] = None
    request_json = travel_request.model_dump(mode="json", by_alias=True)
    # Hotel and transport come from the dataset when no verified quote was supplied.
    verified_fixed = {category: costs[category] for category in ("transport", "accommodation")}
    priced_items, dataset_fixed_items = [], []
    for category, lookup in (("transport", estimated_transport), ("accommodation", estimated_accommodation)):
        if costs[category] is None:
            item = lookup(request_json, candidate, dataset)
            if item is not None:
                dataset_fixed_items.append(item)
                costs[category] = item["amountVnd"]
                if item.pop("estimated"):
                    estimated_items.append(item)
                else:
                    priced_items.append(item)
                    verified_fixed[category] = item["amountVnd"]
    result = validate_cost_budget({"budget": budget}, {"costs": costs})
    result["estimated"] = bool(estimated_items)  # non-price provisional estimates only
    result["estimatedItems"] = estimated_items
    result["pricedItems"] = priced_items
    # TPVA-95: say why the total is a lower bound; these items do not change status.
    reasons, uncounted = minimum_estimate(dataset_fixed_items)
    result["minimumEstimate"] = True
    result["minimumEstimateReasons"] = [{"code": code, "message": MINIMUM_ESTIMATE_REASONS[code]}
                                        for code in reasons]
    result["uncountedCosts"] = uncounted
    result["estimatedRanges"] = estimates
    result["costEvidence"] = evidence
    from app.services.hue_cost_projection import project_hue_costs
    projection = project_hue_costs(request_json, candidate, dataset, result)
    if projection is not None:
        result["projection"] = projection
    # Preserve hotel and fare intervals as well as attraction/meal intervals.
    fixed_ranges = {}
    for item in dataset_fixed_items:
        category = item.get("category")
        collection = "hotels" if category == "accommodation" else "transport"
        original = next(
            (row for row in dataset.get(collection, [])
             if row.get("id") == item.get("referenceId")), None
        )
        if original is None or not isinstance(original.get("priceRangeVnd"), dict):
            continue
        raw = original["priceRangeVnd"]
        low, high = _amount(raw.get("min")), _amount(raw.get("max"))
        if low is None or (high is not None and high < low):
            continue
        if category == "accommodation":
            multiplier = item.get("rooms", 0) * item.get("nights", 0)
        else:
            multiplier = item.get("travelers", 0) * (
                1 if original.get("tripType") == "roundTrip" else 2
            )
        fixed_ranges[category] = (
            low * multiplier,
            high * multiplier if high is not None else None,
        )
    result["costRange"] = _cost_range(
        verified_fixed, estimated_items, range_inputs, projection, fixed_ranges
    )
    ceiling = result["costRange"].get("max")
    result["budgetWarning"] = (
        "Giá ở mức cao nhất có thể vượt ngân sách."
        if ceiling is not None and ceiling > budget and result["status"] == "FEASIBLE"
        else None
    )
    return result


def _cost_range(verified_fixed, estimated_items, range_inputs, projection, fixed_ranges=None):
    """M4-7: {min, max} for the trip; free (0) and unknown (null) stay apart."""
    projected = {}
    fixed_ranges = fixed_ranges or {}
    for item in (projection or {}).get("items") or []:
        key = item.get("activityId") or item.get("category")
        projected[key] = item.get("amountVnd")
    fixed_estimates = {item["category"]: item["amountVnd"] for item in estimated_items
                       if "activityId" not in item}
    items = []
    for category in ("transport", "accommodation"):
        verified = _amount(verified_fixed.get(category)) if not isinstance(verified_fixed.get(category), list) else None
        estimate = fixed_estimates.get(category, projected.get(category))
        items.append({"name": category, "category": category, **item_range(
            verified=verified, price_range=fixed_ranges.get(category), estimate=estimate)})
    for entry in range_inputs:
        estimate = entry.get("estimate")
        items.append({"name": entry["name"], "category": entry["category"], **item_range(
            verified=entry["verified"], dataset_price=entry["dataset_price"],
            price_range=entry.get("price_range"),
            estimate=estimate if estimate is not None else projected.get(entry["name"]))})
    return trip_range(items)


def trusted_supplemental_costs(request, plan, dataset):
    """Resolve server quotes bound to this exact request and plan revision.

    Only transport/accommodation group totals in VND are accepted. Client/AI
    fields are not read. Legacy direct internal function arguments stay valid.
    """
    records = dataset.get("supplementalCostQuotes", [])
    if not isinstance(records, list):
        return {}
    matching = [row for row in records if isinstance(row, dict)
                and row.get("request") == request and row.get("plan") == plan]
    if len(matching) != 1:
        return {}
    result = {}
    quote_costs = matching[0].get("costs")
    if not isinstance(quote_costs, dict):
        return {}
    for category in ("transport", "accommodation"):
        record = quote_costs.get(category)
        if (isinstance(record, dict) and record.get("evidenceStatus") == "VERIFIED"
                and record.get("currency") == "VND" and record.get("scope") == "group"
                and isinstance(record.get("source"), str) and record["source"].strip()
                and "unverified" not in record["source"].casefold()):
            amount = _amount(record.get("amount"))
            if amount is not None:
                result[category] = amount
    return result
