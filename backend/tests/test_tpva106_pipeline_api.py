import json

from fastapi.testclient import TestClient

from app.main import app
from app.api import itineraries
from app.services import planning_service
from app.services.ai.freemodel_client import AIError


LAKE_ID = "OTM_VN_68_N6861462190"


def setup_request(monkeypatch, notes):
    request = {
        "durationDays": 1,
        "additionalRequirements": notes,
    }

    dataset = {
        "attractions": [
            {"id": LAKE_ID, "name": "Xuan Huong Lake"}
        ],
        "dining": [],
    }

    class Validated:
        def model_dump(self, **kwargs):
            return request

    monkeypatch.setattr(
        itineraries,
        "validate_travel_request",
        lambda _: Validated(),
    )
    monkeypatch.setattr(
        planning_service,
        "validate_travel_request",
        lambda _: Validated(),
    )
    monkeypatch.setattr(
        planning_service,
        "_load_planning_dataset",
        lambda _: dataset,
    )
    monkeypatch.setattr(
        planning_service,
        "evaluate_plan",
        lambda *args: {"status": "FEASIBLE"},
    )
    monkeypatch.setattr(
        planning_service,
        "rank_candidate_plans",
        lambda *args, **kwargs: {"ranked": [], "unscored": [], "excluded": []},
    )
    monkeypatch.setattr(
        planning_service,
        "presentation",
        lambda _: {},
    )
    monkeypatch.setattr(
        planning_service,
        "attach_constraint_conflict",
        lambda result: result,
    )

    return request, dataset


def test_nonstream_pipeline_reports_missing_must_visit(monkeypatch):
    setup_request(monkeypatch, "Muốn đi Hồ Xuân Hương")

    plan = {
        "planId": "tpva106-plan",
        "days": [{
            "dayNumber": 1,
            "activities": [{"placeId": "OTHER_PLACE", "startTime": "09:00"}],
        }],
    }

    monkeypatch.setattr(
        planning_service,
        "generate_candidate",
        lambda *args, **kwargs: plan,
    )

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/pipeline",
            json={"request": {"durationDays": 1}, "count": 1},
        )

    assert response.status_code == 200, response.text

    result = response.json()
    assert result["pipelineStatus"] == "PARTIAL"
    assert result["candidates"][0]["status"] == "FEASIBLE"

    assert any(
        warning["code"] == "MUST_VISIT_MISSING"
        and warning["placeId"] == LAKE_ID
        for warning in result["warnings"]
    )


def test_stream_error_preserves_unknown_place_warning(monkeypatch):
    request, _ = setup_request(
        monkeypatch,
        "Muốn đi Địa Điểm Không Tồn Tại",
    )

    def timeout(*args, **kwargs):
        raise AIError("TIMEOUT", "Simulated AI timeout", 504)

    monkeypatch.setattr(
        itineraries,
        "generate_candidate",
        timeout,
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

    error = next(
        event for event in events
        if event["type"] == "error"
    )

    assert error["code"] == "TIMEOUT"
    assert any(
        warning["code"] == "MUST_VISIT_NO_DATA"
        for warning in error["mustVisitWarnings"]
    )
