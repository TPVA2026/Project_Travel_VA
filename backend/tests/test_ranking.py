"""Ranking formulas, revalidation compatibility and HTTP integration."""

from copy import deepcopy
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.planning_service import rank_candidate_plans

from app.algorithms.ranking import (
    build_history_profile, calculate_cost_score, calculate_personalized_preference,
    calculate_preference_score, calculate_total_score,
    _travel_minutes, rank_candidates,
)

@pytest.mark.parametrize("count, alpha", [(0, 0), (1, 0.1), (2, 0.1), (3, 0.2), (8, 0.2)])
def test_history_alpha_boundaries(count, alpha):
    """Số lịch dùng được, không phải số hoạt động, quyết định alpha."""
    history = [{"planId": f"old-{index}", "interestTags": ["culture"]} for index in range(count)]
    assert build_history_profile(history)["alpha"] == alpha


def test_duplicate_or_unusable_history_does_not_inflate_alpha():
    """Một lịch lặp ba lần không được tính như ba lịch đã chọn."""
    record = {"planId": "old", "interestTags": ["culture", "culture"]}
    history = [record, record, record, {"planId": "no-tags"}]
    assert build_history_profile(history) == {
        "usablePlanCount": 1, "alpha": 0.1, "weights": {"culture": 1},
    }


def test_current_preferences_and_total_formula():
    """Kiểm tra bằng phép tính tay, điểm nội bộ 0–1."""
    interests = [{"type": "culture", "priority": 1}, {"type": "nature", "priority": 4}]
    current = calculate_preference_score(interests, ["culture"])
    assert current == 0.8
    personal = calculate_personalized_preference(current, 0.3, 0.2)
    assert personal == pytest.approx(0.7)
    # TPVA-93: S = 0.6 * 0.7 + 0.4 * 0.5 = 0.62.
    assert calculate_total_score(personal, 0.5) == pytest.approx(0.62)


def test_history_has_at_most_twelve_percent_total_weight():
    """Lịch sử tối đa đóng góp 0.6 * 0.2 = 0.12 vào S."""
    personal = calculate_personalized_preference(0, 1, 0.2)
    assert calculate_total_score(personal, 0) == pytest.approx(0.12)


def test_total_score_has_no_travel_component():
    """TPVA-93: S chỉ gồm P và C; thiếu một trong hai thì không có điểm."""
    assert calculate_total_score(1, 1) == pytest.approx(1)
    assert calculate_total_score(0, 1) == pytest.approx(0.4)
    assert calculate_total_score(None, 1) is None
    assert calculate_total_score(1, None) is None


@pytest.mark.parametrize("cost, budget, expected", [
    (0, 100, 1), (20, 100, 0.8), (100, 100, 0),
    (150, 100, 0), (None, 100, None), (0, 0, None),
])
def test_cost_formula_and_missing_values(cost, budget, expected):
    """Chi phí thiếu hoặc ngân sách 0 không được tự suy thành điểm 0/1."""
    assert calculate_cost_score(cost, budget) == expected


def test_ranker_never_accepts_a_client_feasible_flag(m4_case):
    """Schema CandidatePlan từ chối cờ trạng thái do client/AI tự thêm."""
    request, plan, dataset, costs = m4_case
    plan["status"] = "FEASIBLE"
    result = rank_candidates(request, [plan], dataset, {"p1": costs})
    assert result["ranked"] == []
    assert result["excluded"][0]["status"] == "UNVERIFIED"


def _rank_case(m4_case):
    request, plan, dataset, supplemental = deepcopy(m4_case)
    request["preferences"] = {"interests": [{"type": "nature", "priority": 1}]}
    dataset["attractions"][0].update(
        destinationId="HUE", interestTags=["nature"], source="verified fixture"
    )
    dataset["dining"][0].update(destinationId="HUE", source="verified fixture")
    return request, plan, dataset, {plan["planId"]: supplemental}


def test_rank_candidates_scores_complete_verified_data(m4_case):
    request, plan, dataset, supplemental = _rank_case(m4_case)
    before = deepcopy((request, plan, dataset, supplemental))
    result = rank_candidates(
        request, [plan], dataset=dataset, supplemental_costs_by_plan=supplemental
    )
    assert [item["planId"] for item in result["ranked"]] == ["p1"]
    assert result["ranked"][0]["scoringStatus"] == "SCORED"
    assert result["unscored"] == []
    assert (request, plan, dataset, supplemental) == before


def test_rank_candidates_keeps_missing_components_unscored(m4_case):
    request, plan, dataset, supplemental = _rank_case(m4_case)
    dataset["attractions"][0].pop("interestTags")
    result = rank_candidates(
        request, [plan], dataset=dataset, supplemental_costs_by_plan=supplemental
    )
    assert result["ranked"] == []
    assert result["unscored"][0]["scoringStatus"] == "UNVERIFIED"
    assert "P_current" in result["unscored"][0]["missingComponents"]


@pytest.mark.parametrize("tags, expected", [
    (["nature", "history"], 1),  # The unsupported tag does not discard the valid one.
    (["culture", "food"], 0),  # Known tags that do not match: scored, P = 0.
    ([], 0),
    (["food", "history"], None),  # Only unsupported tags: still missing data.
])
def test_unsupported_tags_are_ignored(m4_case, tags, expected):
    request, plan, dataset, supplemental = _rank_case(m4_case)
    dataset["attractions"][0]["interestTags"] = tags
    result = rank_candidates(
        request, [plan], dataset=dataset, supplemental_costs_by_plan=supplemental
    )
    scored = result["unscored"] if expected is None else result["ranked"]
    assert [item["components"]["P_current"] for item in scored] == [expected]


def test_rank_candidates_excludes_infeasible_plan(m4_case):
    request, plan, dataset, supplemental = _rank_case(m4_case)
    request["budget"]["amount"] = 1
    result = rank_candidates(
        request, [plan], dataset=dataset, supplemental_costs_by_plan=supplemental
    )
    assert result["ranked"] == [] and result["unscored"] == []
    assert result["excluded"][0]["status"] == "INFEASIBLE"


def test_service_rejects_client_status_and_score(monkeypatch, m4_case):
    request, plan, dataset, _ = _rank_case(m4_case)
    monkeypatch.setattr("app.services.planning_service.load_dataset", lambda **kwargs: dataset)
    untrusted = deepcopy(plan)
    untrusted.update(status="FEASIBLE", score=100)
    try:
        rank_candidate_plans(request, [untrusted])
    except Exception as exc:
        assert getattr(exc, "code", None) == "INVALID_PLAN"
    else:
        raise AssertionError("client status/score must fail the CandidatePlan schema")


def test_rank_api_re_evaluates_and_separates_unverified(monkeypatch, m4_case):
    request, plan, dataset, _ = _rank_case(m4_case)
    monkeypatch.setattr("app.services.planning_service.load_dataset", lambda **kwargs: dataset)
    response = TestClient(app).post(
        "/itineraries/rank", json={"request": request, "plans": [plan]}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ranked"] == [] and body["unscored"] == []
    assert body["excluded"][0]["status"] == "UNVERIFIED"
    assert body["limit"] == 3


def test_rank_api_rejects_empty_candidates(m4_case):
    request, _, _, _ = _rank_case(m4_case)
    response = TestClient(app).post(
        "/itineraries/rank", json={"request": request, "plans": []}
    )
    assert response.status_code == 422


def test_rank_api_rejects_candidate_schema(monkeypatch, m4_case):
    request, plan, dataset, _ = _rank_case(m4_case)
    monkeypatch.setattr("app.services.planning_service.load_dataset", lambda **kwargs: dataset)
    plan["score"] = 1
    response = TestClient(app).post(
        "/itineraries/rank", json={"request": request, "plans": [plan]}
    )
    assert response.status_code == 422
    assert response.json()["error"] == "INVALID_PLAN"


def test_rank_api_rejects_unknown_place(monkeypatch, m4_case):
    request, plan, dataset, _ = _rank_case(m4_case)
    monkeypatch.setattr("app.services.planning_service.load_dataset", lambda **kwargs: dataset)
    plan["days"][0]["activities"][0]["placeId"] = "unknown"
    response = TestClient(app).post(
        "/itineraries/rank", json={"request": request, "plans": [plan]}
    )
    assert response.status_code == 422
    assert response.json()["error"] == "INVALID_PLAN"


def test_rank_api_excludes_infeasible_candidate(monkeypatch, m4_case):
    request, plan, dataset, _ = _rank_case(m4_case)
    request["budget"]["amount"] = 1
    monkeypatch.setattr("app.services.planning_service.load_dataset", lambda **kwargs: dataset)
    response = TestClient(app).post(
        "/itineraries/rank", json={"request": request, "plans": [plan]}
    )
    assert response.status_code == 200
    assert response.json()["excluded"][0]["status"] == "INFEASIBLE"


def test_rank_candidates_preserves_tie_order(m4_case):
    request, plan, dataset, supplemental = _rank_case(m4_case)
    plans, costs = [], {}
    for index in range(4):
        candidate = deepcopy(plan)
        candidate["planId"] = f"p{index}"
        plans.append(candidate)
        costs[candidate["planId"]] = supplemental["p1"]
    result = rank_candidates(
        request, plans, dataset=dataset, supplemental_costs_by_plan=costs
    )
    assert [item["planId"] for item in result["ranked"]] == ["p0", "p1", "p2", "p3"]
    assert len({item["score"] for item in result["ranked"]}) == 1


def test_rank_service_limits_ranked_only_to_three(monkeypatch, m4_case):
    request, plan, dataset, _ = _rank_case(m4_case)
    plans = []
    for index in range(5):
        candidate = deepcopy(plan)
        candidate["planId"] = f"p{index}"
        plans.append(candidate)
    monkeypatch.setattr("app.services.planning_service.load_dataset", lambda **kwargs: dataset)

    def fake_rank(_request, candidates, dataset=None, **_kwargs):
        return {
            "ranked": [{"planId": item["planId"], "score": 1} for item in candidates],
            "unscored": [{"planId": "kept-unscored"}],
            "excluded": [{"planId": "kept-excluded"}],
        }

    monkeypatch.setattr("app.services.planning_service.rank_candidates", fake_rank)
    result = rank_candidate_plans(request, plans)
    assert [item["planId"] for item in result["ranked"]] == ["p0", "p1", "p2"]
    assert result["totalRanked"] == 5
    assert result["unscored"] == [{"planId": "kept-unscored"}]
    assert result["excluded"] == [{"planId": "kept-excluded"}]


def test_rank_api_maps_dataset_error(monkeypatch, m4_case):
    request, plan, _, _ = _rank_case(m4_case)
    monkeypatch.setattr(
        "app.services.planning_service.load_dataset",
        lambda: (_ for _ in ()).throw(OSError("private path")),
    )
    response = TestClient(app).post(
        "/itineraries/rank", json={"request": request, "plans": [plan]}
    )
    assert response.status_code == 500
    assert response.json()["error"] == "DATASET_ERROR"
    assert "private path" not in response.text


def test_rank_api_hides_internal_error(monkeypatch, m4_case):
    request, plan, _, _ = _rank_case(m4_case)
    monkeypatch.setattr(
        "app.api.itineraries.rank_candidate_plans",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("secret")),
    )
    response = TestClient(app).post(
        "/itineraries/rank", json={"request": request, "plans": [plan]}
    )
    assert response.status_code == 500
    assert response.json() == {"error": "INTERNAL"}


def test_rank_reports_verified_travel_minutes(m4_case):
    """M4-6: verified legs give travelMinutes and travelEstimated False."""
    request, plan, dataset, supplemental = _rank_case(m4_case)
    result = rank_candidates(request, [plan], dataset=dataset, supplemental_costs_by_plan=supplemental)
    item = result["ranked"][0]
    assert item["travelMinutes"] == 20
    assert item["travelEstimated"] is False


def test_rank_scores_plans_whose_travel_is_only_estimated(m4_case):
    """Estimated travel minutes are reported but do not enter S (TPVA-93)."""
    request, plan, dataset, supplemental = _rank_case(m4_case)
    dataset["travel_matrix"][0]["verificationStatus"] = "estimated"
    result = rank_candidates(request, [plan], dataset=dataset, supplemental_costs_by_plan=supplemental)
    assert result["unscored"] == [] and result["excluded"] == []
    item = result["ranked"][0]
    assert item["scoringStatus"] == "SCORED"
    assert "T" not in item["components"]
    assert item["travelMinutes"] == 20
    assert item["travelEstimated"] is True


def test_missing_travel_minutes_do_not_block_scoring(m4_case):
    """TPVA-93: plan FEASIBLE thiếu phút di chuyển vẫn được chấm, không vào unscored vì T."""
    request, plan, dataset, supplemental = _rank_case(m4_case)
    evaluation = {"planId": "p1", "status": "FEASIBLE",
                  "components": {"cost": {"total_cost": 400, "budget": 500},
                                 "travel": {"dailyTotals": [{"durationMin": None}]}}}
    result = rank_candidates(request, [plan], dataset=dataset,
                             supplemental_costs_by_plan=supplemental,
                             evaluations_by_plan_id={"p1": evaluation})
    assert result["unscored"] == []
    item = result["ranked"][0]
    assert item["travelMinutes"] is None
    assert item["score"] == pytest.approx(0.6 * 1 + 0.4 * 0.2)


def test_trip_time_limit_on_estimated_minutes_is_flagged(m4_case):
    request, plan, dataset, supplemental = _rank_case(m4_case)
    dataset["travel_matrix"][0]["verificationStatus"] = "estimated"
    result = rank_candidates(request, [plan], dataset=dataset, supplemental_costs_by_plan=supplemental,
                             trip_time_limit_minutes=10)
    reason = result["excluded"][0]["reasons"][0]
    assert reason["code"] == "TRIP_TIME_LIMIT"
    assert reason["estimated"] is True


@pytest.mark.parametrize("days, expected", [
    ([{"durationMin": 20, "estimated": False}, {"durationMin": 15, "estimated": True}], (35, True)),
    ([{"durationMin": 20, "estimated": False}], (20, False)),
    ([{"durationMin": 20, "estimated": True}, {"durationMin": None, "estimated": True}], (None, False)),
    ([], (None, False)),
])
def test_travel_minutes_sums_estimated_days(days, expected):
    evaluation = {"components": {"travel": {"dailyTotals": days}}}
    assert _travel_minutes(evaluation) == expected
