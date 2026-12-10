from app.algorithms.diversity import (
    jaccard,
    too_similar_to_any,
    TOO_SIMILAR_THRESHOLD,
)

from app.services.ai.itinerary_generator import (
    candidate_theme_hint,
    check_candidate_metadata,
    duplicate_candidate_theme,
)

from app.schemas.candidate_plan import CandidatePlan
from app.services.ai.prompt_templates import build_prompt


def make_plan(plan_id, theme, places):
    return {
        "planId": plan_id,
        "theme": theme,
        "differenceSummary": "Different selected experiences.",
        "days": [
            {
                "dayNumber": 1,
                "activities": [
                    {"placeId": place}
                    for place in places
                ],
            }
        ],
    }


def test_first_three_theme_directions_are_distinct():
    assert len({candidate_theme_hint(i) for i in range(3)}) == 3


def test_metadata_valid():
    plan = make_plan("p1", "Heritage", ["A"])
    assert check_candidate_metadata(plan) == []


def test_metadata_missing():
    assert len(check_candidate_metadata({})) == 2


def test_metadata_blank():
    plan = {
        "theme": "   ",
        "differenceSummary": "",
    }
    assert len(check_candidate_metadata(plan)) == 2


def test_duplicate_theme_ignores_case_and_spaces():
    a = make_plan("p1", "Local Culture", ["A"])
    b = make_plan("p2", " local  CULTURE ", ["B"])

    assert duplicate_candidate_theme(b, [a])


def test_distinct_themes():
    a = make_plan("p1", "Heritage", ["A"])
    b = make_plan("p2", "Nature", ["B"])

    assert not duplicate_candidate_theme(b, [a])


def test_reordered_places_are_still_duplicates():
    a = make_plan("p1", "Heritage", ["A", "B", "C", "D"])
    b = make_plan("p2", "Nature", ["D", "C", "B", "A"])

    assert too_similar_to_any(b, [a])


def test_overlap_above_threshold():
    a = make_plan("p1", "Heritage", ["A", "B", "C", "D", "E"])
    b = make_plan("p2", "Nature", ["A", "B", "C", "D", "F"])

    assert too_similar_to_any(b, [a])


def test_exact_threshold_is_rejected():
    a = make_plan("p1", "Heritage", ["A", "B", "C", "D"])
    b = make_plan("p2", "Nature", ["A", "B", "C", "E"])

    assert jaccard(
        ["A", "B", "C", "D"],
        ["A", "B", "C", "E"],
    ) == TOO_SIMILAR_THRESHOLD

    assert too_similar_to_any(b, [a])


def test_distinct_place_sets_are_accepted():
    a = make_plan("p1", "Heritage", ["A", "B", "C", "D"])
    b = make_plan("p2", "Nature", ["A", "E", "F", "G"])

    assert not too_similar_to_any(b, [a])


def test_schema_supports_new_metadata():
    assert "theme" in CandidatePlan.model_fields
    assert "differenceSummary" in CandidatePlan.model_fields


def test_prompt_contains_theme_direction():
    prompt = build_prompt(
        {},
        {},
        theme_hint="Nature and relaxation",
    )

    assert "CANDIDATE_THEME_DIRECTION" in prompt
    assert "Nature and relaxation" in prompt


def test_stream_regenerates_similar_candidates(monkeypatch):
    import json
    from threading import Lock
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api import itineraries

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

    plans = [
        make_plan("p1", "Heritage", ["A", "B", "C", "D"]),
        make_plan("p2", "Culture", ["D", "C", "B", "A"]),
        make_plan("p3", "Nature", ["E", "F", "G", "H"]),
        make_plan("p4", "Relaxation", ["I", "J", "K", "L"]),
    ]

    calls = []
    lock = Lock()

    def generate(req, ds, **kwargs):
        with lock:
            index = len(calls)
            calls.append(kwargs.get("theme_hint"))

        return plans[index]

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

    assert events[-1]["type"] == "complete"

    result = events[-1]["result"]

    assert len(calls) == 4
    assert len(set(calls)) == 4
    assert len(result["candidates"]) == 3
    assert result["pipelineStatus"] == "COMPLETE"
    assert result["diversity"]["tooSimilar"] is False
    assert result["warnings"] == []


def test_non_streaming_rejects_duplicate_theme(monkeypatch):
    from app.services.ai import itinerary_generator as generator

    plans = [
        make_plan("p1", "Heritage", ["A", "B", "C", "D"]),
        make_plan("p2", " heritage ", ["E", "F", "G", "H"]),
        make_plan("p3", "Nature", ["I", "J", "K", "L"]),
        make_plan("p4", "Local Food", ["M", "N", "O", "P"]),
    ]

    calls = []

    def fake_generate(request, dataset, **kwargs):
        index = len(calls)
        calls.append(kwargs.get("theme_hint"))
        return plans[index]

    monkeypatch.setattr(
        generator, "generate_candidate", fake_generate
    )

    monkeypatch.setattr(
        generator,
        "_candidate_signature",
        lambda plan: plan["planId"]
    )

    result = generator.generate_candidates(
        {}, dataset={}, count=3
    )

    assert len(calls) == 4
    assert len(set(calls)) == 4
    assert len(result) == 3

    assert [p["planId"] for p in result] == [
        "p1", "p3", "p4"
    ]


def test_compact_travel_matrix_preserves_all_values():
    from app.services.ai.prompt_templates import _compact_travel_matrix

    legs = [
        {
            "from": "A",
            "to": "B",
            "durationMin": 15,
            "distanceKm": 4.5,
        },
        {
            "from": "B",
            "to": "A",
            "durationMin": 20,
            "distanceKm": 4.5,
        },
    ]

    table = _compact_travel_matrix(legs)

    restored = [
        dict(zip(table["columns"], row))
        for row in table["rows"]
    ]

    assert restored == legs


def test_compact_travel_matrix_preserves_null():
    from app.services.ai.prompt_templates import _compact_travel_matrix

    legs = [{
        "from": "A",
        "to": "B",
        "durationMin": None,
        "distanceKm": 3.5,
    }]

    table = _compact_travel_matrix(legs)

    assert table["rows"] == [
        ["A", "B", None, 3.5]
    ]


def test_compact_travel_matrix_empty():
    from app.services.ai.prompt_templates import _compact_travel_matrix

    table = _compact_travel_matrix([])

    assert table["columns"] == [
        "from", "to", "durationMin", "distanceKm"
    ]

    assert table["rows"] == []


def test_compact_travel_matrix_fallback():
    from app.services.ai.prompt_templates import _compact_travel_matrix

    legs = [{
        "from": "A",
        "to": "B",
        "durationMin": 15,
    }]

    assert _compact_travel_matrix(legs) == legs


def test_theme_preferences_match_heritage_variant_1():
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    dataset = {
        "attractions": [
            {"id": "A", "name": "Riverside Park"},
            {"id": "B", "name": "Imperial Palace"},
            {"id": "C", "name": "Royal Tomb"},
        ]
    }

    result = theme_place_preferences(
        dataset, "Heritage and history"
    )

    assert result["preferredAttractionIds"][:2] == ["B", "C"]


def test_theme_preferences_match_nature_variant_1():
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    dataset = {
        "attractions": [
            {"id": "A", "name": "Imperial Palace"},
            {"id": "B", "name": "Riverside Garden"},
            {"id": "C", "name": "Nature Park"},
        ]
    }

    result = theme_place_preferences(
        dataset, "Nature and relaxation"
    )

    assert set(
        result["preferredAttractionIds"][:2]
    ) == {"B", "C"}


def test_theme_preferences_prioritize_less_used_variant_1():
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    dataset = {
        "attractions": [
            {"id": "A", "name": "Palace"},
            {"id": "B", "name": "Palace"},
        ]
    }

    previous = [{
        "days": [{
            "activities": [{"placeId": "A"}]
        }]
    }]

    result = theme_place_preferences(
        dataset, "Heritage", previous
    )

    assert result["preferredAttractionIds"] == ["B", "A"]


def test_theme_preferences_preserve_dataset_variant_1():
    from copy import deepcopy
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    dataset = {
        "attractions": [
            {"id": "A", "name": "Palace"},
            {"id": "B", "name": "Garden"},
        ],
        "dining": [
            {"id": "D", "name": "Local Restaurant"}
        ],
    }

    original = deepcopy(dataset)

    theme_place_preferences(dataset, "Heritage")

    assert dataset == original


def test_theme_preferences_empty_dataset_variant_1():
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    result = theme_place_preferences({}, "Nature")

    assert result == {
        "preferredAttractionIds": [],
        "preferredDiningIds": [],
    }


def test_theme_preferences_in_prompt_variant_1():
    from app.services.ai.prompt_templates import build_prompt

    dataset = {
        "attractions": [
            {"id": "A", "name": "Imperial Palace"},
        ],
    }

    prompt = build_prompt(
        {},
        dataset,
        theme_hint="Heritage and history",
    )

    assert "THEME_PLACE_PREFERENCES:" in prompt
    assert '"preferredAttractionIds":["A"]' in prompt
    assert "Do not restrict" in prompt


def test_theme_preferences_match_heritage():
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    dataset = {
        "attractions": [
            {"id": "A", "name": "Riverside Park"},
            {"id": "B", "name": "Imperial Palace"},
            {"id": "C", "name": "Royal Tomb"},
        ]
    }

    result = theme_place_preferences(
        dataset, "Heritage and history"
    )

    assert result["preferredAttractionIds"][:2] == ["B", "C"]


def test_theme_preferences_match_nature():
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    dataset = {
        "attractions": [
            {"id": "A", "name": "Imperial Palace"},
            {"id": "B", "name": "Riverside Garden"},
            {"id": "C", "name": "Nature Park"},
        ]
    }

    result = theme_place_preferences(
        dataset, "Nature and relaxation"
    )

    assert set(
        result["preferredAttractionIds"][:2]
    ) == {"B", "C"}


def test_theme_preferences_prioritize_less_used():
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    dataset = {
        "attractions": [
            {"id": "A", "name": "Palace"},
            {"id": "B", "name": "Palace"},
        ]
    }

    previous = [{
        "days": [{
            "activities": [{"placeId": "A"}]
        }]
    }]

    result = theme_place_preferences(
        dataset, "Heritage", previous
    )

    assert result["preferredAttractionIds"] == ["B", "A"]


def test_theme_preferences_preserve_dataset():
    from copy import deepcopy
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    dataset = {
        "attractions": [
            {"id": "A", "name": "Palace"},
            {"id": "B", "name": "Garden"},
        ],
        "dining": [
            {"id": "D", "name": "Local Restaurant"}
        ],
    }

    original = deepcopy(dataset)

    theme_place_preferences(dataset, "Heritage")

    assert dataset == original


def test_theme_preferences_empty_dataset():
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    result = theme_place_preferences({}, "Nature")

    assert result == {
        "preferredAttractionIds": [],
        "preferredDiningIds": [],
    }


def test_theme_preferences_in_prompt():
    from app.services.ai.prompt_templates import build_prompt

    dataset = {
        "attractions": [
            {"id": "A", "name": "Imperial Palace"},
        ],
    }

    prompt = build_prompt(
        {},
        dataset,
        theme_hint="Heritage and history",
    )

    assert "THEME_PLACE_PREFERENCES:" in prompt
    assert '"preferredAttractionIds":["A"]' in prompt
    assert "Do not restrict" in prompt


def test_theme_preferences_exclude_unmatched_places():
    from app.services.ai.prompt_templates import (
        theme_place_preferences,
    )

    dataset = {
        "attractions": [
            {"id": "A", "name": "Imperial Palace"},
            {"id": "B", "name": "Royal Tomb"},
            {"id": "C", "name": "Nature Park"},
        ]
    }

    result = theme_place_preferences(dataset, "Heritage")

    assert result["preferredAttractionIds"] == ["A", "B"]
    assert len(dataset["attractions"]) == 3
