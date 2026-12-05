"""M4-4: Jaccard similarity between candidate plans."""

import pytest

from app.algorithms.diversity import (
    TOO_SIMILAR_THRESHOLD, compare_plans, jaccard, plan_place_ids, too_similar_to_any,
)


def make_plan(plan_id, *days):
    return {"planId": plan_id, "days": [
        {"activities": [{"placeId": place} for place in day]} for day in days
    ]}


def test_place_ids_keep_first_order_without_duplicates():
    plan = make_plan("p", ["a", "b"], ["b", "c", "a"])
    assert plan_place_ids(plan) == ["a", "b", "c"]


@pytest.mark.parametrize("first, second, expected", [
    ({"a", "b"}, {"a", "b"}, 1.0),
    ({"a", "b"}, {"c", "d"}, 0.0),
    ({"a", "b", "c"}, {"b", "c", "d"}, 0.5),
    (set(), set(), 1.0),
    ({"a"}, set(), 0.0),
])
def test_jaccard(first, second, expected):
    assert jaccard(first, second) == expected


def test_pairs_above_threshold_are_too_similar():
    plans = [
        make_plan("p1", ["a", "b", "c", "d"]),
        make_plan("p2", ["a", "b", "c", "e"]),   # J = 3/5 = 0.6 -> too similar
        make_plan("p3", ["x", "y", "a"]),
    ]

    result = compare_plans(plans)

    assert TOO_SIMILAR_THRESHOLD == 0.6
    assert result["tooSimilar"] is True
    pairs = {tuple(pair["planIds"]): pair for pair in result["pairs"]}
    assert pairs[("p1", "p2")] == {"planIds": ["p1", "p2"], "jaccard": 0.6,
                                   "status": "TOO_SIMILAR", "sharedPlaceIds": ["a", "b", "c"]}
    assert pairs[("p1", "p3")]["status"] == "DISTINCT"
    assert result["plans"]["p1"]["tooSimilarTo"] == ["p2"]
    assert result["plans"]["p3"]["tooSimilarTo"] == []


def test_unique_places_show_what_only_each_plan_has():
    plans = [make_plan("p1", ["a", "b"]), make_plan("p2", ["b", "c"]), make_plan("p3", ["c", "d"])]

    result = compare_plans(plans)

    assert result["plans"]["p1"]["uniquePlaceIds"] == ["a"]
    assert result["plans"]["p2"]["uniquePlaceIds"] == []
    assert result["plans"]["p3"]["uniquePlaceIds"] == ["d"]
    assert result["tooSimilar"] is False


def test_single_plan_has_no_pairs():
    result = compare_plans([make_plan("p1", ["a"])])
    assert result["pairs"] == [] and result["tooSimilar"] is False
    assert result["plans"]["p1"]["uniquePlaceIds"] == ["a"]


def test_custom_threshold_and_invalid_input():
    plans = [make_plan("p1", ["a", "b"]), make_plan("p2", ["a", "c"])]  # J = 1/3
    assert compare_plans(plans, threshold=0.3)["tooSimilar"] is True
    with pytest.raises(ValueError):
        compare_plans(plans, threshold=0)
    with pytest.raises(ValueError):
        compare_plans([make_plan("p1", ["a"]), make_plan("p1", ["b"])])


def test_too_similar_to_any_for_regeneration():
    previous = [make_plan("p1", ["a", "b", "c"])]
    assert too_similar_to_any(make_plan("p2", ["a", "b", "c", "d"]), previous)
    assert not too_similar_to_any(make_plan("p3", ["a", "x", "y"]), previous)
    assert not too_similar_to_any(make_plan("p4", ["a"]), [])


def test_rank_endpoint_reports_diversity():
    from copy import deepcopy

    from fastapi.testclient import TestClient

    from app.main import app
    from scripts.run_acceptance_scenarios import load_scenarios

    scenario = next(s for s in load_scenarios() if s["id"] == "S04_valid_3day_rank")
    body = deepcopy(scenario["body"])
    twin = deepcopy(body["plans"][0])
    twin["planId"] = body["plans"][0]["planId"] + "-twin"
    body["plans"].append(twin)

    response = TestClient(app).post(scenario["endpoint"], json=body)

    assert response.status_code == 200
    diversity = response.json()["diversity"]
    assert diversity["tooSimilar"] is True
    assert diversity["pairs"][0]["jaccard"] == 1.0
