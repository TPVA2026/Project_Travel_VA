"""Fill missing prices with labelled estimates (run once from backend/).

Every value written here is an assistant estimate for typical 2026 prices,
not a quote. Each record gets priceStatus ESTIMATED, priceSourceType
"assistant_estimate", a priceBasis sentence and priceCheckedOn, so the cost
validator can count it as an estimate and the UI can say so.
Records that already have a price are never changed.

Usage: python scripts/fill_estimated_prices.py
"""

import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "app" / "data"
CHECKED_ON = "2026-12-08"
SOURCE_TYPE = "assistant_estimate"

# id -> (priceVnd, priceScope, basis)
ATTRACTIONS = {
    # Nha Trang
    "OTM_VN_56_N2288757828": (200000, "perPerson", "Typical adult entry ticket to the Yang Bay eco-park."),
    "OTM_VN_56_N6687335385": (350000, "perPerson", "Typical adult mud-bath package at Thap Ba."),
    "OTM_VN_56_N2705114995": (100000, "perPerson", "Typical adult entry ticket to the Ba Ho falls area."),
    "OTM_VN_56_N4172005092": (950000, "perPerson", "Typical adult day ticket including the sea crossing."),
    "OTM_VN_56_N4366139189": (350000, "perPerson", "Typical adult mud-bath package at I-Resort."),
    "ATTR_NT_VINPEARL_HARBOUR": (0, "perPerson", "Public harbour area; no entry ticket."),
    "ATTR_NT_DAM_MARKET": (0, "perPerson", "Public market; no entry ticket."),
    "OTM_NT_Q2942901": (0, "perPerson", "Working church; no entry ticket."),
    "ATTR_NT_NHA_HAT_DO": (700000, "perPerson", "Typical standard-seat show ticket."),
    "ATTR_NT_HON_TAM": (650000, "perPerson", "Typical island day package including the boat."),
    "ATTR_NT_HANG_HEO": (0, "perPerson", "Open coastal viewpoint; no entry ticket."),
    "ATTR_NT_ROBINSON": (300000, "perPerson", "Typical island entry with boat transfer."),
    "ATTR_NT_DAO_YEN": (300000, "perPerson", "Typical boat sightseeing ticket around the island."),
    "ATTR_NT_DIEP_SON": (450000, "perPerson", "Typical day tour price including the boat."),
    "ATTR_NT_VINH_SAN_HO": (300000, "perPerson", "Typical adult entry ticket including the boat."),
    "ATTR_NT_NHA_PHU": (450000, "perPerson", "Typical shared island-hopping tour price."),
    "ATTR_NT_HON_MUN": (450000, "perPerson", "Typical snorkelling tour price including the marine park fee."),
    "ATTR_NT_HON_MOT": (400000, "perPerson", "Typical shared island-hopping tour price."),
    "ATTR_NT_BAI_TAM_DOI": (100000, "perPerson", "Typical beach entry fee."),
    "ATTR_NT_DOC_LET": (30000, "perPerson", "Typical beach entry fee."),
    "ATTR_NT_BAI_DAI": (0, "perPerson", "Public beach; no entry ticket."),
    "ATTR_NT_BAI_TRANH": (100000, "perPerson", "Typical beach entry fee."),
    "ATTR_NT_HON_TAM_MUD": (400000, "perPerson", "Typical mud-bath package."),
    "ATTR_NT_KONG_FOREST": (150000, "perPerson", "Typical adult entry ticket."),
    "ATTR_NT_GALINA_MUD": (350000, "perPerson", "Typical mud-bath package."),
    # Quang Ninh
    "ATTR_QN_HA_LONG_NIGHT_MARKET": (0, "perPerson", "Public market; no entry ticket."),
    "ATTR_QN_HA_LONG_BAY": (500000, "perPerson", "Bay entrance fee plus a shared sightseeing-boat seat."),
    "ATTR_QN_SUNG_SOT": (290000, "perPerson", "Bay route entrance fee that covers the cave; overlaps with a Ha Long Bay ticket."),
    "ATTR_QN_TI_TOP": (290000, "perPerson", "Bay route entrance fee that covers the island; overlaps with a Ha Long Bay ticket."),
    "ATTR_QN_BAI_CHAY_BEACH": (0, "perPerson", "Public beach; no entry ticket."),
    "ATTR_QN_HON_GAI_BEACH": (0, "perPerson", "Public beach; no entry ticket."),
    "ATTR_QN_HA_LONG_FLOWER_PARK": (0, "perPerson", "Public park; no entry ticket."),
    # An Giang
    "OTM_VN_91_N5520336324": (200000, "group", "One hour of boat hire for the group (published 150,000-200,000 VND per boat per hour)."),
}

DINING = {
    "REST_H_01": (40000, "One rice-cake set per person (published about 35,000 VND)."),
    "REST_H_05": (50000, "One bowl of beef noodle soup per person."),
}

HOTELS = {
    # Hue
    "HOTEL_H_ROSALEEN_SUPERIOR": 650000, "ACCOM_H_01": 700000, "ACCOM_H_02": 550000,
    "ACCOM_H_03": 700000, "ACCOM_H_04": 900000, "ACCOM_H_05": 1200000, "ACCOM_H_06": 1300000,
    "ACCOM_H_07": 1300000, "ACCOM_H_08": 2000000, "ACCOM_H_09": 1800000, "ACCOM_H_10": 4500000,
    # Ho Chi Minh City
    "TPVA83_HOCHIMINH_TRAVELOKA_105A2A68FF5AB0": 600000, "TPVA83_HOCHIMINH_TRAVELOKA_6CA647DB526CB9": 450000,
    "TPVA83_HOCHIMINH_TRAVELOKA_984AB39177DC55": 550000, "TPVA83_HOCHIMINH_TRAVELOKA_840C162A26AA34": 800000,
    "TPVA83_HOCHIMINH_TRAVELOKA_E89FB5A27F32E2": 550000, "TPVA83_HOCHIMINH_TRAVELOKA_27FE294DFF4184": 500000,
    "TPVA83_HOCHIMINH_TRAVELOKA_0FDC40C323818D": 600000, "TPVA83_HOCHIMINH_TRAVELOKA_12A96359149B79": 900000,
    "TPVA83_HOCHIMINH_TRAVELOKA_A8EAD7ED995214": 600000, "TPVA83_HOCHIMINH_TRAVELOKA_2D620AE5C4B6D5": 900000,
    "TPVA83_HOCHIMINH_TRAVELOKA_A0A39107283789": 400000, "TPVA83_HOCHIMINH_TRAVELOKA_0DF0FF812AB9A0": 750000,
    "TPVA83_HOCHIMINH_TRAVELOKA_76FFD63FDADF50": 450000, "TPVA83_HOCHIMINH_TRAVELOKA_3B9480C02868BA": 700000,
    "TPVA83_HOCHIMINH_TRAVELOKA_123825B5436B18": 900000, "TPVA83_HOCHIMINH_TRAVELOKA_9D2F3C6C5901F4": 500000,
    "TPVA83_HOCHIMINH_TRAVELOKA_04EB69CB42221F": 700000, "TPVA83_HOCHIMINH_TRAVELOKA_D718D54F43B3C8": 1000000,
    "TPVA83_HOCHIMINH_TRAVELOKA_4B33CBDD6704DA": 900000, "TPVA83_HOCHIMINH_TRAVELOKA_77765BF1404366": 700000,
    # Ha Noi
    "TPVA83_HANOI_TRAVELOKA_5F0244EA42187A": 600000, "TPVA83_HANOI_TRAVELOKA_2104BCBA076D86": 650000,
    "TPVA83_HANOI_TRAVELOKA_57C51D7F383C86": 700000, "TPVA83_HANOI_TRAVELOKA_9FF07248262470": 900000,
    "TPVA83_HANOI_TRAVELOKA_1783D8D432B012": 750000, "TPVA83_HANOI_TRAVELOKA_941FC65F12BD8D": 450000,
    "TPVA83_HANOI_TRAVELOKA_EAAEE5F4ABBF0D": 700000, "TPVA83_HANOI_TRAVELOKA_F5AADB3599DD59": 800000,
    "TPVA83_HANOI_TRAVELOKA_3F7C8A9C4136E1": 600000, "TPVA83_HANOI_TRAVELOKA_3BA474BDD16511": 750000,
    "TPVA83_HANOI_TRAVELOKA_6D59DB14C00BA9": 900000, "TPVA83_HANOI_TRAVELOKA_930D85BD91877D": 900000,
    "TPVA83_HANOI_TRAVELOKA_46AAE3D77B47CF": 1000000, "TPVA83_HANOI_TRAVELOKA_60E4B23E7B3AE1": 500000,
    "TPVA83_HANOI_TRAVELOKA_54216EB56F8080": 600000, "TPVA83_HANOI_TRAVELOKA_C73A6A3C564CB6": 650000,
    "TPVA83_HANOI_TRAVELOKA_C08460962EF7BC": 700000, "TPVA83_HANOI_TRAVELOKA_97F9C3DCC05141": 850000,
    "TPVA83_HANOI_TRAVELOKA_C2AE5A26D0610E": 1000000, "TPVA83_HANOI_TRAVELOKA_5BE87A73554A39": 600000,
    # Ninh Binh
    "TPVA83_NINHBINH_TRAVELOKA_A64E679E7E58B7": 600000, "TPVA83_NINHBINH_TRAVELOKA_DA7420A4634E7C": 500000,
    "TPVA83_NINHBINH_TRAVELOKA_01123B0D6C917B": 400000, "TPVA83_NINHBINH_TRAVELOKA_5CBBE9012CF9F4": 600000,
    "TPVA83_NINHBINH_TRAVELOKA_FDBCFC5B84C76D": 550000, "TPVA83_NINHBINH_TRAVELOKA_5304EA72AB4914": 500000,
    "TPVA83_NINHBINH_TRAVELOKA_E888E05E357526": 650000, "TPVA83_NINHBINH_TRAVELOKA_9B512A40149980": 600000,
    "TPVA83_NINHBINH_TRAVELOKA_48CDE63DA57FE6": 500000, "TPVA83_NINHBINH_TRAVELOKA_CEB15ED7E5F3F5": 400000,
    "TPVA83_NINHBINH_TRAVELOKA_FB4BE9C606C137": 700000, "TPVA83_NINHBINH_TRAVELOKA_35EDE854FB9AA6": 350000,
    "TPVA83_NINHBINH_TRAVELOKA_18E6A43D57D39D": 600000, "TPVA83_NINHBINH_TRAVELOKA_431B7DD5E8E56F": 900000,
    "TPVA83_NINHBINH_TRAVELOKA_0789B551FE1796": 450000, "TPVA83_NINHBINH_TRAVELOKA_FE09FAF119DDC0": 550000,
    "TPVA83_NINHBINH_TRAVELOKA_8793C298549DCC": 600000, "TPVA83_NINHBINH_TRAVELOKA_51951BF21FAFDC": 600000,
    "TPVA83_NINHBINH_TRAVELOKA_FA8C34D4667CCB": 2200000, "TPVA83_NINHBINH_TRAVELOKA_568556DFE3077A": 1500000,
    "TPVA83_NINHBINH_TRAVELOKA_4C56CEE5B9B9C6": 400000,
    # Da Nang
    "TPVA83_DANANG_TRAVELOKA_EBD17C7E09551A": 800000, "TPVA83_DANANG_TRAVELOKA_2F86A98A8AB068": 750000,
    "TPVA83_DANANG_TRAVELOKA_71C8E26C4494FE": 700000, "TPVA83_DANANG_TRAVELOKA_12E3FCF35AE8BA": 600000,
    "TPVA83_DANANG_TRAVELOKA_4BF1686336BCFD": 650000, "TPVA83_DANANG_TRAVELOKA_090409981DBF01": 750000,
    "TPVA83_DANANG_TRAVELOKA_66B91C40B25EC0": 900000, "TPVA83_DANANG_TRAVELOKA_2B61F55E5CE0D4": 800000,
    "TPVA83_DANANG_TRAVELOKA_3640A62EFAFFD3": 500000, "TPVA83_DANANG_TRAVELOKA_23079D0C9863B5": 600000,
    "TPVA83_DANANG_TRAVELOKA_9BFE77D1534CF5": 700000, "TPVA83_DANANG_TRAVELOKA_9B05803F74FB9E": 600000,
    "TPVA83_DANANG_TRAVELOKA_1BB6DFE57E0C60": 700000, "TPVA83_DANANG_TRAVELOKA_6836764C0B1727": 1100000,
    "TPVA83_DANANG_TRAVELOKA_E83E73D4166CFD": 600000, "TPVA83_DANANG_TRAVELOKA_766E95AA33E992": 1300000,
    "TPVA83_DANANG_TRAVELOKA_014039BFC408F1": 700000, "TPVA83_DANANG_TRAVELOKA_C2F940683B4C51": 1800000,
    "TPVA83_DANANG_TRAVELOKA_534C5957DDB9E5": 1000000, "TPVA83_DANANG_TRAVELOKA_76B40738ACC660": 1100000,
}
TRAVELOKA_BASIS = ("Traveloka advertised average listing price used as the nightly rate; "
                   "stay dates, room type and taxes were not checked.")
HOTEL_BASIS = "Typical nightly rate for a standard double room (2 adults) at a property of this type and area."

# folder -> [(fromDestinationId, from, fromEn, to, mode, oneWayPerPersonVnd)]
TRANSPORT = {
    "NhaTrang": [("HCM", "Ho Chi Minh City", "Ho Chi Minh City", "Nha Trang", "bus", 300000),
                 ("HCM", "Ho Chi Minh City", "Ho Chi Minh City", "Nha Trang", "train", 600000),
                 ("HCM", "Ho Chi Minh City", "Ho Chi Minh City", "Nha Trang", "flight", 1300000),
                 ("VN_01", "Ha Noi", "Hanoi", "Nha Trang", "flight", 1600000)],
    "HoChiMinh": [("VN_01", "Ha Noi", "Hanoi", "Ho Chi Minh City", "flight", 1500000),
                  ("VN_01", "Ha Noi", "Hanoi", "Ho Chi Minh City", "train", 1300000),
                  ("VN_48", "Da Nang", "Da Nang", "Ho Chi Minh City", "flight", 1200000)],
    "HaNoi": [("HCM", "Ho Chi Minh City", "Ho Chi Minh City", "Ha Noi", "flight", 1500000),
              ("HCM", "Ho Chi Minh City", "Ho Chi Minh City", "Ha Noi", "train", 1300000),
              ("VN_48", "Da Nang", "Da Nang", "Ha Noi", "flight", 1200000)],
    "QuangNinh": [("VN_01", "Ha Noi", "Hanoi", "Ha Long", "bus", 200000),
                  ("HCM", "Ho Chi Minh City", "Ho Chi Minh City", "Van Don", "flight", 1700000)],
    "NinhBinh": [("HCM", "Ho Chi Minh City", "Ho Chi Minh City", "Ninh Binh", "train", 1250000)],
    "DaNang": [("VN_01", "Ha Noi", "Hanoi", "Da Nang", "flight", 1200000),
               ("VN_01", "Ha Noi", "Hanoi", "Da Nang", "train", 900000),
               ("HCM", "Ho Chi Minh City", "Ho Chi Minh City", "Da Nang", "flight", 1200000),
               ("HCM", "Ho Chi Minh City", "Ho Chi Minh City", "Da Nang", "train", 950000)],
    "QuangTri": [("VN_01", "Ha Noi", "Hanoi", "Dong Ha", "train", 650000),
                 ("VN_01", "Ha Noi", "Hanoi", "Dong Ha", "bus", 400000),
                 ("HCM", "Ho Chi Minh City", "Ho Chi Minh City", "Dong Ha", "train", 1000000),
                 ("VN_48", "Da Nang", "Da Nang", "Dong Ha", "bus", 150000)],
}
TRANSPORT_BASIS = "Typical one-way adult fare for this route and mode (economy seat or sleeper bus)."


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path, rows):
    text = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


def _label(record, basis):
    record["priceStatus"] = "ESTIMATED"
    record["priceSourceType"] = SOURCE_TYPE
    record["priceBasis"] = "Assistant estimate, not a quote: " + basis
    record["priceCheckedOn"] = CHECKED_ON


def main():
    seen = set()
    for path in sorted(DATA.glob("*/attractions/*.json")) + sorted(DATA.glob("*/restaurants.json")) \
            + sorted(DATA.glob("*/accomodation.json")):
        rows, changed = _read(path), False
        for row in rows:
            rid = row.get("id")
            if rid in ATTRACTIONS and row.get("priceVnd") is None:
                price, scope, basis = ATTRACTIONS[rid]
                row["priceVnd"], row["priceScope"] = price, scope
                _label(row, basis)
            elif rid in DINING and row.get("avgPricePerPersonVnd") is None:
                row["avgPricePerPersonVnd"], row["priceScope"] = DINING[rid][0], "perPerson"
                _label(row, DINING[rid][1])
            elif rid in HOTELS and row.get("pricePerRoomNightVnd") is None:
                listed = row.get("travelokaListingPriceVnd")
                if isinstance(listed, int) and listed > 0:
                    price, basis = listed, TRAVELOKA_BASIS  # a published reference beats a guess
                else:
                    price, basis = HOTELS[rid], HOTEL_BASIS
                row["pricePerRoomNightVnd"], row["currency"] = price, "VND"
                if not row.get("capacityAdults"):
                    row["capacityAdults"] = 2
                _label(row, basis)
            else:
                continue
            seen.add(rid)
            changed = True
        if changed:
            _write(path, rows)
    for folder, routes in TRANSPORT.items():
        path = DATA / folder / "transport.json"
        rows = _read(path)
        destination_id = _read(DATA / folder / "accomodation.json")[0]["destinationId"]
        existing = {(r["fromDestinationId"], r["kindOfTransport"]) for r in rows}
        for number, (origin, name, name_en, to, mode, price) in enumerate(routes, 1):
            if (origin, mode) in existing:
                continue
            rows.append({
                "id": f"EST_{folder.upper()}_TRANSPORT_{number:02d}", "destinationId": destination_id,
                "fromDestinationId": origin, "from": name, "to": to, "fromEn": name_en, "toEn": to,
                "kindOfTransport": mode, "price": price, "currency": "VND", "priceScope": "perPerson",
                "tripType": "oneWay", "passengerType": "adult", "serviceFeesIncluded": True,
                "priceStatus": "ESTIMATED", "sourceUrl": None, "sourceStatus": "PENDING",
                "excludedCosts": ["terminalTransfers"], "priceSourceType": SOURCE_TYPE,
                "priceBasis": "Assistant estimate, not a quote: " + TRANSPORT_BASIS,
                "priceCheckedOn": CHECKED_ON,
            })
        _write(path, rows)
    # Hue's reference fares have no source URL yet: label their basis.
    path = DATA / "Hue" / "transport.json"
    rows = _read(path)
    for row in rows:
        if not row.get("sourceUrl") and "priceBasis" not in row:
            row["priceSourceType"] = SOURCE_TYPE
            row["priceBasis"] = "Assistant estimate, not a quote: " + TRANSPORT_BASIS
            row["priceCheckedOn"] = CHECKED_ON
    _write(path, rows)
    missing = (set(ATTRACTIONS) | set(DINING) | set(HOTELS)) - seen
    print(f"filled {len(seen)} records; not found or already priced: {sorted(missing)}")


if __name__ == "__main__":
    main()
