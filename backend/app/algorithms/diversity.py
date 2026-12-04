"""M4-4: đo độ khác biệt giữa các CandidatePlan bằng hệ số Jaccard.

Mỗi plan được biểu diễn bằng tập placeId của mọi hoạt động trong mọi ngày.
J(A, B) = |A ∩ B| / |A ∪ B|, thuộc 0–1; 1 là cùng tập địa điểm.
Cặp có J >= ngưỡng (mặc định 0,6) bị đánh dấu TOO_SIMILAR để M3 sinh lại
hoặc loại bớt. Mỗi plan kèm danh sách địa điểm chỉ plan đó có, để UI cho
thấy các plan khác nhau ở đâu. Không gọi AI, không sửa đầu vào.
"""

from itertools import combinations

TOO_SIMILAR_THRESHOLD = 0.6


def plan_place_ids(plan):
    """placeId theo thứ tự xuất hiện đầu tiên, bỏ trùng."""
    ordered = {}
    for day in plan.get("days") or []:
        for activity in (day or {}).get("activities") or []:
            place_id = (activity or {}).get("placeId")
            if isinstance(place_id, str) and place_id:
                ordered.setdefault(place_id, None)
    return list(ordered)


def jaccard(first, second):
    """Hệ số Jaccard của hai tập; hai tập rỗng coi như giống hệt (1.0)."""
    first, second = set(first), set(second)
    union = first | second
    if not union:
        return 1.0
    return len(first & second) / len(union)


def compare_plans(plans, threshold=TOO_SIMILAR_THRESHOLD):
    """So từng cặp plan; trả pairs, kết quả theo plan và cờ tooSimilar.

    pairs: [{planIds, jaccard, status: TOO_SIMILAR|DISTINCT, sharedPlaceIds}]
    plans: {planId: {placeIds, uniquePlaceIds, tooSimilarTo}}
    """
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 < threshold <= 1:
        raise ValueError("threshold must be a number in (0, 1]")
    if not isinstance(plans, list) or any(not isinstance(plan, dict) for plan in plans):
        raise ValueError("plans must be a list of CandidatePlan dictionaries")
    ids = [plan.get("planId") for plan in plans]
    if any(not isinstance(plan_id, str) or not plan_id for plan_id in ids) or len(set(ids)) != len(ids):
        raise ValueError("each plan needs a unique nonempty planId")

    places = {plan["planId"]: plan_place_ids(plan) for plan in plans}
    per_plan = {}
    for plan_id, own in places.items():
        others = set().union(*(set(p) for other, p in places.items() if other != plan_id))
        per_plan[plan_id] = {
            "placeIds": own,
            "uniquePlaceIds": [place for place in own if place not in others],
            "tooSimilarTo": [],
        }

    pairs = []
    for first, second in combinations(ids, 2):
        score = jaccard(places[first], places[second])
        similar = score >= threshold
        pairs.append({
            "planIds": [first, second],
            "jaccard": round(score, 4),
            "status": "TOO_SIMILAR" if similar else "DISTINCT",
            "sharedPlaceIds": [place for place in places[first] if place in set(places[second])],
        })
        if similar:
            per_plan[first]["tooSimilarTo"].append(second)
            per_plan[second]["tooSimilarTo"].append(first)

    return {
        "threshold": threshold,
        "tooSimilar": any(pair["status"] == "TOO_SIMILAR" for pair in pairs),
        "pairs": pairs,
        "plans": per_plan,
    }


def too_similar_to_any(plan, previous_plans, threshold=TOO_SIMILAR_THRESHOLD):
    """True nếu plan quá giống một plan trước; dùng cho M3 khi quyết định sinh lại."""
    own = plan_place_ids(plan)
    return any(jaccard(own, plan_place_ids(other)) >= threshold for other in previous_plans)
