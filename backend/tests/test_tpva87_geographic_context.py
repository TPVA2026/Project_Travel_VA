from copy import deepcopy

from app.services.ai.geographic_context import (
    build_geographic_groups,
)
from app.services.ai.prompt_templates import (
    build_prompt,
)


def make_context():
    attractions = [
        {"id": f"A{i}"} for i in range(8)
    ]

    dining = [
        {"id": f"R{i}"} for i in range(4)
    ]

    ids = [
        p["id"] for p in attractions + dining
    ]

    rows = [
        [a, b, 10, True]
        for a in ids
        for b in ids
        if a != b
    ]

    return {
        "attractions": attractions,
        "dining": dining,
        "planningTravelTimes": {
            "columns": [
                "from", "to", "durationMin", "estimated"
            ],
            "rows": rows,
        },
    }


def test_build_valid_groups():
    groups = build_geographic_groups(make_context())

    assert groups

    for group in groups:
        assert 4 <= len(group["attractionIds"]) <= 6
        assert 2 <= len(group["diningIds"]) <= 3
        assert group["anchorId"] in group["attractionIds"]
        assert group["maxAnchorTravelMin"] <= 30


def test_limit_group_count():
    groups = build_geographic_groups(make_context())

    assert len(groups) <= 6


def test_missing_routes():
    context = make_context()
    context["planningTravelTimes"]["rows"] = []

    assert build_geographic_groups(context) == []


def test_exclude_distant_places():
    context = make_context()

    for row in context["planningTravelTimes"]["rows"]:
        if "A7" in row[:2]:
            row[2] = 120

    groups = build_geographic_groups(context)

    assert groups

    assert all(
        "A7" not in g["attractionIds"]
        for g in groups
    )


def test_missing_reverse_routes():
    context = make_context()

    context["planningTravelTimes"]["rows"] = [
        row
        for row in context["planningTravelTimes"]["rows"]
        if row[0] < row[1]
    ]

    assert build_geographic_groups(context) == []


def test_preserve_original_context():
    context = make_context()
    original = deepcopy(context)

    build_geographic_groups(context)

    assert context == original


def test_geographic_groups_are_unique():
    groups = build_geographic_groups(make_context())

    signatures = {
        (
            frozenset(g["attractionIds"]),
            frozenset(g["diningIds"]),
        )
        for g in groups
    }

    assert len(signatures) == len(groups)


def test_include_groups_in_prompt():
    context = make_context()

    context["geographicGroups"] = (
        build_geographic_groups(context)
    )

    prompt = build_prompt(
        {"durationDays": 3},
        context,
        compact_dataset=True,
    )

    assert '"geographicGroups"' in prompt
    assert '"anchorId"' in prompt
    assert '"maxAnchorTravelMin"' in prompt


def test_geographic_groups_reject_far_apart_stops_under_same_anchor():
    context = make_context()
    # A0 appears 10 minutes from every stop, but A1 and A2 are
    # three hours apart. An anchor-only group could wrongly include both.
    for row in context["planningTravelTimes"]["rows"]:
        if set(row[:2]) == {"A1", "A2"}:
            row[2] = 180

    groups = build_geographic_groups(context)
    assert groups
    for group in groups:
        all_stops = group["attractionIds"] + group["diningIds"]
        assert not ("A1" in all_stops and "A2" in all_stops)


def test_geographic_groups_do_not_infer_missing_pairwise_route():
    context = make_context()
    context["planningTravelTimes"]["rows"] = [
        row
        for row in context["planningTravelTimes"]["rows"]
        if not (row[0] == "A1" and row[1] == "A2")
    ]
    groups = build_geographic_groups(context)
    for group in groups:
        all_stops = group["attractionIds"] + group["diningIds"]
        assert not ("A1" in all_stops and "A2" in all_stops)


def test_prompt_warns_against_cross_region_transfers():
    prompt = build_prompt(
        {"durationDays": 3}, make_context(), compact_dataset=True
    )
    assert "do not mix far-apart regions" in prompt
    assert "ACTUAL directed" in prompt
    assert "168 minutes" in prompt
    assert "rebuild the day" in prompt
