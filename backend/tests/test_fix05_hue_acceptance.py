import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

from app.services.ai import repair_service
from app.services import planning_service


def test_hue_day2_repair_and_reevaluate(monkeypatch):
    fixture = json.loads(
        (Path(__file__).parent / "fixtures" / "acceptance" / "hue_scenarios.json")
        .read_text(encoding="utf-8")
    )

    scenario = next(
        item for item in fixture["scenarios"]
        if item["id"] == "S05_attr_h_08_before_opening"
    )

    request = scenario["body"]["request"]
    original = deepcopy(scenario["body"]["plan"])
    # Day 2 as this test needs it: ATTR_H_01 07:00-08:00, then ATTR_H_08 at
    # 08:30, before the synthetic 09:00 opening below. S05 itself may use other
    # times, so the day is rebuilt here instead of read from the fixture.
    day = original["days"][1]
    by_place = {item["placeId"]: item for item in day["activities"]}
    by_place["ATTR_H_01"].update(startTime="07:00", endTime="08:00")
    by_place["ATTR_H_08"].update(startTime="08:30", endTime="09:30")
    day["activities"] = [by_place["ATTR_H_01"], by_place["ATTR_H_08"]]
    day["travelLegs"] = [{**day["travelLegs"][0], "fromPlaceId": "ATTR_H_01",
                          "toPlaceId": "ATTR_H_08"}]
    repaired = deepcopy(original)

    activity = repaired["days"][1]["activities"][1]
    activity["startTime"] = "09:00"
    activity["endTime"] = "10:00"

    # The production dataset only has approximate hours for ATTR_H_08.
    # This deterministic repair test supplies a strict synthetic window to
    # exercise the OUTSIDE_OPENING_HOURS -> repair path without promoting
    # uncertain production hours to confirmed facts.
    actual_load = planning_service._load_planning_dataset

    def test_hours_dataset(req):
        dataset = deepcopy(actual_load(req))
        target = next(p for p in dataset["attractions"] if p["id"] == "ATTR_H_08")
        target["openingHours"] = "09:00 - 18:00"
        target["unverifiedFields"] = [
            field for field in target.get("unverifiedFields", [])
            if field != "openingHours"
        ]
        target["openingHoursEvidence"] = {
            "status": "VERIFIED",
            "sourceUrl": "https://example.test/synthetic-opening-hours",
            "method": "synthetic_test_evidence",
        }
        return dataset

    monkeypatch.setattr(planning_service, "_load_planning_dataset", test_hours_dataset)

    initial_evaluation = planning_service.evaluate_plan(request, original)

    assert initial_evaluation["status"] == "INFEASIBLE"
    assert any(
        item["code"] == "OUTSIDE_OPENING_HOURS"
        and item["path"] == "days.1.activities.1"
        for item in initial_evaluation["reasons"]
    )

    generate = Mock(return_value=deepcopy(original))
    repair = Mock(return_value=deepcopy(repaired))
    evaluate = Mock(wraps=planning_service.evaluate_plan)

    monkeypatch.setattr(repair_service, "generate_candidate", generate)
    monkeypatch.setattr(repair_service, "generate_repaired_candidate", repair)
    monkeypatch.setattr(repair_service, "evaluate_plan", evaluate)

    result = repair_service.generate_with_repair(request)

    assert generate.call_count == 1
    assert repair.call_count == 1
    assert evaluate.call_count == 2

    feedback = repair.call_args.kwargs["feedback"]

    assert any(
        item["code"] == "OUTSIDE_OPENING_HOURS"
        and item["path"] == "days.1.activities.1"
        for item in feedback
    )

    assert result["repairsUsed"] == 1
    assert result["plan"]["days"][1]["activities"][1]["startTime"] == "09:00"

    final = result["evaluation"]

    assert result["status"] == "UNVERIFIED"
    assert final["status"] == "UNVERIFIED"

    assert not any(
        item["code"] == "OUTSIDE_OPENING_HOURS"
        and item["status"] == "INFEASIBLE"
        for item in final["checks"]
    )

    # Day-2 legs are checked with the dataset's estimated travel times (M4-1).
    assert final["estimated"] is True
    assert any(
        item["code"] == "ESTIMATED_LEG"
        and item["path"] == "days.1.travelLegs"
        and item.get("estimated") is True
        for item in final["checks"]
    )
    assert not any(
        item["code"] in {"UNSUPPORTED_LEG", "TRAVEL_DATA"}
        and item["path"] == "days.1.travelLegs"
        for item in final["checks"]
    )
