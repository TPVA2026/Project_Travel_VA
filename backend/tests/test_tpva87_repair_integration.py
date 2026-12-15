import copy
import json
from unittest.mock import Mock

import pytest

from app.services.ai import itinerary_generator as generator
from app.services.ai.freemodel_client import AIError
from test_ai import dataset, request, plan


@pytest.fixture
def setup_generation(monkeypatch):
    req = copy.deepcopy(request)
    data = copy.deepcopy(dataset)
    valid_plan = copy.deepcopy(plan)

    ai = Mock(return_value=json.dumps(valid_plan))
    monkeypatch.setattr(generator, "request_text", ai)

    return req, data, valid_plan, ai


def test_valid_plan_calls_ai_once(setup_generation):
    req, data, valid_plan, ai = setup_generation

    result = generator.generate_candidate(
        req, data, repair_invalid=True
    )

    assert generator.validate_schema(result) == []
    assert ai.call_count == 1


def test_local_repair_avoids_second_ai_call(
    setup_generation, monkeypatch
):
    req, data, valid_plan, ai = setup_generation

    invalid_plan = copy.deepcopy(valid_plan)
    invalid_plan["days"][0]["activities"][0]["startTime"] = "00:00"

    ai.return_value = json.dumps(invalid_plan)

    original_check = generator.check_transfer_gaps

    def check_transfer(candidate, dataset):
        activity = candidate["days"][0]["activities"][0]

        if activity["startTime"] == "00:00":
            return ["TRANSFER_GAP: insufficient travel time"]

        return original_check(candidate, dataset)

    monkeypatch.setattr(
        generator, "check_transfer_gaps", check_transfer
    )

    local = Mock(return_value=copy.deepcopy(valid_plan))
    monkeypatch.setattr(generator, "repair_schedule", local)

    result = generator.generate_candidate(
        req, data, repair_invalid=True
    )

    assert generator.validate_schema(result) == []
    assert local.call_count == 1
    assert ai.call_count == 1


def test_local_failure_falls_back_to_ai(
    setup_generation, monkeypatch
):
    req, data, valid_plan, ai = setup_generation

    invalid_plan = copy.deepcopy(valid_plan)
    invalid_plan["days"][0]["activities"][0]["placeId"] = "UNKNOWN"

    ai.side_effect = [
        json.dumps(invalid_plan),
        json.dumps(valid_plan),
    ]

    local = Mock(return_value=None)
    monkeypatch.setattr(generator, "repair_schedule", local)

    result = generator.generate_candidate(
        req, data, repair_invalid=True
    )

    assert generator.validate_schema(result) == []
    assert local.call_count == 1
    assert ai.call_count == 2


def test_invalid_local_and_ai_repairs_are_rejected(
    setup_generation, monkeypatch
):
    req, data, valid_plan, ai = setup_generation

    invalid_plan = copy.deepcopy(valid_plan)
    invalid_plan["days"][0]["activities"][0]["placeId"] = "UNKNOWN"

    ai.side_effect = [
        json.dumps(invalid_plan),
        json.dumps(invalid_plan),
    ]

    local = Mock(return_value=copy.deepcopy(invalid_plan))
    monkeypatch.setattr(generator, "repair_schedule", local)

    with pytest.raises(AIError) as exc:
        generator.generate_candidate(
            req, data, repair_invalid=True
        )

    assert exc.value.code == "INVALID_PLAN"
    # Unknown placeIds fail grounding inside generate_repaired_candidate;
    # unsafe repairs never reach a second local schedule pass.
    assert local.call_count == 1
    assert ai.call_count == 2


def test_repair_disabled_does_not_call_repair(
    setup_generation, monkeypatch
):
    req, data, valid_plan, ai = setup_generation

    invalid_plan = copy.deepcopy(valid_plan)
    invalid_plan["days"][0]["activities"][0]["placeId"] = "UNKNOWN"

    ai.return_value = json.dumps(invalid_plan)

    local = Mock(return_value=None)
    monkeypatch.setattr(generator, "repair_schedule", local)

    with pytest.raises(AIError) as exc:
        generator.generate_candidate(
            req, data, repair_invalid=False
        )

    assert exc.value.code == "INVALID_PLAN"
    assert local.call_count == 0
    assert ai.call_count == 1


def test_locally_reschedule_after_llm_repair_still_has_transfer_issue(
    setup_generation, monkeypatch
):
    req, data, valid_plan, ai = setup_generation
    initial = copy.deepcopy(valid_plan)
    initial["days"][0]["activities"][0]["placeId"] = "UNKNOWN"
    not_quite_fixed = copy.deepcopy(valid_plan)
    not_quite_fixed["days"][0]["activities"][0]["startTime"] = "00:00"
    ai.side_effect = [
        json.dumps(initial),
        json.dumps(not_quite_fixed),
    ]

    original_check = generator.check_transfer_gaps

    def check_transfer(candidate, dataset):
        if candidate["days"][0]["activities"][0]["startTime"] == "00:00":
            return ["TRANSFER_GAP: example schedule conflict"]
        return original_check(candidate, dataset)

    monkeypatch.setattr(generator, "check_transfer_gaps", check_transfer)
    local = Mock(side_effect=[None, copy.deepcopy(valid_plan)])
    monkeypatch.setattr(generator, "repair_schedule", local)

    result = generator.generate_candidate(req, data, repair_invalid=True)

    assert generator.validate_schema(result) == []
    assert result["days"][0]["activities"][0]["placeId"] != "UNKNOWN"
    assert local.call_count == 2
    assert ai.call_count == 2


def test_targeted_second_repair_fixes_missing_daily_sightseeing(
    setup_generation, monkeypatch
):
    """One extra model repair may fix an underfilled day; checks still run."""
    req, data, valid_plan, ai = setup_generation
    initial = copy.deepcopy(valid_plan)
    initial["title"] = "underfilled"
    first_repair = copy.deepcopy(valid_plan)
    first_repair["title"] = "still underfilled"
    final_repair = copy.deepcopy(valid_plan)

    ai.return_value = json.dumps(initial)
    monkeypatch.setattr(generator, "repair_schedule", Mock(return_value=None))
    actual_check = generator.check_daily_places

    def missing_places(candidate):
        if "underfilled" in candidate.get("title", ""):
            return [
                "Day 3 requires at least 4 distinct sightseeing places, "
                "but received 3."
            ]
        return actual_check(candidate)

    monkeypatch.setattr(generator, "check_daily_places", missing_places)
    repair = Mock(side_effect=[first_repair, final_repair])
    monkeypatch.setattr(generator, "generate_repaired_candidate", repair)

    result = generator.generate_candidate(req, data, repair_invalid=True)

    assert result == final_repair
    assert repair.call_count == 2
    assert "Day 3 requires at least 4" in repair.call_args.kwargs["feedback"][0]["message"]


def test_targeted_second_repair_still_rejects_unfixed_day(
    setup_generation, monkeypatch
):
    req, data, valid_plan, ai = setup_generation
    bad = copy.deepcopy(valid_plan)
    bad["title"] = "underfilled"
    ai.return_value = json.dumps(bad)
    monkeypatch.setattr(generator, "repair_schedule", Mock(return_value=None))
    monkeypatch.setattr(
        generator, "check_daily_places",
        lambda candidate: [
            "Day 3 requires at least 4 distinct sightseeing places, but received 3."
        ],
    )
    repair = Mock(return_value=bad)
    monkeypatch.setattr(generator, "generate_repaired_candidate", repair)

    with pytest.raises(AIError) as exc:
        generator.generate_candidate(req, data, repair_invalid=True)

    assert exc.value.code == "INVALID_PLAN"
    assert repair.call_count == 2
    assert any("distinct sightseeing places" in str(x) for x in exc.value.details)
