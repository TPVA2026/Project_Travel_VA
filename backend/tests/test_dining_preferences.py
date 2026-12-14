"""Regression tests for TPVA-131."""

from app.services.ai.context_builder import _rank_places


class Place:
    def __init__(self, place_id, name):
        self.id = place_id
        self.name = name

    def model_dump(self, **kwargs):
        return {
            "id": self.id,
            "name": self.name,
        }


def make_places():
    return [
        Place("A", "Quán hải sản"),
        Place("B", "Quán bún bò"),
        Place("C", "Quán cơm"),
    ]


def test_preferred_dining():
    request = {
        "preferences": {
            "dining": {
                "preferred": ["bún bò"],
                "avoid": [],
            }
        }
    }

    ranked = _rank_places(make_places(), request, is_dining=True)

    assert ranked[0].id == "B"


def test_avoid_dining():
    request = {
        "preferences": {
            "dining": {
                "preferred": [],
                "avoid": ["hải sản"],
            }
        }
    }

    ranked = _rank_places(make_places(), request, is_dining=True)

    assert ranked[-1].id == "A"


def test_avoid_overrides_preferred():
    request = {
        "preferences": {
            "dining": {
                "preferred": ["hải sản"],
                "avoid": ["hải sản"],
            }
        }
    }

    ranked = _rank_places(make_places(), request, is_dining=True)

    assert ranked[-1].id == "A"


def test_legacy_dining_likes():
    request = {
        "dining": {
            "likes": ["bún bò"],
            "avoid": [],
        }
    }

    ranked = _rank_places(make_places(), request, is_dining=True)

    assert ranked[0].id == "B"


def test_empty_dining():
    request = {
        "preferences": {
            "dining": None
        }
    }

    ranked = _rank_places(make_places(), request, is_dining=True)

    assert [p.id for p in ranked] == ["A", "B", "C"]


def test_dining_preferences_do_not_affect_attractions():
    request = {
        "preferences": {
            "dining": {
                "preferred": ["bún bò"],
                "avoid": ["hải sản"],
            }
        }
    }

    ranked = _rank_places(make_places(), request)

    assert [p.id for p in ranked] == ["A", "B", "C"]


def test_standard_dining_overrides_legacy():
    request = {
        "preferences": {
            "dining": {
                "preferred": ["bún bò"],
                "avoid": [],
            }
        },
        "dining": {
            "likes": ["hải sản"],
            "avoid": ["bún bò"],
        },
    }

    ranked = _rank_places(
        make_places(), request, is_dining=True
    )

    assert ranked[0].id == "B"


def test_legacy_avoid():
    request = {
        "dining": {
            "likes": [],
            "avoid": ["hải sản"],
        }
    }

    ranked = _rank_places(
        make_places(), request, is_dining=True
    )

    assert ranked[-1].id == "A"


def test_build_context_dining_preferences():
    import copy
    import json
    from pathlib import Path
    from app.services.ai.context_builder import build_context

    fixtures = Path(__file__).parent / "fixtures"

    dataset = json.loads(
        (fixtures / "generation_dataset.json").read_text()
    )

    request = json.loads(
        (fixtures / "travel_request.json").read_text()
    )

    for place in dataset["attractions"] + dataset["dining"]:
        place["destinationId"] = "DN"

    assert len(dataset["dining"]) >= 2

    preferred_id = dataset["dining"][1]["id"]
    avoided_id = dataset["dining"][0]["id"]

    dataset["dining"][1]["name"] = "Quán bún bò"
    dataset["dining"][0]["name"] = "Quán hải sản"

    request.pop("dining", None)

    request.setdefault("preferences", {})
    request["preferences"]["dining"] = {
        "preferred": [],
        "avoid": [],
    }

    baseline = build_context(request, dataset)

    updated = copy.deepcopy(request)
    updated["preferences"]["dining"] = {
        "preferred": ["bún bò"],
        "avoid": ["hải sản"],
    }

    context = build_context(updated, dataset)

    ids = [place["id"] for place in context["dining"]]

    assert preferred_id in ids
    assert avoided_id in ids
    assert ids.index(preferred_id) < ids.index(avoided_id)

    assert context["attractions"] == baseline["attractions"]

    assert set(ids) == {
        place["id"] for place in baseline["dining"]
    }
