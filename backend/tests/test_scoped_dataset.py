"""Verify file access, rather than merely filtering a fully loaded dataset."""

import json
from compact_test_helpers import to_compact
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import data_service
from app.services.ai import itinerary_generator


def watch_hue_files(monkeypatch):
    original = data_service._load
    opened = []

    def read(name):
        opened.append(name)
        if "/" in name:
            assert name.startswith("Hue/"), f"Read outside selected folder: {name}"
        return original(name)

    monkeypatch.setattr(data_service, "_load", read)
    return opened


@pytest.mark.parametrize("selection", ["H", "Huế", " hue "])
def test_selected_loader_reads_only_hue_and_preserves_place_and_route_evidence(monkeypatch, selection):
    full = data_service.load_dataset()
    opened = watch_hue_files(monkeypatch)
    scoped = data_service.load_dataset(selection)
    assert opened == ["destinations.json",
                      *(f"Hue/attractions/{group}.json" for group in
                        ("sightseeing", "culture", "nature", "relaxation")),
                      "Hue/restaurants.json", "Hue/accomodation.json", "Hue/transport.json", "travel_matrix.json"]
    for key in ("attractions", "dining", "hotels"):
        assert scoped[key] == [p for p in full[key] if p["destinationId"] == "H"]
    assert scoped["travel_matrix"] == full["travel_matrix"]  # Keep departure-route evidence.
    assert scoped["demoCostPolicy"] == full["demoCostPolicy"]
    assert len(scoped["destinations"]) == 1


@pytest.mark.parametrize("payload", [
    {}, {"preferences": {"destination": None}},
    {"preferences": {"destination": "unsupported"}, "preferredDestination": "H"},
    {"preferences": {"destination": "../archive"}},
])
def test_missing_or_unsupported_request_does_not_load_any_place_folder(monkeypatch, payload):
    opened = watch_hue_files(monkeypatch)
    assert data_service.load_dataset(request=payload)["attractions"] == []
    assert opened == ["destinations.json"]


def test_shared_routing_overlay_is_filtered_to_loaded_places(monkeypatch):
    opened = []
    original = data_service._load

    def read(name):
        opened.append(name)
        assert "/" not in name or name.startswith("DaNang/")
        return original(name)

    monkeypatch.setattr(data_service, "_load", read)
    dataset = data_service.load_dataset("Da Nang")
    assert [d["id"] for d in dataset["destinations"]] == ["VN_48"]
    assert all(p["destinationId"] == "VN_48" for p in dataset["attractions"])


def test_destination_list_and_validation_open_manifest_only(monkeypatch):
    opened = watch_hue_files(monkeypatch)
    client = TestClient(app)
    assert client.get("/api/v1/destinations").json()["total"] == 11
    assert opened == ["destinations.json"]


def test_generate_evaluate_rank_pipeline_and_place_names_never_read_other_folders(monkeypatch):
    fixture = json.loads((Path(__file__).parent / "fixtures/acceptance/hue_scenarios.json").read_text(encoding="utf-8"))
    body = next(s["body"] for s in fixture["scenarios"] if s["id"] == "S03_valid_3day_evaluate")

    # Four distinct sightseeing places per day.
    routes = [
        [3, 5, 8, 9],
        [1, 2, 4, 10],
        [6, 7, 8, 9],
    ]

    prices = {1: 150000, 2: 50000, 3: 200000}

    for day, route in zip(body["plan"]["days"], routes):
        day["activities"] = []
        day["travelLegs"] = []

        for i, number in enumerate(route):
            place_id = f"ATTR_H_{number:02d}"
            hour = 13 + i

            day["activities"].append({
                "activityId": f"d{day['dayNumber']}-a{i+1}",
                "placeId": place_id,
                "type": "sightseeing",
                "startTime": f"{hour:02d}:00",
                "endTime": f"{hour:02d}:30",
                "estimatedCostVnd": prices.get(number, 0),
                "costStatus": "UNVERIFIED",
                "reason": "Acceptance fixture",
            })

            if i > 0:
                day["travelLegs"].append({
                    "fromPlaceId": f"ATTR_H_{route[i-1]:02d}",
                    "toPlaceId": place_id,
                    "durationMin": None,
                    "distanceKm": None,
                })


    # Add two distinct dining places per day.
    meals = [
        ("REST_H_01", 50000, "REST_H_02", 50000),
        ("REST_H_08", 67500, "REST_H_04", 50000),
        ("REST_H_04", 50000, "REST_H_01", 50000),
    ]

    for day, meal in zip(body["plan"]["days"], meals):
        lunch_id, lunch_price, dinner_id, dinner_price = meal
        number = day["dayNumber"]

        first = day["activities"][0]["placeId"]
        last = day["activities"][-1]["placeId"]

        day["activities"].insert(0, {
            "activityId": f"d{number}-lunch",
            "placeId": lunch_id,
            "type": "dining",
            "startTime": "11:00",
            "endTime": "12:00",
            "estimatedCostVnd": lunch_price,
            "costStatus": "UNVERIFIED",
            "reason": "Acceptance fixture lunch",
        })

        day["activities"].append({
            "activityId": f"d{number}-dinner",
            "placeId": dinner_id,
            "type": "dining",
            "startTime": "18:00",
            "endTime": "19:00",
            "estimatedCostVnd": dinner_price,
            "costStatus": "UNVERIFIED",
            "reason": "Acceptance fixture dinner",
        })

        day["travelLegs"].insert(0, {
            "fromPlaceId": lunch_id,
            "toPlaceId": first,
            "durationMin": None,
            "distanceKm": None,
        })

        day["travelLegs"].append({
            "fromPlaceId": last,
            "toPlaceId": dinner_id,
            "durationMin": None,
            "distanceKm": None,
        })

    # M3 requires a hotelId for every multi-day candidate when the destination
    # has hotel records. Use a real ID, without suppressing the validation rule.
    hotels = data_service.load_dataset("H")["hotels"]
    assert hotels
    body["plan"]["hotelId"] = hotels[0]["id"]

    monkeypatch.setattr(itinerary_generator, "request_text", Mock(return_value=json.dumps(to_compact(body["plan"]))))
    opened = watch_hue_files(monkeypatch)
    client = TestClient(app)
    assert client.post("/api/v1/requests/validate", json=body["request"]).status_code == 200
    assert opened == ["destinations.json"]
    for path, payload in [
        ("/itineraries/generate", body["request"]),
        ("/itineraries/evaluate", body),
        ("/itineraries/rank", {"request": body["request"], "plans": [body["plan"]]}),
        ("/itineraries/pipeline", {"request": body["request"], "count": 1}),
    ]:
        response = client.post(path, json=payload)
        assert response.status_code == 200, (path, response.json())
    metadata = client.get("/api/v1/places", params={"destination": "H", "ids": "ATTR_H_03"})
    assert metadata.json()["places"][0]["name"] == "Hue Imperial City"
    assert "Hue/attractions/culture.json" in opened
