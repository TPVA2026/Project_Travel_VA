"""M4-11: a Huế demo where at least two candidates are FEASIBLE and ranked.

The plans use only places with a known price, parseable opening hours and a leg
in the travel matrix. The real dataset still lacks two pieces of evidence, so the
fixture supplies them as clearly labelled test evidence (never written to data/):
- transport/accommodation as trusted server quotes (supplemental_costs_by_plan);
- dining prices and opening windows for three restaurants.
test_real_dataset_blocks_feasible pins exactly what the real data is missing.
"""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from app.services import planning_service
from app.services.data_service import load_dataset

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "hue_feasible_ranking.json").read_text(encoding="utf-8"))


@pytest.fixture
def real_dataset():
    return load_dataset(request=FIXTURE["request"])


@pytest.fixture
def evidence_dataset(real_dataset, monkeypatch):
    dataset = deepcopy(real_dataset)
    verified = set(FIXTURE["testEvidence"]["verifiedDiningIds"])
    for place in dataset["dining"]:
        if place["id"] in verified:
            place.update(avgPricePerPersonVnd=max(50000, place.get("avgPricePerPersonVnd") or 0), priceStatus="VERIFIED", unverifiedFields=[], source="test-evidence")
            place["openingHoursEvidence"] = {
                "status": "VERIFIED",
                "sourceUrl": "https://example.test/synthetic-opening-hours",
                "method": "synthetic_test_evidence",
            }
            place["unverifiedFields"] = [
                field for field in place.get("unverifiedFields", [])
                if field != "openingHours"
            ]
    # M2 has not normalized the approximate hours of Thien Mu Pagoda yet.
    # Supply a synthetic parseable time window only inside this M4-11 fixture.
    # Never promote approximate real dataset hours to verified production data.
    for place in dataset["attractions"]:
        if place["id"] == "ATTR_H_09":
            place["openingHours"] = "07:00 - 17:30"
            place["openingHoursEvidence"] = {
                "status": "VERIFIED",
                "sourceUrl": "https://example.test/synthetic-opening-hours",
                "method": "synthetic_test_evidence",
            }
            place["unverifiedFields"] = [
                field for field in place.get("unverifiedFields", [])
                if field != "openingHours"
            ]
    monkeypatch.setattr(planning_service, "_load_planning_dataset", lambda request: dataset)
    return dataset


def _rank():
    return planning_service.rank_candidate_plans(
        deepcopy(FIXTURE["request"]), deepcopy(FIXTURE["plans"]),
        supplemental_costs_by_plan=deepcopy(FIXTURE["testEvidence"]["supplementalCostsByPlan"]))


def test_at_least_two_feasible_plans_are_scored_and_ranked(evidence_dataset):
    result = _rank()
    ranked = result["ranked"]
    assert len(ranked) >= 2
    assert [item["planId"] for item in ranked] == FIXTURE["expected"]["rankedOrder"]
    assert result["unscored"] == [] and result["excluded"] == []
    for item in ranked:
        assert item["scoringStatus"] == "SCORED"
        assert 0 <= item["score"] <= 1
        for key in ("C", "P_current"):
            assert item["components"][key] is not None
        assert "T" not in item["components"]
    scores = [item["score"] for item in ranked]
    assert scores == sorted(scores, reverse=True)


def test_ranking_order_is_explained_by_cost(evidence_dataset):
    """Same preference match, so with S = 0.6P + 0.4C (TPVA-93) the order comes from C only.

    Travel minutes are still reported (estimated) but no longer change the order:
    A travels least yet ranks last because it leaves the least budget.
    """
    by_id = {item["planId"]: item for item in _rank()["ranked"]}
    a, b, c = by_id["A"], by_id["B"], by_id["C"]
    assert a["components"]["P_current"] == b["components"]["P_current"] == c["components"]["P_current"]
    assert b["components"]["C"] > c["components"]["C"] > a["components"]["C"]
    assert a["travelMinutes"] < b["travelMinutes"] < c["travelMinutes"]
    assert all(item["travelEstimated"] for item in (a, b, c))


def test_every_ranked_plan_is_feasible_on_its_own(evidence_dataset):
    request = FIXTURE["request"]
    costs = FIXTURE["testEvidence"]["supplementalCostsByPlan"]
    for plan in FIXTURE["plans"]:
        evaluation = planning_service._evaluate_candidate(
            deepcopy(request), deepcopy(plan), evidence_dataset, costs[plan["planId"]])
        assert evaluation["status"] == "FEASIBLE", evaluation["reasons"]


def test_real_dataset_blocks_feasible(real_dataset, monkeypatch):
    """Without the synthetic test evidence no candidate is FEASIBLE.

    The real dataset still has approximate, unparseable hours for ATTR_H_09,
    and the three-day candidates have no hotel, so both opening hours and
    accommodation costs can be unresolved.
    """
    monkeypatch.setattr(planning_service, "_load_planning_dataset", lambda request: real_dataset)
    result = planning_service.rank_candidate_plans(deepcopy(FIXTURE["request"]), deepcopy(FIXTURE["plans"]))
    assert result["ranked"] == []
    for plan in FIXTURE["plans"]:
        evaluation = planning_service._evaluate_candidate(
            deepcopy(FIXTURE["request"]), deepcopy(plan), real_dataset)
        assert evaluation["status"] == "UNVERIFIED"
        assert "BUDGET" in {check["code"] for check in evaluation["reasons"]}
        missing = evaluation["components"]["cost"]["missing_costs"]
        assert missing == ["accommodation"]
        assert evaluation["components"]["cost"]["estimated"] is False
