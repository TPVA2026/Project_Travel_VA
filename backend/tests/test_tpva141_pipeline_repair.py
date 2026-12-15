"""TPVA-141: repair after M4 inside /itineraries/pipeline and /pipeline-stream.

The LLM is faked at `itinerary_generator.request_text` (as in test_e2e_flow), so
parsing, grounding, M4 evaluation, repair feedback and ranking are the real code.
Generation asks for the compact schema (the request has a start date); a repair
asks for the full CandidatePlan schema, which is how the fake tells them apart.
"""
import json
import threading
from copy import deepcopy

import pytest

from app.services.ai import itinerary_generator as generator
from app.services.ai import repair_service
from app.services.ai.freemodel_client import AIError
from app.services.ai.repair_service import MAX_REPAIRS
from compact_test_helpers import to_compact
from test_e2e_flow import headers, plan_for, travel_request, world  # noqa: F401 (fixture)


def early_start(index):
    """Plan `index` with its first visit at 06:00, before the 07:00 opening."""
    plan = plan_for(index)
    first = plan["days"][0]["activities"][0]
    first["startTime"], first["endTime"] = "06:00", "06:45"
    return plan


class FakeLLM:
    """Returns the queued plans; a queued exception is raised for that call."""

    def __init__(self, generated, repaired=()):
        self.generated = list(generated)
        self.repaired = list(repaired)
        self.generate_calls = 0
        self.repair_calls = 0
        self.repair_prompts = []
        self.lock = threading.Lock()  # the stream calls the LLM from two workers

    def __call__(self, prompt, schema, **kwargs):
        if schema.get("title") == "CompactPlan":
            with self.lock:
                item = self.generated[self.generate_calls]
                self.generate_calls += 1
            if isinstance(item, Exception):
                raise item
            return json.dumps(to_compact(item))
        with self.lock:
            self.repair_prompts.append(prompt)
            item = self.repaired[self.repair_calls]
            self.repair_calls += 1
        if isinstance(item, Exception):
            raise item
        return json.dumps(item)


@pytest.fixture
def llm_world(world, monkeypatch):
    client, dataset, _ = world

    def install(generated, repaired=()):
        fake = FakeLLM(generated, repaired)
        monkeypatch.setattr(generator, "request_text", fake)
        return fake

    return client, dataset, install


def run_stream(client, request, count=1, token=None):
    response = client.post(
        "/itineraries/pipeline-stream", json={"request": request, "count": count},
        headers=headers(token) if token else {},
    )
    assert response.status_code == 200
    return [json.loads(line) for line in response.text.splitlines()]


def candidates_of(events):
    return [event["candidate"] for event in events if event["type"] == "candidate"]


def infeasible_codes(evaluation):
    return {c["code"] for c in evaluation["checks"] if c["status"] == "INFEASIBLE"}


def signature(plan):
    return generator._candidate_signature(plan)


def test_fake_infeasible_plan_reaches_m4_as_outside_opening_hours(llm_world):
    client, _, install = llm_world
    install([early_start(1)], [AIError("MALFORMED", "no repair")])
    request = travel_request("trip-probe0001", "probe")
    result = client.post("/itineraries/pipeline",
                         json={"request": request, "count": 1}).json()
    # The repair fails, so the original plan and M4's verdict on it are kept.
    assert "OUTSIDE_OPENING_HOURS" in infeasible_codes(result["candidates"][0]["evaluation"])


def test_stream_emits_only_the_repaired_plan(llm_world):
    client, _, install = llm_world
    fake = install([early_start(1)], [plan_for(1)])
    events = run_stream(client, travel_request("trip-fix00001", "fix"))

    assert events[-1]["type"] == "complete"
    [candidate] = candidates_of(events)
    assert candidate["status"] != "INFEASIBLE"
    assert candidate["plan"]["days"][0]["activities"][0]["startTime"] == "08:00"
    assert candidate["planId"] == candidate["plan"]["planId"] == "plan-1"
    assert candidate["repair"] == {
        "initialStatus": "INFEASIBLE", "repairsUsed": 1, "repairExhausted": False,
        "fixedCodes": ["OUTSIDE_OPENING_HOURS"], "remainingCodes": [],
    }
    assert "repair" not in candidate["plan"]
    assert fake.repair_calls == 1
    # The repair prompt carries M4's violation, not a changed request.
    assert "OUTSIDE_OPENING_HOURS" in fake.repair_prompts[0]

    repairing = [e for e in events if e["type"] == "progress" and e.get("phase") == "repairing"]
    assert repairing == [{"type": "progress", "phase": "repairing", "candidateIndex": 1,
                          "requestedCount": 1, "planId": "plan-1"}]
    # The repairing event comes before the candidate it repairs.
    assert events.index(repairing[0]) < next(
        i for i, e in enumerate(events) if e["type"] == "candidate")

    result = events[-1]["result"]
    assert result["plan"] == candidate["plan"]
    assert not any(w["code"].startswith("REPAIR_") for w in result["warnings"])


def test_repair_stops_after_max_repairs_and_hides_the_plan(llm_world):
    client, _, install = llm_world
    fake = install([early_start(1)], [early_start(1)] * (MAX_REPAIRS + 1))
    events = run_stream(client, travel_request("trip-exh00001", "exhausted"))

    assert events[-1]["type"] == "complete"
    [candidate] = candidates_of(events)
    assert candidate["status"] == "INFEASIBLE"
    assert candidate["presentation"]["display"] == "HIDDEN"
    assert candidate["repair"]["repairsUsed"] == MAX_REPAIRS
    assert candidate["repair"]["repairExhausted"] is True
    assert candidate["repair"]["remainingCodes"] == ["OUTSIDE_OPENING_HOURS"]
    assert fake.repair_calls == MAX_REPAIRS


@pytest.mark.parametrize("code", ["TIMEOUT", "NETWORK", "API_ERROR", "MALFORMED", "INVALID_PLAN"])
def test_ai_error_during_repair_keeps_the_original(llm_world, code):
    client, _, install = llm_world
    original = early_start(1)
    fake = install([original], [AIError(code, f"{code} during repair")])
    events = run_stream(client, travel_request("trip-err00001", "error"))

    assert events[-1]["type"] == "complete"
    [candidate] = candidates_of(events)
    assert candidate["status"] == "INFEASIBLE"
    assert signature(candidate["plan"]) == signature(original)
    assert candidate["repair"]["repairsUsed"] == 1
    assert candidate["repair"]["failure"]["code"] == code
    warnings = events[-1]["result"]["warnings"]
    assert {"code": "REPAIR_FAILED", "planId": "plan-1", "errorCode": code,
            "message": f"{code} during repair"} in warnings
    assert fake.repair_calls == 1


def test_unexpected_repair_error_does_not_break_either_pipeline(llm_world):
    client, _, install = llm_world
    request = travel_request("trip-err00003", "error")
    install([early_start(1)], [RuntimeError("bug")])
    events = run_stream(client, request)
    assert events[-1]["type"] == "complete"
    assert candidates_of(events)[0]["repair"]["failure"]["code"] == "INTERNAL"

    install([early_start(1)], [RuntimeError("bug")])
    response = client.post("/itineraries/pipeline", json={"request": request, "count": 1})
    assert response.status_code == 200
    assert any(w["code"] == "REPAIR_FAILED" and w["errorCode"] == "INTERNAL"
               for w in response.json()["warnings"])


def test_timeout_on_second_repair_keeps_the_last_evaluated_plan(llm_world):
    client, _, install = llm_world
    install([early_start(1)], [early_start(1), AIError("TIMEOUT", "slow")])
    events = run_stream(client, travel_request("trip-err00002", "error"))
    [candidate] = candidates_of(events)
    assert candidate["repair"]["repairsUsed"] == 2
    assert candidate["repair"]["repairExhausted"] is True
    assert candidate["repair"]["failure"] == {"code": "TIMEOUT", "message": "slow"}
    assert events[-1]["type"] == "complete"


def test_repaired_duplicate_is_not_delivered_twice_in_the_pipeline(llm_world):
    client, _, install = llm_world
    # Plan 1 is INFEASIBLE; its "repair" copies plan 2's places and theme.
    install([early_start(1), plan_for(2)], [plan_for(2)])
    result = client.post("/itineraries/pipeline",
                         json={"request": travel_request("trip-dup00001", "dup"), "count": 2}).json()

    by_id = {c["planId"]: c for c in result["candidates"]}
    assert set(by_id) == {"plan-1", "plan-2"}
    assert by_id["plan-1"]["status"] == "INFEASIBLE"
    assert signature(by_id["plan-1"]["plan"]) == signature(early_start(1))
    assert by_id["plan-1"]["repair"]["discardedDuplicate"] is True
    assert by_id["plan-1"]["repair"]["fixedCodes"] == []
    assert any(w["code"] == "REPAIR_DUPLICATE" and w["planId"] == "plan-1"
               for w in result["warnings"])


def test_repaired_duplicate_is_not_delivered_twice_in_the_stream(llm_world):
    client, _, install = llm_world
    # Plans 3 and 4 refill a slot if plan 2 is rejected because the repair of
    # plan 1 was accepted first: generation order follows thread timing.
    install([early_start(1), plan_for(2), plan_for(3), plan_for(4)], [plan_for(2)])
    events = run_stream(client, travel_request("trip-dup00002", "dup"), count=2)

    assert events[-1]["type"] == "complete"
    delivered = candidates_of(events)
    assert len(delivered) == 2
    signatures = [signature(c["plan"]) for c in delivered]
    assert len(set(signatures)) == 2
    themes = [c["plan"]["theme"] for c in delivered]
    assert len(set(themes)) == 2
    assert len({c["planId"] for c in delivered}) == 2


def test_settle_repair_keeps_the_original_when_the_repair_duplicates():
    original, other = early_start(1), plan_for(2)
    repaired = deepcopy(other)
    evaluation = {"status": "INFEASIBLE", "checks": [
        {"status": "INFEASIBLE", "code": "OUTSIDE_OPENING_HOURS"}]}
    info = repair_service.build_repair_info(evaluation, {"status": "FEASIBLE", "checks": []}, 1, 2)
    plan, final_evaluation, info, warnings = repair_service.settle_repair(
        original, evaluation, repaired, {"status": "FEASIBLE", "checks": []}, info,
        other_plans=[other],
    )
    assert plan is original and final_evaluation is evaluation
    assert info["discardedDuplicate"] is True and info["repairsUsed"] == 1
    assert [w["code"] for w in warnings] == ["REPAIR_DUPLICATE"]


def test_over_budget_never_changes_the_request(llm_world, monkeypatch):
    client, _, install = llm_world
    request = travel_request("trip-bud00001", "budget")
    request["budget"]["amount"] = 100  # far below any plan's cost
    sent = deepcopy(request)

    seen_requests = []
    real_repair = repair_service.generate_repaired_candidate

    def spy(req, *args, **kwargs):
        seen_requests.append(deepcopy(req))
        return real_repair(req, *args, **kwargs)

    monkeypatch.setattr(repair_service, "generate_repaired_candidate", spy)
    fake = install([plan_for(1), plan_for(1)], [plan_for(1)] * (2 * MAX_REPAIRS))

    events = run_stream(client, request)
    result = events[-1]["result"]
    pipeline = client.post("/itineraries/pipeline", json={"request": request, "count": 1}).json()

    assert request == sent
    assert result["request"]["budget"] == sent["budget"]
    assert pipeline["request"]["budget"] == sent["budget"]
    assert seen_requests and all(r["budget"] == sent["budget"] for r in seen_requests)
    assert all(r["durationDays"] == 1 and r["preferences"]["destination"] == "HUE"
               for r in seen_requests)
    assert fake.repair_calls == 2 * MAX_REPAIRS
    for body in (result, pipeline):
        [candidate] = body["candidates"]
        assert candidate["status"] == "INFEASIBLE"
        assert "BUDGET" in candidate["repair"]["remainingCodes"]
        assert body["constraintConflict"]["status"] == "NO_FEASIBLE_PLAN"
        assert body["constraintConflict"]["askUser"] is True


def test_feasible_or_unverified_plans_are_never_repaired(llm_world):
    client, dataset, install = llm_world
    fake = install([plan_for(1), plan_for(2)])
    events = run_stream(client, travel_request("trip-ok000001", "ok"), count=2)

    assert events[-1]["type"] == "complete"
    delivered = candidates_of(events)
    assert {c["status"] for c in delivered} <= {"FEASIBLE", "UNVERIFIED"}
    assert all("repair" not in c for c in delivered)
    assert not any(e.get("phase") == "repairing" for e in events)
    assert fake.generate_calls == 2
    assert fake.repair_calls == 0


def _comparable(candidates):
    return {c["planId"]: (c["status"], c.get("repair"), signature(c["plan"]))
            for c in candidates}


def test_pipeline_stream_and_rank_agree_after_repair(llm_world):
    client, _, install = llm_world
    request = travel_request("trip-same0001", "same")

    install([early_start(1), plan_for(2)], [plan_for(1)])
    pipeline = client.post("/itineraries/pipeline", json={"request": request, "count": 2}).json()
    install([early_start(1), plan_for(2)], [plan_for(1)])
    stream_result = run_stream(client, request, count=2)[-1]["result"]

    assert _comparable(pipeline["candidates"]) == _comparable(stream_result["candidates"])
    assert pipeline["candidates"][0]["repair"]["fixedCodes"] == ["OUTSIDE_OPENING_HOURS"]

    plans = sorted((c["plan"] for c in stream_result["candidates"]), key=lambda p: p["planId"])
    ranking = client.post("/itineraries/rank", json={"request": request, "plans": plans}).json()
    for body in (pipeline, stream_result):
        assert [r["planId"] for r in body["ranking"]["ranked"]] == \
            [r["planId"] for r in ranking["ranked"]]
        assert {r["planId"]: r["status"] for r in body["ranking"]["excluded"]} == \
            {r["planId"]: r["status"] for r in ranking["excluded"]}
    statuses = {c["planId"]: c["status"] for c in stream_result["candidates"]}
    evaluated = {
        plan["planId"]: client.post("/itineraries/evaluate",
                                    json={"request": request, "plan": plan}).json()["status"]
        for plan in plans
    }
    assert statuses == evaluated


def test_signed_in_trip_stores_the_final_plan(llm_world):
    client, _, install = llm_world
    token = "token-a"
    request = travel_request("trip-save0001", "saved")
    install([early_start(1)], [plan_for(1)])
    events = run_stream(client, request, token=token)

    candidate_event = next(e for e in events if e["type"] == "candidate")
    assert candidate_event["tripSaved"] is True
    assert events[-1]["result"]["savedTripId"] == "trip-save0001"

    trip = client.get("/api/trips/trip-save0001", headers=headers(token)).json()["trip"]
    [stored] = trip["plans"]["candidates"]
    assert stored["status"] != "INFEASIBLE"
    assert stored["repair"]["repairsUsed"] == 1
    assert signature(stored["plan"]) == signature(plan_for(1))
    assert stored["plan"]["days"][0]["activities"][0]["startTime"] == "08:00"


def test_signed_in_non_stream_pipeline_stores_the_final_plan(llm_world):
    client, _, install = llm_world
    token = "token-a"
    request = travel_request("trip-save0002", "saved")
    install([early_start(1)], [plan_for(1)])
    result = client.post("/itineraries/pipeline", json={"request": request, "count": 1},
                         headers=headers(token)).json()
    assert result["savedTripId"] == "trip-save0002"
    trip = client.get("/api/trips/trip-save0002", headers=headers(token)).json()["trip"]
    [stored] = trip["plans"]["candidates"]
    assert signature(stored["plan"]) == signature(plan_for(1))
    assert stored["repair"]["fixedCodes"] == ["OUTSIDE_OPENING_HOURS"]


def test_llm_calls_are_bounded(llm_world):
    """Worst case: every generation INFEASIBLE and every repair still INFEASIBLE."""
    client, _, install = llm_world
    count = 3
    request = travel_request("trip-max00001", "bound")
    generated = [early_start(i) for i in range(1, count * 3 + 1)]
    fake = install(generated, [early_start(1)] * (count * MAX_REPAIRS + 5))
    events = run_stream(client, request, count=count)
    assert events[-1]["type"] == "complete"
    assert fake.generate_calls <= count * 3
    assert fake.repair_calls <= count * MAX_REPAIRS

    fake = install(generated, [early_start(1)] * (count * MAX_REPAIRS + 5))
    client.post("/itineraries/pipeline", json={"request": request, "count": count})
    assert fake.generate_calls <= count * 3
    assert fake.repair_calls <= count * MAX_REPAIRS
