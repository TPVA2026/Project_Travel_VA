from fastapi.testclient import TestClient
import pytest

from app.main import app
from app.services.budget_suggestion_service import suggest_trip_budget

client = TestClient(app)


def _assert_valid_suggestion_shape(payload: dict):
    assert payload["currency"] == "VND"
    tiers = payload["tiers"]
    assert [t["id"] for t in tiers] == ["economical", "suggested", "comfortable"]
    amounts = [t["amountVnd"] for t in tiers]
    assert amounts[0] >= 1_000_000
    assert amounts[0] < amounts[1] < amounts[2]
    assert all(a % 1_000_000 == 0 for a in amounts)
    assert payload["minAmountVnd"] == amounts[0]
    assert payload["recommendedAmountVnd"] == amounts[1]
    assert payload["maxAmountVnd"] == amounts[2]
    for tier in tiers:
        assert tier["label"]
        assert tier["perPersonVnd"] == round(tier["amountVnd"] / payload["travelers"])


@pytest.mark.parametrize("dest", ["Hue", "Huế", "H"])
def test_hue_uses_dataset_basis_and_ascending_million_tiers(dest):
    res = suggest_trip_budget(
        destination=dest,
        departure="Hanoi",
        duration_days=2,
        travelers=2,
    )
    assert res["basis"] == "dataset"
    assert res["destinationId"] == "H"
    assert res["durationDays"] == 2
    assert res["travelers"] == 2
    assert res["note"] == "Estimated from verified local hotel, dining, ticket & transit data"
    _assert_valid_suggestion_shape(res)


def test_hue_scales_with_duration_and_travelers():
    short_small = suggest_trip_budget(destination="Hue", departure="Hanoi", duration_days=2, travelers=2)
    longer = suggest_trip_budget(destination="Hue", departure="Hanoi", duration_days=5, travelers=2)
    larger_group = suggest_trip_budget(destination="Hue", departure="Hanoi", duration_days=2, travelers=6)

    assert longer["recommendedAmountVnd"] > short_small["recommendedAmountVnd"]
    assert larger_group["recommendedAmountVnd"] > short_small["recommendedAmountVnd"]
    _assert_valid_suggestion_shape(longer)
    _assert_valid_suggestion_shape(larger_group)


def test_hue_departure_matching_and_fallback():
    local = suggest_trip_budget(destination="Hue", departure="Huế", duration_days=2, travelers=2)
    from_hanoi = suggest_trip_budget(destination="Hue", departure="Hà Nội", duration_days=2, travelers=2)
    from_unlisted = suggest_trip_budget(destination="Hue", departure="Hai Phong", duration_days=2, travelers=2)

    assert from_hanoi["recommendedAmountVnd"] > local["recommendedAmountVnd"]
    assert from_unlisted["recommendedAmountVnd"] > local["recommendedAmountVnd"]
    _assert_valid_suggestion_shape(local)
    _assert_valid_suggestion_shape(from_unlisted)


@pytest.mark.parametrize("dest,expected_id", [(None, None), ("UnknownCity", None)])
def test_reference_band_for_missing_or_empty_price_datasets(dest, expected_id):
    res = suggest_trip_budget(
        destination=dest,
        departure="Ho Chi Minh City",
        duration_days=2,
        travelers=2,
    )
    assert res["basis"] == "reference_band"
    assert res["destinationId"] == expected_id
    assert res["note"] == "Reference domestic range — local hotel/meal dataset prices pending"
    _assert_valid_suggestion_shape(res)


def test_danang_uses_dataset_when_prices_exist():
    res = suggest_trip_budget(destination="Đà Nẵng", departure="Ho Chi Minh City", duration_days=2, travelers=2)
    assert res["basis"] == "dataset"
    assert res["destinationId"] == "VN_48"
    _assert_valid_suggestion_shape(res)


def test_reference_band_adds_intercity_only_when_departure_and_destination_differ(monkeypatch):
    monkeypatch.setattr("app.services.budget_suggestion_service.load_dataset", lambda **_: {})
    same_city = suggest_trip_budget(destination="Da Nang", departure="Da Nang", duration_days=2, travelers=2)
    diff_city = suggest_trip_budget(destination="Da Nang", departure="Hanoi", duration_days=2, travelers=2)

    assert same_city["basis"] == "reference_band"
    assert same_city["recommendedAmountVnd"] == 5_000_000
    assert diff_city["recommendedAmountVnd"] == 7_000_000
    assert diff_city["recommendedAmountVnd"] > same_city["recommendedAmountVnd"]


def test_suggest_trip_budget_clamps_duration_and_travelers():
    res = suggest_trip_budget(destination="Da Nang", duration_days=99, travelers=500)
    assert res["durationDays"] == 30
    assert res["travelers"] == 99

    low = suggest_trip_budget(destination=None, duration_days=0, travelers=0)
    assert low["durationDays"] == 1
    assert low["travelers"] == 1
    _assert_valid_suggestion_shape(low)


def test_budget_suggestion_http_endpoint_success():
    default_resp = client.get("/api/v1/requests/budget-suggestion")
    assert default_resp.status_code == 200
    default_body = default_resp.json()
    assert default_body["basis"] == "reference_band"
    assert default_body["durationDays"] == 2
    assert default_body["travelers"] == 2
    _assert_valid_suggestion_shape(default_body)

    hue_resp = client.get(
        "/api/v1/requests/budget-suggestion",
        params={"destination": "Huế", "departure": "Hà Nội", "durationDays": 3, "travelers": 4},
    )
    assert hue_resp.status_code == 200
    hue_body = hue_resp.json()
    assert hue_body["basis"] == "dataset"
    assert hue_body["destinationId"] == "H"
    assert hue_body["durationDays"] == 3
    assert hue_body["travelers"] == 4
    _assert_valid_suggestion_shape(hue_body)


@pytest.mark.parametrize(
    "params",
    [
        {"durationDays": 0},
        {"durationDays": 31},
        {"travelers": 0},
        {"travelers": 100},
    ],
)
def test_budget_suggestion_http_endpoint_rejects_out_of_range_params(params):
    resp = client.get("/api/v1/requests/budget-suggestion", params=params)
    assert resp.status_code == 422
