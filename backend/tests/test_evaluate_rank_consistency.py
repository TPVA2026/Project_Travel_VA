"""TPVA-46: /itineraries/evaluate and /itineraries/rank share one evaluation flow.

Both endpoints go through `_prepare_evaluation_inputs` (request/schema/grounding,
one dataset snapshot) and `_evaluate_prepared_plans` (trusted costs -> M4). These
tests pin that contract over real M4 code with a synthetic dataset and no AI.
"""
from copy import deepcopy
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.candidate_plan import CandidatePlan
from app.services import planning_service as planning
from app.services.ai import itinerary_generator
from app.services.ai.freemodel_client import AIError
from app.services.input_service import validate_travel_request

client = TestClient(app)
EVALUATE = "/itineraries/evaluate"
RANK = "/itineraries/rank"
VERIFIED = {"evidenceStatus": "VERIFIED", "currency": "VND", "scope": "group",
            "source": "test fare sheet"}


@pytest.fixture
def case(m4_case, monkeypatch):
    request, plan, dataset, _ = m4_case
    request["preferences"] = {"destination": "HUE"}
    for place in dataset["attractions"] + dataset["dining"]:
        place["destinationId"] = "HUE"
    loader = Mock(return_value=dataset)
    monkeypatch.setattr(planning, "load_dataset", loader)
    monkeypatch.setattr(itinerary_generator, "request_text",
                        Mock(side_effect=AssertionError("No AI call is allowed")))
    return request, plan, dataset, loader


def add_trusted_quote(request, plan, dataset):
    """A server-side fare quote bound to this exact request and plan."""
    dataset.setdefault("supplementalCostQuotes", []).append({
        "request": validate_travel_request(request).model_dump(mode="json", by_alias=True),
        "plan": CandidatePlan.model_validate(plan).model_dump(mode="json"),
        "costs": {"transport": {**VERIFIED, "amount": 100},
                  "accommodation": {**VERIFIED, "amount": 0}},
    })


def before_opening(plan):
    """Visit before the attraction opens (07:00): a confirmed violation."""
    changed = deepcopy(plan)
    changed["planId"] = "p-early"
    changed["days"][0]["activities"][0].update(startTime="06:00", endTime="07:00")
    return changed


def without_travel_data(plan, dataset):
    """No matrix row for the leg: the leg length is unknown, not zero."""
    changed = deepcopy(plan)
    changed["planId"] = "p-no-route"
    changed["days"][0]["travelLegs"][0].update(durationMin=None, distanceKm=None)
    dataset["travel_matrix"] = []
    return changed


def rank_entry(ranking, plan_id):
    """(status, reasons) the ranking reports for one plan."""
    for item in ranking["ranked"] + ranking["unscored"]:
        if item["planId"] == plan_id:
            return "FEASIBLE", []
    for item in ranking["excluded"]:
        if item["planId"] == plan_id:
            return item["status"], item["reasons"]
    raise AssertionError(f"{plan_id} missing from ranking")


@pytest.mark.parametrize("scenario, expected", [
    ("feasible", "FEASIBLE"),
    ("missing_costs", "UNVERIFIED"),
    ("before_opening", "INFEASIBLE"),
    ("no_travel_data", "UNVERIFIED"),
])
def test_same_request_and_candidate_give_same_status_and_reasons(case, scenario, expected):
    request, plan, dataset, _ = case
    if scenario == "feasible":
        add_trusted_quote(request, plan, dataset)
    elif scenario == "before_opening":
        plan = before_opening(plan)
    elif scenario == "no_travel_data":
        plan = without_travel_data(plan, dataset)

    evaluated = client.post(EVALUATE, json={"request": request, "plan": plan})
    ranked = client.post(RANK, json={"request": request, "plans": [plan]})
    assert evaluated.status_code == ranked.status_code == 200
    evaluation = evaluated.json()
    assert evaluation["status"] == expected
    assert rank_entry(ranked.json(), plan["planId"]) == (evaluation["status"], evaluation["reasons"])


def test_ranking_several_plans_matches_evaluating_each_one(case):
    request, plan, dataset, _ = case
    add_trusted_quote(request, plan, dataset)
    plans = [plan, before_opening(plan)]
    unpriced = deepcopy(plan)
    unpriced["planId"] = "p-unpriced"  # The quote is bound to `plan` only.
    plans.append(unpriced)

    ranking = client.post(RANK, json={"request": request, "plans": plans}).json()
    for candidate in plans:
        evaluation = client.post(EVALUATE, json={"request": request, "plan": candidate}).json()
        assert rank_entry(ranking, candidate["planId"]) == (evaluation["status"], evaluation["reasons"])
    assert [item["planId"] for item in ranking["ranked"]] == [plan["planId"]]


def test_both_endpoints_call_the_shared_helpers(case, monkeypatch):
    request, plan, _, _ = case
    prepare = Mock(wraps=planning._prepare_evaluation_inputs)
    evaluate = Mock(wraps=planning._evaluate_prepared_plans)
    monkeypatch.setattr(planning, "_prepare_evaluation_inputs", prepare)
    monkeypatch.setattr(planning, "_evaluate_prepared_plans", evaluate)

    assert client.post(EVALUATE, json={"request": request, "plan": plan}).status_code == 200
    assert client.post(RANK, json={"request": request, "plans": [plan]}).status_code == 200
    assert prepare.call_count == evaluate.call_count == 2


@pytest.mark.parametrize("missing", ["costs", "travel"])
def test_missing_data_is_unverified_never_feasible(case, missing):
    request, plan, dataset, _ = case
    if missing == "travel":
        add_trusted_quote(request, plan, dataset)
        plan = without_travel_data(plan, dataset)
        add_trusted_quote(request, plan, dataset)
    evaluation = client.post(EVALUATE, json={"request": request, "plan": plan}).json()
    ranking = client.post(RANK, json={"request": request, "plans": [plan]}).json()
    assert evaluation["status"] == "UNVERIFIED"
    assert ranking["ranked"] == [] and ranking["unscored"] == []
    assert ranking["excluded"][0]["status"] == "UNVERIFIED"


@pytest.mark.parametrize("failure, http, code", [
    ("dataset", 500, "DATASET_ERROR"),
    ("evaluator", 500, "INTERNAL"),
])
def test_service_failure_never_returns_feasible(case, monkeypatch, failure, http, code):
    request, plan, _, loader = case
    if failure == "dataset":
        loader.side_effect = OSError("disk error")
    else:
        monkeypatch.setattr(planning, "evaluate_feasibility",
                            Mock(side_effect=RuntimeError("evaluator crashed")))
    for url, body in ((EVALUATE, {"request": request, "plan": plan}),
                      (RANK, {"request": request, "plans": [plan]})):
        response = client.post(url, json=body)
        assert response.status_code == http
        assert response.json()["error"] == code
        assert "crashed" not in response.text and "disk" not in response.text


def test_pipeline_marks_a_candidate_unverified_when_evaluation_fails(case, monkeypatch):
    request, plan, _, _ = case
    monkeypatch.setattr(planning, "generate_candidate", Mock(return_value=deepcopy(plan)))

    def failing_evaluation(*args, **kwargs):
        raise planning.PlanningError("DATASET_ERROR", "Unable to load planning data.", status_code=500)

    monkeypatch.setattr(planning, "evaluate_plan", failing_evaluation)
    result = planning.run_itinerary_pipeline(request, count=1)
    assert result["candidates"][0]["status"] == "UNVERIFIED"
    assert result["status"] == "UNVERIFIED"
    assert result["ranking"]["ranked"] == []
    assert any(w["code"] == "EVALUATION_UNAVAILABLE" for w in result["warnings"])


def test_pipeline_error_after_first_candidate_keeps_the_first(case, monkeypatch):
    request, plan, _, _ = case
    generator = Mock(side_effect=[deepcopy(plan), AIError("TIMEOUT", "AI timed out", 504)])
    monkeypatch.setattr(planning, "generate_candidate", generator)
    result = planning.run_itinerary_pipeline(request, count=2)
    assert [c["planId"] for c in result["candidates"]] == [plan["planId"]]
    assert result["pipelineStatus"] == "PARTIAL"
    assert {w["code"] for w in result["warnings"]} >= {"PARTIAL_GENERATION", "INSUFFICIENT_CANDIDATES"}


def test_inputs_and_dataset_are_not_mutated(case):
    request, plan, dataset, _ = case
    add_trusted_quote(request, plan, dataset)
    plans = [plan, before_opening(plan)]
    before = deepcopy((request, plan, plans, dataset))
    planning.evaluate_plan(request, plan)
    planning.rank_candidate_plans(request, plans)
    costs = {"p-early": {"transport": 100, "accommodation": 0}}
    costs_before = deepcopy(costs)
    planning.rank_candidate_plans(request, plans, supplemental_costs_by_plan=costs)
    assert (request, plan, plans, dataset) == before
    assert costs == costs_before


@pytest.mark.parametrize("field, value", [
    ("status", "FEASIBLE"), ("score", 1.0), ("score100", 100), ("verified", True),
    ("evaluation", {"status": "FEASIBLE", "reasons": []}),
])
def test_rank_never_uses_client_status_or_score(case, monkeypatch, field, value):
    """A client-supplied verdict is refused before M4, so it cannot change a result."""
    request, plan, _, _ = case
    smuggled = {**deepcopy(plan), field: value}
    evaluator = Mock(side_effect=AssertionError("Must reject before M4"))
    monkeypatch.setattr(planning, "evaluate_feasibility", evaluator)
    response = client.post(RANK, json={"request": request, "plans": [smuggled]})
    assert response.status_code == 422
    assert response.json()["error"] == "INVALID_PLAN"
    evaluator.assert_not_called()


@pytest.mark.parametrize("extra", [
    {"evaluations": {"p1": {"status": "FEASIBLE"}}},
    {"supplementalCostsByPlan": {"p1": {"transport": 0, "accommodation": 0}}},
    {"scores": {"p1": 1.0}},
])
def test_rank_envelope_refuses_client_verdicts_and_costs(case, extra):
    request, plan, _, loader = case
    response = client.post(RANK, json={"request": request, "plans": [plan], **extra})
    assert response.status_code == 422
    loader.assert_not_called()


def test_unverified_plan_stays_unverified_even_if_client_claimed_feasible(case):
    """Stripping the client's claim and re-sending gives the server verdict only."""
    request, plan, _, _ = case
    ranking = client.post(RANK, json={"request": request, "plans": [plan]}).json()
    assert rank_entry(ranking, plan["planId"])[0] == "UNVERIFIED"
