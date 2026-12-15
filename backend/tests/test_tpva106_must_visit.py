import pytest

from app.services.ai.must_visit import resolve_must_visits
from app.services.ai.context_builder import build_context
from app.services.ai.prompt_templates import build_prompt
from app.services.data_service import load_dataset


LAKE_ID = "OTM_VN_68_N6861462190"

PLACES = [
    {"id": LAKE_ID, "name": "Xuan Huong Lake"},
    {"id": "ATTR_02", "name": "Chùa Thiên Mụ"},
]


@pytest.mark.parametrize("notes", [
    "Muốn đi Hồ Xuân Hương",
    "Muon di Ho Xuan Huong",
    "Must visit Xuan Huong Lake",
])
def test_recognizes_lake_alias(notes):
    ids, warnings = resolve_must_visits(
        {"additionalRequirements": notes},
        PLACES,
    )

    assert ids == [LAKE_ID]
    assert warnings == []


def test_multiple_places():
    ids, warnings = resolve_must_visits(
        {
            "additionalRequirements":
                "Muốn đi Hồ Xuân Hương và Chùa Thiên Mụ"
        },
        PLACES,
    )

    assert ids == [LAKE_ID, "ATTR_02"]
    assert warnings == []


def test_unknown_place():
    ids, warnings = resolve_must_visits(
        {
            "additionalRequirements":
                "Muốn đi Địa Điểm Không Tồn Tại"
        },
        PLACES,
    )

    assert ids == []
    assert any(
        warning["code"] == "MUST_VISIT_NO_DATA"
        for warning in warnings
    )


def test_duplicate_request():
    ids, warnings = resolve_must_visits(
        {
            "additionalRequirements":
                "Muốn đi Hồ Xuân Hương, muốn đi Hồ Xuân Hương"
        },
        PLACES,
    )

    assert ids == [LAKE_ID]
    assert any(
        warning["code"] == "DUPLICATE_MUST_VISIT"
        for warning in warnings
    )


def test_no_notes():
    ids, warnings = resolve_must_visits({}, PLACES)

    assert ids == []
    assert warnings == []


def test_real_dataset_context_and_prompt():
    request = {
        "preferences": {"destination": "VN_68"},
        "durationDays": 2,
        "additionalRequirements": "Muốn đi Hồ Xuân Hương",
    }

    dataset = load_dataset(request=request)
    context = build_context(request, dataset)
    prompt = build_prompt(
        request,
        context,
        compact_dataset=True,
    )

    assert LAKE_ID in context["mustVisitPlaceIds"]
    assert any(
        place["id"] == LAKE_ID
        for place in context["attractions"]
    )
    assert "MUST_VISIT_REQUIREMENTS:" in prompt
    assert LAKE_ID in prompt


from app.services.ai.must_visit import check_must_visit_plan


def test_plan_contains_must_visit():
    plan = {
        "days": [{
            "activities": [{"placeId": LAKE_ID}]
        }]
    }

    assert check_must_visit_plan(plan, [LAKE_ID]) == []


def test_plan_missing_must_visit():
    plan = {
        "days": [{
            "activities": [{"placeId": "ATTR_02"}]
        }]
    }

    warnings = check_must_visit_plan(plan, [LAKE_ID])

    assert len(warnings) == 1
    assert warnings[0]["code"] == "MUST_VISIT_MISSING"


def test_plan_duplicates_must_visit():
    plan = {
        "days": [
            {"activities": [{"placeId": LAKE_ID}]},
            {"activities": [{"placeId": LAKE_ID}]},
        ]
    }

    warnings = check_must_visit_plan(plan, [LAKE_ID])

    assert len(warnings) == 1
    assert warnings[0]["code"] == "DUPLICATE_MUST_VISIT"


def test_must_visit_not_in_selected_destination():
    attractions = [
        {
            "id": LAKE_ID,
            "name": "Xuan Huong Lake",
            "destinationId": "VN_68",
        },
    ]

    destinations = [
        {"id": "VN_68", "name": "Lâm Đồng"},
        {"id": "VN_48", "name": "Đà Nẵng"},
    ]

    ids, warnings = resolve_must_visits(
        {
            "preferences": {"destination": "VN_48"},
            "additionalRequirements": "Muốn đi Hồ Xuân Hương",
        },
        attractions,
        destinations,
    )

    assert ids == []
    assert any(
        warning["code"] == "MUST_VISIT_NO_DATA"
        for warning in warnings
    )
