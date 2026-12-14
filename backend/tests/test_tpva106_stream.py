import json

from fastapi.testclient import TestClient
from app.main import app
from app.api import itineraries


LAKE_ID = "OTM_VN_68_N6861462190"


def test_stream_reports_missing_must_visit(monkeypatch):
    request = {
        "durationDays": 1,
        "additionalRequirements": "Muốn đi Hồ Xuân Hương",
    }

    dataset = {
        "attractions": [{
            "id": LAKE_ID,
            "name": "Xuan Huong Lake",
        }]
    }

    plan = {
        "planId": "test-plan",
        "days": [{
            "dayNumber": 1,
            "activities": [{
                "placeId": "OTHER_PLACE",
                "startTime": "09:00",
            }],
        }],
    }

    monkeypatch.setattr(
        itineraries,
        "validate_travel_request",
        lambda _: type("R", (), {
            "model_dump": lambda self, **kwargs: request
        })(),
    )

    monkeypatch.setattr(
        "app.services.planning_service._load_planning_dataset",
        lambda _: dataset,
    )

    monkeypatch.setattr(
        itineraries,
        "generate_candidate",
        lambda *args, **kwargs: plan,
    )

    monkeypatch.setattr(
        itineraries,
        "evaluate_plan",
        lambda *args, **kwargs: {"status": "FEASIBLE"},
    )

    monkeypatch.setattr(
        itineraries,
        "rank_candidate_plans",
        lambda *args, **kwargs: {
            "ranked": [],
            "unscored": [],
            "excluded": [],
        },
    )

    monkeypatch.setattr(
        itineraries,
        "presentation",
        lambda _: {},
    )

    monkeypatch.setattr(
        "app.services.ai.itinerary_generator._candidate_signature",
        lambda p: p["planId"],
    )

    monkeypatch.setattr(
        "app.algorithms.diversity.compare_plans",
        lambda plans: {},
    )

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/pipeline-stream",
            json={"request": request, "count": 1},
        )

    assert response.status_code == 200

    events = [
        json.loads(line)
        for line in response.text.splitlines()
    ]

    candidate_event = next(
        e for e in events if e["type"] == "candidate"
    )

    complete_event = next(
        e for e in events if e["type"] == "complete"
    )

    candidate = candidate_event["candidate"]
    result = complete_event["result"]

    assert any(
        w["code"] == "MUST_VISIT_MISSING"
        for w in candidate["mustVisitWarnings"]
    )

    assert any(
        w["code"] == "MUST_VISIT_MISSING"
        and w["planId"] == "test-plan"
        for w in result["warnings"]
    )

    assert result["pipelineStatus"] == "PARTIAL"
