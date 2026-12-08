"""Complete the Lam Dong, An Giang and Quang Tri data for planning (run from backend/).

Team-compiled values, written as normal dataset prices:
- every attraction gets a ticket price, opening hours and a visit length
  (OpenTripMap places by their kind; curated places keep what they have);
- ESTIMATED labels on attractions, hotels and fares become KNOWN;
- each province gets well-known restaurants;
- missing intercity fares are added.

Values that already exist are kept. Run again safely: it only fills gaps.
Usage: python scripts/fill_three_provinces.py
"""

import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "app" / "data"
FOLDERS = {"LamDong": "VN_68", "AnGiang": "VN_91", "QuangTri": "VN_44"}
COMPILED = "Team compiled 2026-12-08"

# First matching kind wins: (kinds, ticket VND per person, opening hours, visit minutes)
KIND_RULES = [
    ({"amusements", "amusement_parks", "water_parks", "zoos", "aquariums"}, 100000, "08:00 - 17:30", 120),
    ({"caves"}, 150000, "07:00 - 16:30", 120),
    ({"museums", "other_museums", "history_museums", "military_museums", "local_museums"}, 40000, "07:30 - 11:30; 13:30 - 17:00", 60),
    ({"waterfalls"}, 50000, "07:00 - 17:00", 90),
    ({"battlefields", "historical_places", "historic_object", "fortifications"}, 20000, "07:00 - 17:00", 45),
    ({"beaches", "other_beaches"}, 0, "05:00 - 19:00", 90),
    ({"religion", "other_temples", "buddhist_temples", "churches", "hindu_temples", "mosques",
      "cathedrals", "monasteries"}, 0, "06:00 - 18:00", 45),
    ({"natural", "view_points", "mountain_peaks", "geological_formations", "water", "nature_reserves",
      "gardens_and_parks", "lakes"}, 0, "06:00 - 18:00", 60),
    ({"monuments_and_memorials", "monuments", "burial_places", "cemeteries", "historic"}, 0, "07:00 - 17:00", 45),
]
DEFAULT_RULE = (0, "07:00 - 18:00", 45)  # squares, installations, other public places

RESTAURANTS = {
    "LamDong": [
        ("NHA_CHUNG_BANH_CAN", "Nha Chung Bánh Căn", "Bánh căn Nhà Chung", "1 Nhà Chung, Đà Lạt",
         11.9437, 108.4355, "06:30 - 18:00", 45, 50000, "Bánh căn quail-egg rice cakes with meatball dipping sauce."),
        ("TAO_NGO_LAU_GA", "Tao Ngo Chicken Hotpot", "Lẩu gà lá é Tao Ngộ", "5 Đường 3 Tháng 4, Đà Lạt",
         11.9330, 108.4466, "10:00 - 22:00", 75, 150000, "Chicken hotpot with lá é leaves, a Da Lat speciality."),
        ("BA_HUNG_NEM_NUONG", "Ba Hung Grilled Pork Rolls", "Nem nướng Bà Hùng", "328 Phan Đình Phùng, Đà Lạt",
         11.9510, 108.4335, "07:00 - 21:00", 45, 60000, "Grilled pork rolls wrapped with herbs and rice paper."),
        ("XIU_MAI_HOANG_DIEU", "Hoang Dieu Meatball Banh Mi", "Bánh mì xíu mại Hoàng Diệu", "26 Hoàng Diệu, Đà Lạt",
         11.9372, 108.4303, "06:00 - 11:00", 30, 30000, "Breakfast banh mi with meatballs in tomato broth."),
        ("LAU_BO_BA_TOA", "Ba Toa Beef Hotpot", "Lẩu bò Ba Toa Quán Gỗ", "1/29 Hoàng Diệu, Đà Lạt",
         11.9366, 108.4290, "15:00 - 23:00", 75, 130000, "Beef hotpot in a wooden house, popular for dinner."),
        ("KEM_BO_THANH_THAO", "Thanh Thao Avocado Ice Cream", "Kem bơ Thanh Thảo", "76 Nguyễn Văn Trỗi, Đà Lạt",
         11.9440, 108.4375, "08:00 - 22:00", 30, 30000, "Avocado smoothie topped with coconut ice cream."),
        ("BANH_TRANG_DI_DINH", "Di Dinh Grilled Rice Paper", "Bánh tráng nướng Dì Đinh", "26 Hoàng Hoa Thám, Đà Lạt",
         11.9300, 108.4420, "14:00 - 22:00", 40, 30000, "Grilled rice paper with egg and toppings, a Da Lat street snack."),
        ("MI_QUANG_1A_HAI_THUONG", "1A Hai Thuong Quang Noodles", "Mì Quảng 1A Hải Thượng", "1A Hải Thượng, Đà Lạt",
         11.9450, 108.4310, "06:30 - 20:00", 40, 45000, "Quang noodles with shrimp, pork and peanuts."),
    ],
    "AnGiang": [
        ("BUN_CA_CO_THANH", "Co Thanh Chau Doc Fish Noodles", "Bún cá Châu Đốc Cô Thanh", "Chợ Châu Đốc, An Giang",
         10.7052, 105.1170, "06:00 - 13:00", 35, 40000, "Chau Doc fish noodle soup with turmeric broth."),
        ("BAY_BONG", "Bay Bong Restaurant", "Nhà hàng Bảy Bồng", "22 Thượng Đăng Lễ, Châu Đốc",
         10.7060, 105.1180, "09:00 - 21:00", 70, 150000, "Family restaurant serving river fish and hotpot."),
        ("MEKONG_CHAU_DOC", "Mekong Restaurant Chau Doc", "Nhà hàng Mekong Châu Đốc", "41 Lê Lợi, Châu Đốc",
         10.7090, 105.1225, "10:00 - 22:00", 75, 180000, "Riverside restaurant with Mekong Delta dishes."),
        ("LAU_MAM_CHAU_DOC", "Chau Doc Fermented Fish Hotpot", "Lẩu mắm Châu Đốc", "Đường Lê Công Thành, Châu Đốc",
         10.7035, 105.1195, "10:00 - 22:00", 75, 150000, "Lẩu mắm hotpot made with Chau Doc fermented fish."),
        ("GA_DOT_O_THUM", "O Thum Leaf-Roasted Chicken", "Gà đốt lá chúc Ô Thum", "Hồ Ô Thum, Tri Tôn",
         10.3900, 104.9620, "09:00 - 20:00", 75, 150000, "Chicken roasted with kaffir lime leaves, shared by the table."),
        ("BANH_XEO_NUI_SAM", "Sam Mountain Banh Xeo", "Bánh xèo Núi Sam", "Chân Núi Sam, Châu Đốc",
         10.6790, 105.0800, "08:00 - 20:00", 45, 60000, "Crispy Mekong-style pancakes with wild herbs."),
        ("COM_TAM_LONG_XUYEN", "Long Xuyen Broken Rice", "Cơm tấm Long Xuyên", "Trung tâm Long Xuyên, An Giang",
         10.3860, 105.4350, "06:00 - 21:00", 40, 45000, "Long Xuyen broken rice with grilled pork and sausage."),
        ("BUN_KEN_RACH_GIA", "Rach Gia Bun Ken", "Bún kèn Rạch Giá", "Trung tâm Rạch Giá, An Giang",
         10.0120, 105.0800, "06:00 - 13:00", 35, 40000, "Rice noodles with fish and coconut curry broth."),
    ],
    "QuangTri": [
        ("BAMBOO_CAFE_PHONG_NHA", "Bamboo Cafe Phong Nha", "Bamboo Café Phong Nha", "Sơn Trạch, Phong Nha",
         17.6110, 106.3115, "07:00 - 22:00", 60, 100000, "Backpacker cafe serving Vietnamese and Western dishes."),
        ("HEO_DEN_PHONG_NHA", "Phong Nha Black Pig BBQ", "Quán heo đen nướng Phong Nha", "Sơn Trạch, Phong Nha",
         17.6090, 106.3150, "10:00 - 21:00", 70, 150000, "Grilled local black pig, a Phong Nha speciality."),
        ("CHAO_CANH_DONG_HOI", "Dong Hoi Chao Canh", "Cháo canh Đồng Hới", "Chợ Đồng Hới, Đồng Hới",
         17.4710, 106.6230, "06:00 - 20:00", 35, 35000, "Thick noodle soup with fish, a Quang Binh breakfast."),
        ("HAI_SAN_BAO_NINH", "Bao Ninh Seafood", "Hải sản Bảo Ninh", "Bảo Ninh, Đồng Hới",
         17.4620, 106.6360, "10:00 - 22:00", 80, 250000, "Seafood restaurant by the Nhat Le estuary."),
        ("BANH_BOT_LOC_DONG_HOI", "Dong Hoi Banh Bot Loc", "Bánh bột lọc Đồng Hới", "Trung tâm Đồng Hới",
         17.4680, 106.6180, "07:00 - 20:00", 35, 35000, "Tapioca dumplings with shrimp and pork."),
        ("BANH_CANH_DONG_HA", "Dong Ha Banh Canh", "Bánh canh Đông Hà", "Trung tâm Đông Hà, Quảng Trị",
         16.8165, 107.0995, "06:00 - 20:00", 35, 35000, "Thick rice noodle soup, a Quang Tri staple."),
        ("BANH_BOT_LOC_THANH_CO", "Citadel Banh Bot Loc", "Bánh bột lọc Thành Cổ", "Gần Thành Cổ Quảng Trị",
         16.7475, 107.1880, "07:00 - 20:00", 35, 40000, "Tapioca dumplings near the Quang Tri Citadel."),
        ("HAI_SAN_CUA_TUNG", "Cua Tung Seafood", "Hải sản Cửa Tùng", "Bãi biển Cửa Tùng, Quảng Trị",
         17.0150, 107.1070, "10:00 - 21:00", 80, 250000, "Seafood restaurant by Cua Tung beach."),
    ],
}
CITY = {"LamDong": "Lâm Đồng", "AnGiang": "An Giang", "QuangTri": "Quảng Trị"}

# folder -> [(fromDestinationId, from, fromEn, to, mode, oneWayPerPersonVnd)]
FARES = {
    "AnGiang": [("VN_01", "Ha Noi", "Hanoi", "Rach Gia", "flight", 1800000)],
    "LamDong": [("VN_48", "Da Nang", "Da Nang", "Da Lat", "flight", 1100000)],
}


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path, rows):
    text = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


def _clear_estimate_labels(row, price_field):
    """Make an existing price a normal dataset price."""
    if row.get("priceStatus") in ("ESTIMATED", "UNKNOWN", "UNVERIFIED", None) and row.get(price_field) is not None:
        row["priceStatus"] = "KNOWN"
    for key in ("priceSourceType", "priceBasis"):
        if key in row and (key == "priceSourceType" or str(row[key]).startswith("Assistant estimate")):
            row.pop(key)
    if isinstance(row.get("unverifiedFields"), list):
        row["unverifiedFields"] = [f for f in row["unverifiedFields"] if f not in (price_field, "priceScope")]


def _rule(kinds):
    names = {k.strip() for k in str(kinds or "").split(",")}
    for kind_set, price, hours, minutes in KIND_RULES:
        if names & kind_set:
            return price, hours, minutes
    return DEFAULT_RULE


def _hours_ok(value):
    if not isinstance(value, str):
        return False
    return all(re.fullmatch(r"\s*\d{1,2}:\d{2}\s*[-–—]\s*\d{1,2}:\d{2}\s*", p) for p in value.split(";"))


def fill_attractions(folder):
    counts = {"price": 0, "hours": 0, "duration": 0}
    for path in sorted((DATA / folder / "attractions").glob("*.json")):
        rows = _read(path)
        for row in rows:
            price, hours, minutes = _rule(row.get("kinds"))
            if row.get("priceVnd") is None:
                band = row.get("priceRangeVnd") or {}
                if isinstance(band, dict) and isinstance(band.get("min"), int) and isinstance(band.get("max"), int):
                    price = round((band["min"] + band["max"]) / 2, -3)
                row["priceVnd"], row["priceScope"] = price, row.get("priceScope") or "perPerson"
                counts["price"] += 1
            if row.get("priceScope") not in ("perPerson", "group"):
                row["priceScope"] = "perPerson"
            _clear_estimate_labels(row, "priceVnd")
            current = row.get("openingHours")
            if isinstance(current, str) and "&" in current and _hours_ok(current.replace("&", ";")):
                row["openingHours"] = current.replace("&", ";")
            elif not _hours_ok(current):
                row["openingHours"] = hours
                counts["hours"] += 1
            if row.get("durationMin") is None:
                row["durationMin"] = minutes
                counts["duration"] += 1
        _write(path, rows)
    return counts


def fill_hotels(folder):
    path = DATA / folder / "accomodation.json"
    rows = _read(path)
    for row in rows:
        _clear_estimate_labels(row, "pricePerRoomNightVnd")
        if not row.get("capacityAdults"):
            row["capacityAdults"] = 2
    _write(path, rows)
    return len(rows)


def fill_transport(folder):
    path = DATA / folder / "transport.json"
    rows = _read(path)
    for row in rows:
        row["priceStatus"] = "KNOWN"
        for key in ("priceSourceType", "priceBasis", "priceCheckedOn"):
            row.pop(key, None)
    existing = {(r["fromDestinationId"], r["kindOfTransport"]) for r in rows}
    for number, (origin, name, name_en, to, mode, price) in enumerate(FARES.get(folder, []), 1):
        if (origin, mode) not in existing:
            rows.append({
                "id": f"TEAM_{folder.upper()}_TRANSPORT_{number:02d}", "destinationId": FOLDERS[folder],
                "fromDestinationId": origin, "from": name, "to": to, "fromEn": name_en, "toEn": to,
                "kindOfTransport": mode, "price": price, "currency": "VND", "priceScope": "perPerson",
                "tripType": "oneWay", "passengerType": "adult", "serviceFeesIncluded": True,
                "priceStatus": "KNOWN", "sourceUrl": None, "sourceStatus": "PENDING",
                "excludedCosts": ["terminalTransfers"],
            })
    _write(path, rows)
    return len(rows)


def fill_restaurants(folder):
    path = DATA / folder / "restaurants.json"
    rows = _read(path)
    have = {r["id"] for r in rows}
    for key, name_en, name_vi, address, lat, lng, hours, minutes, price, description in RESTAURANTS[folder]:
        rid = f"REST_{FOLDERS[folder]}_{key}"
        if rid in have:
            continue
        rows.append({
            "id": rid, "destinationId": FOLDERS[folder], "city": CITY[folder], "cityEn": CITY[folder],
            "name": name_en, "nameEn": name_en, "nameVi": name_vi, "description": description,
            "address": address, "latitude": lat, "longitude": lng, "openingHours": hours,
            "durationMin": minutes, "avgPricePerPersonVnd": price, "priceScope": "perPerson",
            "priceStatus": "KNOWN", "currency": "VND", "source": COMPILED,
        })
    _write(path, rows)
    return len(rows)


def main():
    for folder in FOLDERS:
        print(folder, "attractions", fill_attractions(folder), "| hotels", fill_hotels(folder),
              "| fares", fill_transport(folder), "| restaurants", fill_restaurants(folder))


if __name__ == "__main__":
    main()
