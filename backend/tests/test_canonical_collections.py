import json
import pytest
from app.services.data_service import ATTRACTION_FILES, DATA_DIR, load_dataset, _load_destination_collections
from app.services.ai.context_builder import build_context


def test_four_collections_have_unique_ids_and_valid_relationships():
    dataset = load_dataset()
    assert len(dataset["destinations"]) == 11
    destinations = {d["id"] for d in dataset["destinations"]}
    assert len(destinations) == 11
    seen = set()
    for key in ("attractions", "dining", "hotels"):
        for place in dataset[key]:
            assert place["destinationId"] in destinations
            assert place["id"] not in seen
            seen.add(place["id"])


def test_destination_folders_are_complete_and_correctly_partitioned():
    destinations = json.loads((DATA_DIR / "destinations.json").read_text(encoding="utf-8"))
    folders = {d["id"]: d["dataFolder"] for d in destinations}
    assert folders["H"] == "Hue"
    assert folders["NT"] == "NhaTrang"
    assert folders["VN_48"] == "DaNang"
    assert len(set(folders.values())) == 11
    for destination in destinations:
        folder = DATA_DIR / destination["dataFolder"]
        assert {f.name for f in folder.iterdir()} == {"attractions", "restaurants.json", "accomodation.json", "transport.json"}
        assert {f.name for f in (folder / "attractions").iterdir()} == {
            "sightseeing.json", "culture.json", "nature.json", "relaxation.json"
        }
        assert isinstance(json.loads((folder / "transport.json").read_text(encoding="utf-8")), list)
        for file in (folder / name for name in (*ATTRACTION_FILES, "restaurants.json", "accomodation.json")):
            rows = json.loads(file.read_text(encoding="utf-8"))
            assert isinstance(rows, list)
            assert all(p["destinationId"] == destination["id"] for p in rows)
    for old in ("attractions.json", "restaurants.json", "accommodations.json"):
        assert not (DATA_DIR / old).exists()


def test_matrix_source_references_resolve_to_destination_files():
    for leg in load_dataset()["travel_matrix"]:
        reference = leg.get("sourceReference")
        if reference:
            relative = reference["file"].removeprefix("backend/app/data/")
            records = json.loads((DATA_DIR / relative).read_text(encoding="utf-8"))
            assert any(p["id"] == reference["recordId"] for p in records)


def test_loader_rejects_misplaced_records_and_unsafe_folder_names(tmp_path, monkeypatch):
    from app.services import data_service
    monkeypatch.setattr(data_service, "DATA_DIR", tmp_path)
    folder = tmp_path / "Hue"
    (folder / "attractions").mkdir(parents=True)
    (folder / "attractions/sightseeing.json").write_text(json.dumps([{"id": "a", "destinationId": "NT"}]))
    with pytest.raises(ValueError, match="misplaced"):
        _load_destination_collections([{"id": "H", "dataFolder": "Hue"}])
    with pytest.raises(ValueError, match="folder"):
        _load_destination_collections([{"id": "H", "dataFolder": "../archive"}])


def test_every_imported_place_id_is_preserved():
    archive = DATA_DIR / "archive/legacy-20261112"
    original = json.loads((archive / "opentripmap_vietnam.json").read_text(encoding="utf-8"))
    dataset = load_dataset()
    current = {p["id"] for p in dataset["attractions"]}
    # Only destinations still in destinations.json keep their places; NT was VN_56.
    kept = {d["id"] for d in dataset["destinations"]} | {"VN_56"}
    imported = {p["id"] for p in original["attractions"] if p["destinationId"] in kept}

    # M2 deliberately curated these 12 Lam Dong OpenTripMap records out in
    # commit cf70d8481 (2026-12-15). Some are misleading classifications
    # (e.g. a petrol station listed as a museum), duplicate waterfall/landmark
    # representations, or placeholders. The archived snapshot is provenance,
    # not an unconditional mandate to expose every original raw record.
    curated_out = {
        "OTM_VN_68_N4661290789",  # snack shop categorized as museum
        "OTM_VN_68_N4817287024",  # petrol station categorized as museum
        "OTM_VN_68_N6147212485",  # generic waterfall
        "OTM_VN_68_N6438221484",  # generic waterfall
        "OTM_VN_68_N4961718824",  # legacy Pongour representation
        "OTM_VN_68_N1164597191",  # legacy Datanla representation
        "OTM_VN_68_N1152350177",  # legacy Cam Ly representation
        "OTM_VN_68_N5532420621",  # legacy Crazy House entry
        "OTM_VN_68_N1160978742",  # legacy Valley of Love entry
        "OTM_VN_68_N4701301589",  # alternate Cam Ly representation
        "OTM_VN_68_N5872808085",  # legacy Xuan Huong Lake entry
        "OTM_VN_68_N7019446390",  # legacy railway tunnel entry
    }
    # Exact-set check: no additional imported IDs may disappear unnoticed.
    assert imported - current == curated_out
    assert not curated_out & current
    assert not (DATA_DIR / "opentripmap_vietnam.json").exists()
    assert not (DATA_DIR / "hue_mvp_enrichment.json").exists()


def test_khanh_hoa_and_legacy_nha_trang_names_resolve_same_destination():
    dataset = load_dataset()
    for value in ("Nha Trang", "Khánh Hoà", "Khánh Hòa", "VN_56", "NT"):
        context = build_context({"preferences": {"destination": value}}, dataset)
        assert [d["id"] for d in context["destinations"]] == ["NT"]


def test_hue_supplemental_fields_are_in_canonical_collections():
    dataset = load_dataset()
    places = {p["id"]: p for key in ("attractions", "dining") for p in dataset[key]}
    for number in range(1, 11):
        assert places[f"ATTR_H_{number:02}"]["interestTags"]
        dining = places[f"REST_H_{number:02}"]
        assert dining["interestTags"]
        if dining.get("avgPricePerPersonVnd") is not None:
            from app.services.ai.planning_price import planning_price
            assert planning_price(dining, dining=True) is not None
    assert places["ATTR_H_02"]["priceVnd"] == 50000
    assert places["REST_H_04"]["priceRangeVnd"]["min"] == 15000
    assert places["REST_H_04"]["priceRangeVnd"]["status"] == "ESTIMATED"
    assert places["REST_H_02"]["openingHours"] == "08:00 - 19:00"
    # Planning-hour estimates are visible but must not become hard constraints.
    assert places["ATTR_H_06"]["openingHours"] == "07:00 - 17:00"
    assert places["ATTR_H_06"]["openingHoursEvidence"]["status"] == "ESTIMATED"
    assert "openingHours" in places["ATTR_H_06"]["unverifiedFields"]
    assert places["ATTR_H_06"]["recommendedVisitWindow"] == "08:00 - 16:00"


def test_hue_generation_context_uses_curated_places_only():
    context = build_context({"preferences": {"destination": "H"}}, load_dataset())
    assert len(context["attractions"]) == 10
    assert len(context["dining"]) == 10
    assert all(place["id"].startswith("ATTR_H_") for place in context["attractions"])


@pytest.mark.parametrize("selection,destination_id,folder", [
    ("Huế", "H", "Hue"), ("  HUE  ", "H", "Hue"),
    ("Nha Trang", "NT", "NhaTrang"), ("Khánh Hòa", "NT", "NhaTrang"),
    ("Đà Nẵng", "VN_48", "DaNang"), ("Da Nang", "VN_48", "DaNang"),
    ("Lao Cai", "VN_15", "LaoCai"), ("Quang Tri", "VN_44", "QuangTri"),
    ("Lam Dong", "VN_68", "LamDong"), ("An Giang", "VN_91", "AnGiang"),
])
def test_destination_input_selects_places_from_the_correct_folder(selection, destination_id, folder):
    context = build_context({"preferences": {"destination": selection}}, load_dataset())
    assert [d["id"] for d in context["destinations"]] == [destination_id]
    assert context["destinations"][0]["dataFolder"] == folder
    for key, filenames in (("attractions", ATTRACTION_FILES), ("dining", ("restaurants.json",))):
        stored_ids = {
            place["id"]
            for filename in filenames
            for place in json.loads((DATA_DIR / folder / filename).read_text(encoding="utf-8"))
        }
        assert all(place["destinationId"] == destination_id and place["id"] in stored_ids
                   for place in context[key])
    if destination_id == "H":
        assert len(context["attractions"]) == len(context["dining"]) == 10


def test_planning_context_uses_matrix_estimates_not_legacy_place_distances():
    dataset = load_dataset()
    source = next(p for p in dataset["attractions"] if p["id"] == "ATTR_H_03")
    assert source["distancesToAttractions"]
    context = build_context({"preferences": {"destination": "H"}}, dataset)
    for place in context["attractions"] + context["dining"]:
        assert not {"distancesToAttractions", "distancesToRestaurants", "distanceFromCenter", "distanceKm"} & place.keys()
    # Estimated matrix legs keep their numbers so the model leaves enough travel time.
    assert context["travelMatrix"]
    assert all(leg["verificationStatus"] == "estimated" and leg["durationMin"] is not None
               for leg in context["travelMatrix"])
    assert source["distancesToAttractions"]  # Source evidence remains intact.
