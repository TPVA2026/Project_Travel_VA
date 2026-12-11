from app.services.ai.prompt_templates import (
    theme_place_preferences,
)


def test_theme_uses_otm_kinds():
    dataset = {
        "attractions": [
            {"id": "A", "name": "Place A", "kinds": "nature"},
            {"id": "B", "name": "Place B", "kinds": "history"},
        ],
        "dining": [],
    }

    result = theme_place_preferences(dataset, "Nature")

    assert result["preferredAttractionIds"] == ["A"]


def test_theme_uses_otm_intro():
    dataset = {
        "attractions": [
            {"id": "A", "intro": "A peaceful garden"},
            {"id": "B", "intro": "Historic building"},
        ],
        "dining": [],
    }

    result = theme_place_preferences(dataset, "Nature")

    assert result["preferredAttractionIds"] == ["A"]


def test_custom_attraction_limit():
    dataset = {
        "attractions": [
            {"id": f"A{i}", "name": "Nature park"}
            for i in range(20)
        ],
        "dining": [],
    }

    result = theme_place_preferences(
        dataset,
        "Nature",
        attraction_limit=12,
    )

    assert len(result["preferredAttractionIds"]) == 12


def test_include_unmatched_as_fallback():
    dataset = {
        "attractions": [
            {"id": "A", "name": "Nature park"},
            {"id": "B", "name": "Historic palace"},
        ],
        "dining": [],
    }

    result = theme_place_preferences(
        dataset,
        "Nature",
        include_unmatched=True,
    )

    assert result["preferredAttractionIds"] == ["A", "B"]


def test_custom_dining_limit():
    dataset = {
        "attractions": [],
        "dining": [
            {"id": f"R{i}", "name": "Local restaurant"}
            for i in range(10)
        ],
    }

    result = theme_place_preferences(
        dataset,
        "Local lifestyle",
        dining_limit=8,
    )

    assert len(result["preferredDiningIds"]) == 8


def test_default_limits_preserved():
    dataset = {
        "attractions": [
            {"id": f"A{i}", "name": "Local market"}
            for i in range(20)
        ],
        "dining": [
            {"id": f"R{i}", "name": "Local restaurant"}
            for i in range(10)
        ],
    }

    result = theme_place_preferences(
        dataset,
        "Local lifestyle",
    )

    assert len(result["preferredAttractionIds"]) == 6
    assert len(result["preferredDiningIds"]) == 4
