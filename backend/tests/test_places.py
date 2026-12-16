from fastapi.testclient import TestClient

from app.api.places import _source_metadata
from app.main import app
from app.services.data_service import load_dataset

client = TestClient(app)


def test_place_names_come_from_destination_dataset_for_requested_ids_only():
    dataset = load_dataset()
    imported = next(p for p in dataset["attractions"] if p["destinationId"] == "VN_48")
    hotel = dataset["hotels"][0]
    ids = ["ATTR_H_03", "REST_H_05", imported["id"], hotel["id"], "UNKNOWN"]
    response = client.get("/api/v1/places", params=[("ids", i) for i in ids + ids])
    assert response.status_code == 200
    places = {p["id"]: p for p in response.json()["places"]}
    assert set(places) == set(ids) - {"UNKNOWN"}
    assert places["ATTR_H_03"]["name"] == "Hue Imperial City"
    assert places["REST_H_05"]["name"] == "Me Keo Hue Beef Noodle Soup"
    assert places[imported["id"]]["name"] == imported["name"]
    assert places[hotel["id"]]["name"] == hotel["name"]
    assert "distancesToAttractions" not in places["ATTR_H_03"]


def test_place_lookup_without_ids_does_not_return_entire_dataset():
    assert client.get("/api/v1/places").json() == {"places": []}


def test_place_lookup_returns_an_openable_source_per_place():
    dataset = load_dataset()
    hotel = next(h for h in dataset["hotels"] if h.get("sourceUrl"))
    ids = ["ATTR_H_03", "REST_H_03", hotel["id"]]

    response = client.get("/api/v1/places", params=[("ids", i) for i in ids])

    assert response.status_code == 200
    places = {p["id"]: p for p in response.json()["places"]}
    for place_id in ids:
        assert places[place_id]["sourceUrl"].startswith("https://")
        assert places[place_id]["source"]


def test_dining_catalog_never_returns_zero_or_below_the_planning_floor():
    response = client.get(
        "/api/v1/places",
        params={"destination": "H", "catalog": "true"},
    )

    assert response.status_code == 200
    places = {place["id"]: place for place in response.json()["places"]}
    for place_id in (f"REST_H_{number:02}" for number in range(1, 11)):
        place = places[place_id]
        assert place["priceVnd"] >= 50000
        assert place["planningPriceVnd"] >= 50000
    assert places["REST_H_04"]["costStatus"] == "UNVERIFIED"


def test_source_metadata_keeps_curated_urls_and_prefers_wikipedia_over_opentripmap():
    dataset = load_dataset()
    all_places = [
        place
        for collection in ("attractions", "dining", "hotels")
        for place in dataset.get(collection, [])
    ]
    by_id = {place["id"]: place for place in all_places}

    for curated_id in ("ATTR_H_01", "ATTR_H_03"):
        meta = _source_metadata(by_id[curated_id])
        assert "vinpearl.com" in (meta["sourceUrl"] or "")
        assert meta["source"] == "Vinpearl"

    response = client.get("/api/v1/places", params=[("ids", "ATTR_H_01"), ("ids", "ATTR_H_03")])
    assert response.status_code == 200
    api_places = {p["id"]: p for p in response.json()["places"]}
    assert "vinpearl.com" in api_places["ATTR_H_01"]["sourceUrl"]
    assert "vinpearl.com" in api_places["ATTR_H_03"]["sourceUrl"]

    for dest_id in ("VN_01", "VN_48"):
        otm_with_wiki = next(
            p
            for p in all_places
            if p.get("destinationId") == dest_id
            and "opentripmap.com" in str(p.get("sourceUrl") or "")
            and any("wikipedia.org" in str(src) for src in (p.get("introSources") or []))
        )
        meta = _source_metadata(otm_with_wiki)
        assert "wikipedia.org" in (meta["sourceUrl"] or "")
        assert meta["source"] == "Wikipedia"

    synthetic_otm = {
        "sourceUrl": "https://opentripmap.com/en/card/N123",
        "introSources": [
            "https://www.wikidata.org/wiki/Q123",
            "https://en.wikipedia.org/wiki/Sample_Landmark",
        ],
    }
    assert _source_metadata(synthetic_otm) == {
        "source": "Wikipedia",
        "sourceUrl": "https://en.wikipedia.org/wiki/Sample_Landmark",
    }

    fallback_non_osm = {
        "introSources": [
            "https://www.openstreetmap.org/node/12345",
            "https://vietnam.travel/things-to-do/sample",
        ],
    }
    assert _source_metadata(fallback_non_osm) == {
        "source": "vietnam.travel",
        "sourceUrl": "https://vietnam.travel/things-to-do/sample",
    }


