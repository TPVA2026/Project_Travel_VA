import copy
import json
from unittest.mock import Mock

import pytest

from app.services.ai import itinerary_generator as generator
from app.services.ai.compact_plan import (
    COMPACT_PLAN_SCHEMA,
    compact_repair_input,
)
from app.services.ai.freemodel_client import AIError

from tests.compact_test_helpers import to_compact
from test_ai import dataset, request, plan


@pytest.fixture
def repair_setup(monkeypatch):
    req = copy.deepcopy(request)
    data = copy.deepcopy(dataset)
    original = copy.deepcopy(plan)

    req["travelPeriod"] = {
        "startDate": original["days"][0]["date"],
        "endDate": original["days"][-1]["date"],
    }

    req["durationDays"] = len(original["days"])

    compact = to_compact(original)

    feedback = [{
        "status": "INFEASIBLE",
        "code": "INVALID_PLAN",
        "message": "Correct the itinerary schedule",
    }]

    ai = Mock(return_value=json.dumps(compact))
    monkeypatch.setattr(generator, "request_text", ai)

    return req, data, original, compact, feedback, ai


def test_compact_repair_uses_compact_schema(repair_setup):
    req, data, original, compact, feedback, ai = repair_setup

    result = generator.generate_repaired_candidate(
        req,
        original,
        feedback,
        data,
        compact_repair=True,
    )

    assert ai.call_count == 1
    assert ai.call_args.args[1] == COMPACT_PLAN_SCHEMA
    assert generator.validate_schema(result) == []

    assert result["theme"] == compact["theme"]
    assert result["differenceSummary"] == compact["differenceSummary"]

    assert len(result["days"]) == req["durationDays"]

    for before, after in zip(original["days"], result["days"]):
        assert before["date"] == after["date"]
        assert "travelLegs" in after

        for activity in after["activities"]:
            assert "activityId" in activity
            assert "estimatedCostVnd" in activity
            assert "costStatus" in activity


def test_compact_repair_input_preserves_schedule(repair_setup):
    _, _, original, _, _, _ = repair_setup

    before = copy.deepcopy(original)
    result = compact_repair_input(original)

    assert original == before
    assert "planId" not in result

    for old_day, new_day in zip(original["days"], result["days"]):
        assert "travelLegs" not in new_day

        for old, new in zip(
            old_day["activities"], new_day["activities"]
        ):
            assert new["placeId"] == old["placeId"]
            assert new["startTime"] == old["startTime"]
            assert new["endTime"] == old["endTime"]

            assert "activityId" not in new
            assert "estimatedCostVnd" not in new
            assert "costStatus" not in new


@pytest.mark.parametrize(
    "error_type",
    ["unknown_place", "extra_field", "wrong_day_count"],
)
def test_invalid_compact_repair_is_rejected(
    repair_setup, error_type
):
    req, data, original, compact, feedback, ai = repair_setup

    invalid = copy.deepcopy(compact)

    if error_type == "unknown_place":
        invalid["days"][0]["activities"][0]["placeId"] = "UNKNOWN"

    elif error_type == "extra_field":
        invalid["days"][0]["activities"][0]["costStatus"] = "KNOWN"

    elif error_type == "wrong_day_count":
        invalid["days"].append(
            copy.deepcopy(invalid["days"][0])
        )

    ai.return_value = json.dumps(invalid)

    with pytest.raises(AIError) as exc:
        generator.generate_repaired_candidate(
            req,
            original,
            feedback,
            data,
            compact_repair=True,
        )

    assert exc.value.code == "INVALID_PLAN"


def test_compact_repair_preserves_diversity_context(repair_setup):
    req, data, original, _, feedback, ai = repair_setup

    generator.generate_repaired_candidate(
        req,
        original,
        feedback,
        data,
        compact_repair=True,
        previous_plans=[original],
        theme_hint="Nature exploration",
    )

    prompt = ai.call_args.args[0]

    assert "PREVIOUS_CANDIDATE_ROUTES:" in prompt
    assert "CANDIDATE_THEME_DIRECTION:" in prompt
    assert "Nature exploration" in prompt
    assert "CompactPlan JSON" in prompt
    assert "below 0.6" in prompt


def test_public_repair_keeps_full_schema(repair_setup):
    req, data, original, _, feedback, ai = repair_setup

    ai.return_value = json.dumps(original)

    result = generator.generate_repaired_candidate(
        req,
        original,
        feedback,
        data,
    )

    assert ai.call_args.args[1] == generator.CANDIDATE_PLAN_SCHEMA
    assert generator.validate_schema(result) == []


def test_generation_falls_back_to_compact_repair(
    repair_setup, monkeypatch
):
    req, data, original, compact, feedback, ai = repair_setup

    invalid = copy.deepcopy(compact)
    invalid["days"][0]["activities"][0]["placeId"] = "UNKNOWN"

    ai.side_effect = [
        json.dumps(invalid),
        json.dumps(compact),
    ]

    monkeypatch.setattr(
        generator,
        "repair_schedule",
        Mock(return_value=None),
    )

    result = generator.generate_candidate(
        req,
        data,
        repair_invalid=True,
    )

    assert generator.validate_schema(result) == []
    assert ai.call_count == 2

    for call in ai.call_args_list:
        assert call.args[1] == COMPACT_PLAN_SCHEMA


def test_hydration_failure_logs_reason_without_accepting_unknown_place(
    repair_setup, caplog
):
    req, data, original, compact, feedback, ai = repair_setup
    invalid = copy.deepcopy(compact)
    invalid["days"][0]["activities"][0]["placeId"] = "NOT_IN_DATASET"
    ai.return_value = json.dumps(invalid)

    import logging
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        with pytest.raises(AIError) as exc:
            generator.generate_repaired_candidate(
                req, original, feedback, data, compact_repair=True
            )

    assert exc.value.code == "INVALID_PLAN"
    assert exc.value.message == "Repaired plan failed hydration"
    assert "REPAIR_HYDRATION_ERROR reason=Unknown placeId:" in caplog.text
    assert "NOT_IN_DATASET" in caplog.text


def test_compact_repair_retries_wrong_day_count_and_recovers(repair_setup):
    req, data, original, compact, feedback, ai = repair_setup
    wrong = copy.deepcopy(compact)
    wrong["days"].append(copy.deepcopy(wrong["days"][0]))
    ai.side_effect = [json.dumps(wrong), json.dumps(compact)]

    result = generator.generate_repaired_candidate(
        req, original, feedback, data, compact_repair=True
    )

    assert ai.call_count == 2
    assert len(result["days"]) == req["durationDays"]
    assert "DAY_COUNT_CORRECTION" in ai.call_args_list[1].args[0]
    assert "Do not duplicate days" in ai.call_args_list[1].args[0]


def test_compact_repair_rejects_wrong_count_after_bounded_retry(repair_setup):
    req, data, original, compact, feedback, ai = repair_setup
    wrong = copy.deepcopy(compact)
    wrong["days"].append(copy.deepcopy(wrong["days"][0]))
    ai.return_value = json.dumps(wrong)

    with pytest.raises(AIError) as exc:
        generator.generate_repaired_candidate(
            req, original, feedback, data, compact_repair=True
        )

    assert ai.call_count == 2
    assert exc.value.code == "INVALID_PLAN"
    assert "Repaired day count does not match durationDays" in exc.value.details


def test_generation_repairs_initial_wrong_day_count(repair_setup):
    req, data, original, compact, feedback, ai = repair_setup
    wrong = copy.deepcopy(compact)
    wrong["days"].append(copy.deepcopy(wrong["days"][0]))
    ai.side_effect = [json.dumps(wrong), json.dumps(compact)]

    result = generator.generate_candidate(req, data, repair_invalid=True)

    assert len(result["days"]) == req["durationDays"]
    assert generator.validate_schema(result) == []
    assert ai.call_count == 2


def test_initial_wrong_day_count_repair_does_not_bypass_validation(
    repair_setup, monkeypatch
):
    req, data, original, compact, feedback, ai = repair_setup
    wrong = copy.deepcopy(compact)
    wrong["days"].append(copy.deepcopy(wrong["days"][0]))
    ai.side_effect = [json.dumps(wrong), json.dumps(compact)]
    monkeypatch.setattr(
        generator, "check_daily_places",
        lambda candidate: ["Day 1 requires at least 4 distinct sightseeing places, but received 3."],
    )
    monkeypatch.setattr(
        generator, "repair_schedule", Mock(return_value=None)
    )

    with pytest.raises(AIError) as exc:
        generator.generate_candidate(req, data, repair_invalid=True)

    assert exc.value.code == "INVALID_PLAN"
    assert any("distinct sightseeing places" in msg for msg in exc.value.details)
    assert ai.call_count == 2
