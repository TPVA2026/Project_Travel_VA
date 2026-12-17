import json
from threading import Lock, Barrier
from fastapi.testclient import TestClient
from app.main import app
from app.api import itineraries


def test_streams_complete_candidates_before_final(monkeypatch):
    request = {'durationDays': 3}
    monkeypatch.setattr(itineraries, 'validate_travel_request', lambda x: type('R', (), {'model_dump': lambda self, **kwargs: request})())
    monkeypatch.setattr('app.services.planning_service._load_planning_dataset', lambda req: {})
    calls = []
    lock = Lock()
    barrier = Barrier(2, timeout=5)
    def generate(req, ds, previous_plans=None, max_retries=None, repair_invalid=False, theme_hint=None, prepared_context=None):
        assert max_retries == 1
        with lock:
            calls.append(len(previous_plans or []))
            i = len(calls)
        if i <= 2:
            barrier.wait()
        return {
            'planId': f'p{i}',
            'days': [
                {
                    'dayNumber': n,
                    'activities': [
                        {'placeId': f'place-{i}-{n}-{k}'}
                        for k in range(4)
                    ]
                }
                for n in range(1, 4)
            ]
        }
    monkeypatch.setattr(itineraries, 'generate_candidate', generate)
    monkeypatch.setattr('app.services.ai.itinerary_generator._candidate_signature', lambda plan: plan['planId'])
    monkeypatch.setattr(itineraries, 'evaluate_plan', lambda req, plan: {'status': 'FEASIBLE'})
    monkeypatch.setattr(itineraries, 'rank_candidate_plans', lambda req, plans: {'ranked': [], 'unscored': [], 'excluded': []})
    with TestClient(app) as client:
        response = client.post('/itineraries/pipeline-stream', json={'request': request, 'count': 3})
    assert response.status_code == 200
    events = [json.loads(line) for line in response.text.splitlines()]
    assert [e['type'] for e in events] == ['progress', 'candidate', 'progress', 'candidate', 'progress', 'candidate', 'complete']
    assert [len(e['candidate']['plan']['days']) for e in events if e['type'] == 'candidate'] == [3, 3, 3]
    # Two candidates start concurrently.
    # The third receives the first accepted candidate.
    assert calls == [0, 0, 1]
    assert len(calls) == 3
    assert events[-1]['result']['pipelineStatus'] == 'COMPLETE'


def test_stream_keeps_first_candidate_on_ai_error(monkeypatch):
    from app.services.ai.freemodel_client import AIError
    request = {'durationDays': 2}
    monkeypatch.setattr(itineraries, 'validate_travel_request', lambda x: type('R', (), {'model_dump': lambda self, **kwargs: request})())
    monkeypatch.setattr('app.services.planning_service._load_planning_dataset', lambda req: {})
    calls = []
    lock = Lock()
    def generate(req, ds, previous_plans=None, max_retries=None, repair_invalid=False, theme_hint=None, prepared_context=None):
        assert max_retries == 1
        with lock:
            calls.append(1)
            i = len(calls)
        if i > 1:
            raise AIError('API_ERROR', 'FreeModel returned HTTP 503')
        return {'planId': 'p1', 'days': [{'dayNumber': 1}, {'dayNumber': 2}]}
    monkeypatch.setattr(itineraries, 'generate_candidate', generate)
    monkeypatch.setattr('app.services.ai.itinerary_generator._candidate_signature', lambda plan: plan['planId'])
    monkeypatch.setattr(itineraries, 'evaluate_plan', lambda req, plan: {'status': 'UNVERIFIED'})
    monkeypatch.setattr(itineraries, 'rank_candidate_plans', lambda req, plans: {'ranked': [], 'unscored': [], 'excluded': []})
    with TestClient(app) as client:
        response = client.post('/itineraries/pipeline-stream', json={'request': request, 'count': 3})
    events = [json.loads(line) for line in response.text.splitlines()]
    assert len([e for e in events if e['type'] == 'candidate']) == 1
    assert events[-1]['result']['pipelineStatus'] == 'PARTIAL'


def test_stream_limits_duplicate_attempts(monkeypatch):
    request = {'durationDays': 3}

    monkeypatch.setattr(
        itineraries, 'validate_travel_request',
        lambda x: type('R', (), {
            'model_dump': lambda self, **kwargs: request
        })()
    )

    monkeypatch.setattr(
        'app.services.planning_service._load_planning_dataset',
        lambda req: {}
    )

    calls = []
    lock = Lock()

    def generate(req, ds, previous_plans=None, max_retries=None, repair_invalid=False, theme_hint=None, prepared_context=None):
        assert max_retries == 1
        with lock:
            calls.append(1)
        return {
            'planId': 'p1',
            'days': [
                {'dayNumber': n} for n in range(1, 4)
            ]
        }

    monkeypatch.setattr(
        itineraries, 'generate_candidate', generate
    )

    monkeypatch.setattr(
        'app.services.ai.itinerary_generator._candidate_signature',
        lambda plan: 'same-route'
    )

    monkeypatch.setattr(
        itineraries, 'evaluate_plan',
        lambda req, plan: {'status': 'FEASIBLE'}
    )

    monkeypatch.setattr(
        itineraries, 'rank_candidate_plans',
        lambda req, plans: {
            'ranked': [],
            'unscored': [],
            'excluded': []
        }
    )

    with TestClient(app) as client:
        response = client.post(
            '/itineraries/pipeline-stream',
            json={'request': request, 'count': 3}
        )

    events = [
        json.loads(line)
        for line in response.text.splitlines()
    ]

    # The base duplicate-attempt budget is now 4 * requested count.
    assert len(calls) == 12
    assert len([
        e for e in events if e['type'] == 'candidate'
    ]) == 1
    assert events[-1]['result']['pipelineStatus'] == 'PARTIAL'


def test_stream_provider_error_stops_new_calls(monkeypatch):
    from app.services.ai.freemodel_client import AIError

    request = {"durationDays": 3}

    monkeypatch.setattr(
        itineraries,
        "validate_travel_request",
        lambda x: type("R", (), {
            "model_dump": lambda self, **kwargs: request
        })()
    )

    monkeypatch.setattr(
        "app.services.planning_service._load_planning_dataset",
        lambda req: {}
    )

    calls = []
    lock = Lock()

    def generate(req, ds, previous_plans=None,
                 max_retries=None, repair_invalid=False, theme_hint=None, prepared_context=None):
        assert max_retries == 1

        with lock:
            calls.append(1)

        raise AIError(
            "API_ERROR", "FreeModel returned HTTP 503", 503
        )

    monkeypatch.setattr(
        itineraries, "generate_candidate", generate
    )

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/pipeline-stream",
            json={"request": request, "count": 3}
        )

    events = [
        json.loads(line)
        for line in response.text.splitlines()
    ]

    assert len(calls) == 3
    assert events[-1]["type"] == "error"
    assert not any(
        e["type"] == "candidate" for e in events
    )


def test_first_candidate_emitted_while_second_generates(
    monkeypatch
):
    import asyncio
    from threading import Event

    request = {"durationDays": 3}
    second_started = Event()
    release_second = Event()
    calls = []
    lock = Lock()

    monkeypatch.setattr(
        itineraries,
        "validate_travel_request",
        lambda x: type("R", (), {
            "model_dump": lambda self, **kwargs: request
        })()
    )

    monkeypatch.setattr(
        "app.services.planning_service._load_planning_dataset",
        lambda req: {}
    )

    def generate(req, ds, previous_plans=None,
                 max_retries=None, repair_invalid=False, theme_hint=None, prepared_context=None):
        assert max_retries == 1

        with lock:
            calls.append(1)
            i = len(calls)

        if i == 1:
            assert second_started.wait(5)
        else:
            second_started.set()
            assert release_second.wait(5)

        return {
            "planId": f"p{i}",
            "days": [
                {
                    "dayNumber": n,
                    "activities": [
                        {"placeId": f"place-{i}-{n}-{k}"}
                        for k in range(4)
                    ]
                }
                for n in range(1, 4)
            ],
        }

    monkeypatch.setattr(
        itineraries, "generate_candidate", generate
    )

    monkeypatch.setattr(
        "app.services.ai.itinerary_generator._candidate_signature",
        lambda plan: plan["planId"]
    )

    monkeypatch.setattr(
        itineraries, "evaluate_plan",
        lambda req, plan: {"status": "UNVERIFIED"}
    )

    monkeypatch.setattr(
        itineraries, "rank_candidate_plans",
        lambda req, plans: {
            "ranked": [], "unscored": [], "excluded": []
        }
    )

    async def check_stream():
        response = itineraries.pipeline_stream(
            itineraries.PipelineBody(
                request=request, count=2
            )
        )

        iterator = response.body_iterator

        try:
            progress = json.loads(await anext(iterator))
            assert progress["type"] == "progress"

            first = json.loads(await anext(iterator))
            assert first["type"] == "candidate"
            assert first["candidate"]["planId"] == "p1"
            assert second_started.is_set()
            assert not release_second.is_set()

        finally:
            release_second.set()

        remaining = [
            json.loads(line)
            async for line in iterator
        ]

        assert remaining[-1]["type"] == "complete"
        assert len(
            remaining[-1]["result"]["candidates"]
        ) == 2

    asyncio.run(check_stream())


def test_stream_provider_error_stops_new_calls_additional_2(monkeypatch):
    from app.services.ai.freemodel_client import AIError

    request = {"durationDays": 3}

    monkeypatch.setattr(
        itineraries,
        "validate_travel_request",
        lambda x: type("R", (), {
            "model_dump": lambda self, **kwargs: request
        })()
    )

    monkeypatch.setattr(
        "app.services.planning_service._load_planning_dataset",
        lambda req: {}
    )

    calls = []
    lock = Lock()

    def generate(req, ds, previous_plans=None,
                 max_retries=None, repair_invalid=False, theme_hint=None, prepared_context=None):
        assert max_retries == 1

        with lock:
            calls.append(1)

        raise AIError(
            "API_ERROR", "FreeModel returned HTTP 503", 503
        )

    monkeypatch.setattr(
        itineraries, "generate_candidate", generate
    )

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/pipeline-stream",
            json={"request": request, "count": 3}
        )

    events = [
        json.loads(line)
        for line in response.text.splitlines()
    ]

    assert len(calls) == 3
    assert events[-1]["type"] == "error"
    assert not any(
        e["type"] == "candidate" for e in events
    )


def test_first_candidate_emitted_while_second_generates_additional_2(
    monkeypatch
):
    import asyncio
    from threading import Event

    request = {"durationDays": 3}
    second_started = Event()
    release_second = Event()
    calls = []
    lock = Lock()

    monkeypatch.setattr(
        itineraries,
        "validate_travel_request",
        lambda x: type("R", (), {
            "model_dump": lambda self, **kwargs: request
        })()
    )

    monkeypatch.setattr(
        "app.services.planning_service._load_planning_dataset",
        lambda req: {}
    )

    def generate(req, ds, previous_plans=None,
                 max_retries=None, repair_invalid=False, theme_hint=None, prepared_context=None):
        assert max_retries == 1

        with lock:
            calls.append(1)
            i = len(calls)

        if i == 1:
            assert second_started.wait(5)
        else:
            second_started.set()
            assert release_second.wait(5)

        return {
            "planId": f"p{i}",
            "days": [
                {
                    "dayNumber": n,
                    "activities": [
                        {"placeId": f"place-{i}-{n}-{k}"}
                        for k in range(4)
                    ]
                }
                for n in range(1, 4)
            ],
        }

    monkeypatch.setattr(
        itineraries, "generate_candidate", generate
    )

    monkeypatch.setattr(
        "app.services.ai.itinerary_generator._candidate_signature",
        lambda plan: plan["planId"]
    )

    monkeypatch.setattr(
        itineraries, "evaluate_plan",
        lambda req, plan: {"status": "UNVERIFIED"}
    )

    monkeypatch.setattr(
        itineraries, "rank_candidate_plans",
        lambda req, plans: {
            "ranked": [], "unscored": [], "excluded": []
        }
    )

    async def check_stream():
        response = itineraries.pipeline_stream(
            itineraries.PipelineBody(
                request=request, count=2
            )
        )

        iterator = response.body_iterator

        try:
            progress = json.loads(await anext(iterator))
            assert progress["type"] == "progress"

            first = json.loads(await anext(iterator))
            assert first["type"] == "candidate"
            assert first["candidate"]["planId"] == "p1"
            assert second_started.is_set()
            assert not release_second.is_set()

        finally:
            release_second.set()

        remaining = [
            json.loads(line)
            async for line in iterator
        ]

        assert remaining[-1]["type"] == "complete"
        assert len(
            remaining[-1]["result"]["candidates"]
        ) == 2

    asyncio.run(check_stream())


def test_stream_recovers_after_transient_503(monkeypatch):
    from app.services.ai.freemodel_client import AIError

    request = {"durationDays": 3}

    monkeypatch.setattr(
        itineraries, "validate_travel_request",
        lambda x: type("R", (), {
            "model_dump": lambda self, **kwargs: request
        })()
    )

    monkeypatch.setattr(
        "app.services.planning_service._load_planning_dataset",
        lambda req: {}
    )

    calls = []
    lock = Lock()

    def generate(req, ds, previous_plans=None,
                 max_retries=None, repair_invalid=False, theme_hint=None, prepared_context=None):

        assert max_retries == 1

        with lock:
            calls.append(1)
            index = len(calls)

        if index == 1:
            raise AIError(
                "API_ERROR",
                "FreeModel returned HTTP 503",
                503
            )

        return {
            "planId": f"p{index}",
            "days": [
                {
                    "dayNumber": n,
                    "activities": [
                        {"placeId": f"place-{index}-{n}-{k}"}
                        for k in range(4)
                    ]
                }
                for n in range(1, 4)
            ]
        }

    monkeypatch.setattr(
        itineraries, "generate_candidate", generate
    )

    monkeypatch.setattr(
        "app.services.ai.itinerary_generator._candidate_signature",
        lambda plan: plan["planId"]
    )

    monkeypatch.setattr(
        itineraries, "evaluate_plan",
        lambda req, plan: {"status": "FEASIBLE"}
    )

    monkeypatch.setattr(
        itineraries, "rank_candidate_plans",
        lambda req, plans: {
            "ranked": [],
            "unscored": [],
            "excluded": []
        }
    )

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/pipeline-stream",
            json={"request": request, "count": 3}
        )

    assert response.status_code == 200

    events = [
        json.loads(line)
        for line in response.text.splitlines()
    ]

    candidates = [
        e for e in events
        if e["type"] == "candidate"
    ]

    assert len(calls) == 4
    assert len(candidates) == 3

    assert len({
        e["candidate"]["planId"]
        for e in candidates
    }) == 3

    result = events[-1]["result"]

    assert events[-1]["type"] == "complete"
    assert result["pipelineStatus"] == "COMPLETE"
    assert len(result["candidates"]) == 3
    assert result["warnings"] == []


def test_stream_stops_after_transport_failure(monkeypatch):
    from app.services.ai.freemodel_client import AIError

    request = {"durationDays": 1}

    monkeypatch.setattr(
        itineraries,
        "validate_travel_request",
        lambda x: type("R", (), {
            "model_dump": lambda self, **kwargs: request
        })()
    )

    monkeypatch.setattr(
        "app.services.planning_service._load_planning_dataset",
        lambda req: {}
    )

    for code, phase in [
        ("TIMEOUT", "ReadTimeout"),
        ("TIMEOUT", "ConnectTimeout"),
        ("NETWORK", "ConnectError"),
        ("NETWORK", "ReadError"),
    ]:
        calls = []

        def generate(req, ds, **kwargs):
            calls.append(1)

            raise AIError(
                code,
                "Simulated transport failure",
                details={"phase": phase}
            )

        monkeypatch.setattr(
            itineraries,
            "generate_candidate",
            generate
        )

        with TestClient(app) as client:
            response = client.post(
                "/itineraries/pipeline-stream",
                json={"request": request, "count": 1}
            )

        assert response.status_code == 200

        events = [
            json.loads(line)
            for line in response.text.splitlines()
            if line.strip()
        ]

        assert len(calls) == 1
        assert events[-1]["type"] == "error"
        assert events[-1]["code"] == code
        assert events[-1]["details"]["phase"] == phase


def test_stream_preserves_candidates_after_timeout(monkeypatch):
    from app.services.ai.freemodel_client import AIError

    request = {"durationDays": 1}

    monkeypatch.setattr(
        itineraries, "validate_travel_request",
        lambda x: type("R", (), {
            "model_dump": lambda self, **kwargs: request
        })()
    )

    monkeypatch.setattr(
        "app.services.planning_service._load_planning_dataset",
        lambda req: {}
    )

    calls = []
    lock = Lock()

    def generate(req, ds, **kwargs):
        with lock:
            calls.append(1)
            index = len(calls)

        if index == 2:
            raise AIError(
                "TIMEOUT",
                "Simulated read timeout",
                details={"phase": "ReadTimeout"}
            )

        return {
            "planId": f"p{index}",
            "days": [
                {
                    "dayNumber": 1,
                    "activities": [
                        {"placeId": f"place-{index}-{k}"}
                        for k in range(4)
                    ]
                }
            ]
        }

    monkeypatch.setattr(
        itineraries, "generate_candidate", generate
    )

    monkeypatch.setattr(
        "app.services.ai.itinerary_generator._candidate_signature",
        lambda plan: plan["planId"]
    )

    monkeypatch.setattr(
        itineraries, "evaluate_plan",
        lambda req, plan: {"status": "FEASIBLE"}
    )

    monkeypatch.setattr(
        itineraries, "rank_candidate_plans",
        lambda req, plans: {
            "ranked": [],
            "unscored": [],
            "excluded": []
        }
    )

    with TestClient(app) as client:
        response = client.post(
            "/itineraries/pipeline-stream",
            json={"request": request, "count": 2}
        )

    assert response.status_code == 200

    events = [
        json.loads(line)
        for line in response.text.splitlines()
        if line.strip()
    ]

    candidates = [
        event for event in events
        if event["type"] == "candidate"
    ]

    assert len(calls) == 2
    assert len(candidates) == 1
    assert events[-1]["type"] == "complete"

    result = events[-1]["result"]

    assert result["pipelineStatus"] == "PARTIAL"
    assert len(result["candidates"]) == 1

    assert result["candidates"][0]["planId"] == (
        candidates[0]["candidate"]["planId"]
    )

    codes = {
        warning["code"]
        for warning in result["warnings"]
    }

    assert "TIMEOUT" in codes
    assert "INSUFFICIENT_CANDIDATES" in codes


def test_stream_recovers_from_invalid_model_plans_without_faking_candidates(monkeypatch):
    """Invalid schema/grounding attempts get a bounded extra budget, not duplicates."""
    from app.services.ai.freemodel_client import AIError

    request = {"durationDays": 3}
    monkeypatch.setattr(
        itineraries, "validate_travel_request",
        lambda x: type("R", (), {"model_dump": lambda self, **kw: request})()
    )
    monkeypatch.setattr(
        "app.services.planning_service._load_planning_dataset", lambda req: {}
    )
    calls = []
    lock = Lock()

    def generate(req, ds, previous_plans=None, max_retries=None,
                 repair_invalid=False, theme_hint=None, prepared_context=None):
        with lock:
            calls.append(1)
            attempt = len(calls)
        if attempt <= 9:
            raise AIError("INVALID_PLAN", "Repair failed validation", 422,
                          ["days.0: invalid schedule"])
        number = attempt - 9
        return {
            "planId": f"recovered-{number}",
            "theme": f"theme-{number}",
            "days": [
                {"dayNumber": n, "activities": [
                    {"placeId": f"place-{number}-{n}-{i}"} for i in range(4)
                ]}
                for n in range(1, 4)
            ],
        }

    monkeypatch.setattr(itineraries, "generate_candidate", generate)
    monkeypatch.setattr(
        "app.services.ai.itinerary_generator._candidate_signature",
        lambda plan: plan["planId"]
    )
    monkeypatch.setattr(
        itineraries, "evaluate_plan",
        lambda req, plan: {"status": "FEASIBLE"}
    )
    monkeypatch.setattr(
        itineraries, "rank_candidate_plans",
        lambda req, plans: {"ranked": [], "unscored": [], "excluded": []}
    )
    with TestClient(app) as client:
        response = client.post(
            "/itineraries/pipeline-stream",
            json={"request": request, "count": 3}
        )
    events = [json.loads(line) for line in response.text.splitlines()]
    result = events[-1]["result"]
    assert len(calls) == 12
    assert len(result["candidates"]) == 3
    assert result["pipelineStatus"] == "COMPLETE"
    assert len({c["planId"] for c in result["candidates"]}) == 3
