"""TPVA-83: merge the user's compiled table (Google Maps, Booking.com, Traveloka; 2026-12-05).

Run after fill_tpva83.py, from the repo root: python merge_user_table.py <data dir> <csv>.
Sourced values already in the records are kept; where the table differs, the
price range spans both reports and the opening window is their overlap.
"""
import csv
import glob
import json
import os
import re
import sys
import unicodedata

DATA, CSV_PATH = sys.argv[1], sys.argv[2]
PROVIDED_ON = "2026-12-05"
TABLE = {
    "type": "user_provided_table",
    "providedOn": PROVIDED_ON,
    "compiledFrom": ["Google Maps", "Booking.com", "Traveloka"],
    "notes": "Compiled by the task assignee; no per-row source URL.",
}
DEST = {"Đà Lạt": ("LamDong", "VN_68", "Da Lat"),
        "Phong Nha - Đồng Hới (Quảng Trị)": ("QuangTri", "VN_44", "Phong Nha - Dong Hoi"),
        "Châu Đốc (An Giang)": ("AnGiang", "VN_91", "Chau Doc")}

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from user_table import apply_coords, km, load_rows  # noqa: E402

rows = load_rows(CSV_PATH)
HUBS = {"LamDong": [(11.9404, 108.4383)], "AnGiang": [(10.7056, 105.1189)],
        "QuangTri": [(17.4686, 106.6223), (17.5826, 106.2833)]}  # Dong Hoi, Phong Nha town
FAR_KM = 8
by_attr = {r["tham quan"]: r for r in rows if r["tham quan"]}


def write(path, data):
    with open(path, "w", encoding="utf-8", newline="\r\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


# Attractions --------------------------------------------------------------
# id -> (table row name, final fields). price/rng/hours None = leave as is.
def u(row, *, price="keep", rng="keep", hours="keep", note):
    return dict(row=row, price=price, rng=rng, hours=hours, note=note)


ATTR = {
    # Da Lat
    "OTM_VN_68_W263418651": u("Ga Đà Lạt", price=50000, hours="07:30 - 17:00",
        note="Table: 50,000 VND station visit ticket; Trai Mat train ticket 150,000 VND."),
    "OTM_VN_68_N6861462190": u("Hồ Xuân Hương", hours="24/7", note="Table: free, open 24/24."),
    "OTM_VN_68_Q10752061": u("Vườn hoa Thành phố Đà Lạt", rng=(40000, 100000),
        note="Table: 100,000 VND, 07:00 - 18:00. VinWonders (Dec 2025): 40,000 VND. Range spans both."),
    "OTM_VN_68_N5274759821": u("Dinh Bảo Đại III (Dinh 3)", hours="07:00 - 17:30",
        note="Table: 40,000 VND, 07:00 - 17:30."),
    "OTM_VN_68_W473771564": u("Thung Lũng Tình Yêu", hours="07:30 - 17:00",
        note="Table: 250,000 VND, 07:30 - 17:00. VinWonders gives 07:00 - 17:00; the overlap is used."),
    "OTM_VN_68_N1160978725": u("Thiền viện Trúc Lâm", hours="05:00 - 21:00",
        note="Table: free, 05:00 - 21:00. Cable car 100,000 - 120,000 VND is extra."),
    "OTM_VN_68_N4502225092": u("Thác Datanla", hours="07:00 - 17:00",
        note="Table: 50,000 VND, 07:00 - 17:00; alpine coaster 250,000 VND (Finhay: about 200,000 VND)."),
    "OTM_VN_68_N2688028631": u("Khu du lịch Langbiang", rng=(50000, 60000), hours="07:00 - 17:00",
        note="Table: 50,000 VND, jeep 100,000 - 120,000 VND, 07:00 - 17:00. Finhay: 60,000 VND. Range spans both."),
    "OTM_VN_68_N1492323130": u("Biệt thự Hằng Nga (Crazy House)", hours="08:30 - 18:00",
        note="Table: 80,000 VND, 08:30 - 18:00."),
    "OTM_VN_68_N4004067949": u("Chùa Linh Phước (Chùa Ve Chai)", hours="07:00 - 17:00",
        note="Table: free, 07:00 - 17:00."),
    # Phong Nha - Dong Hoi
    "OTM_VN_44_Q1960947": u("Biển Nhật Lệ", price=0, hours="24/7", note="Table: free, open 24/24."),
    "OTM_VN_44_N8706712863": u("Quảng Bình Quan", price=0, hours="24/7", note="Table: free, open 24/24."),
    "OTM_VN_44_W343077412": u("Di tích Nhà thờ Tam Tòa", price=0, hours="24/7", note="Table: free, open 24/24."),
    "OTM_VN_44_N3093700681": u("Động Phong Nha", hours="07:30 - 16:00",
        note="Table: 150,000 VND, boat 550,000 VND per trip, 07:30 - 16:00."),
    "OTM_VN_44_N2733843565": u("Động Thiên Đường",
        note="Table: 250,000 VND, electric car 60,000 - 100,000 VND (Jungle Boss: 20,000 VND), 07:00 - 16:00. "
             "Jungle Boss winter hours 07:30 - 16:00 are kept."),
    "OTM_VN_44_N3499399985": u("Động Tiên Sơn", hours="07:30 - 16:00", note="Table: 80,000 VND, 07:30 - 16:00."),
    "OTM_VN_44_N4387487189": u("Suối Nước Moọc",
        note="Table: 80,000 - 180,000 VND, 07:30 - 16:30. Jungle Boss ticket sales from 07:45 are kept."),
    "OTM_VN_44_N5063396623": u("Sông Chày - Hang Tối", rng=(150000, 450000), hours="07:30 - 16:30",
        note="Table: 270,000 - 450,000 VND, 07:30 - 16:30. Jungle Boss low-season standard tour from "
             "150,000 VND. Range spans both."),
    "OTM_VN_44_N4801183023": u("Vườn Thực Vật Phong Nha", hours="07:30 - 16:30",
        note="Table: 40,000 VND, 07:30 - 16:30."),
    # Chau Doc
    "OTM_VN_91_W170294233": u("Miếu Bà Chúa Xứ Núi Sam", price=0, hours="24/7",
        note="Table: free, open 24/24; Nui Sam tourist area gate ticket 20,000 VND."),
    "OTM_VN_91_N1814474832": u("Chùa Tây An (Tây An Cổ Tự)", price=0, hours="06:00 - 18:00",
        note="Table: free, 06:00 - 18:00."),
    "OTM_VN_91_N4375003791": u("Lăng Thoại Ngọc Hầu", price=0, hours="06:00 - 18:00",
        note="Table: free, 06:00 - 18:00."),
    "OTM_VN_91_W696698299": u("Chùa Hang (Phước Điền Tự)", price=0, hours="06:00 - 18:00",
        note="Table: free, 06:00 - 18:00."),
    "OTM_VN_91_N4293357289": u("Đỉnh Núi Sam (Bệ Bà Chúa Xứ cũ)", price=20000, hours="06:00 - 18:00",
        note="Table: summit 20,000 VND, 06:00 - 18:00; Nui Sam cable car 150,000 VND, 07:00 - 21:00 "
             "(matches VnExpress 2024)."),
    "OTM_VN_91_N4303562091": u("Rừng tràm Trà Sư", rng=(100000, 270000), hours="07:00 - 17:00",
        note="Table: 100,000 VND plus boats 100,000 VND, 07:00 - 17:00. mekongsmile (Aug 2026): 120,000 VND, "
             "270,000 VND with both boats, 06:30 - 18:00. Range spans both; the hours overlap is used."),
    "OTM_VN_91_N5520336324": u("Làng nổi Châu Đốc", hours="06:00 - 17:30",
        note="Table: boat hire 150,000 - 300,000 VND per trip, 06:00 - 17:30. Per boat, not per person."),
    "OTM_VN_91_N3913935263": u("Làng Chăm Châu Giang & Thánh đường Mubarak", price=0, hours="07:00 - 17:00",
        note="Table: free, 07:00 - 17:00."),
    "OTM_VN_91_N4991925425": u("Núi Cấm (Thiên Cấm Sơn)",
        note="Table: 20,000 VND, cable car 180,000 - 200,000 VND, 07:00 - 17:30. Cable car hours "
             "07:30 - 17:00 (Sun Paradise Land) are kept."),
}

seen = set()
for folder in ("LamDong", "QuangTri", "AnGiang"):
    split = glob.glob(os.path.join(DATA, folder, "attractions", "*.json"))
    for path in split or [os.path.join(DATA, folder, "attractions.json")]:
        data = json.load(open(path, encoding="utf-8"))
        changed = False
        for rec in data:
            spec = ATTR.get(rec["id"])
            if not spec:
                continue
            row = by_attr[spec["row"]]
            rec["userProvidedTable"] = {**TABLE, "rowName": spec["row"], "googleMapsSearchUrl":
                                        row["link googlmap của tham quan"], "priceText": row["price"],
                                        "openingHoursText": row["open-close time"]}
            rec["googlemapid"] = row["link googlmap của tham quan"]
            apply_coords(rec, row)
            if spec["price"] != "keep":
                rec["priceVnd"] = spec["price"]
                rec["ticketPricesVnd"] = {**(rec.get("ticketPricesVnd") or {}), "adult": spec["price"]}
                rec.setdefault("ticketPricesVnd", {}).setdefault("child", None)
                if not rec.get("priceSourceUrl"):
                    rec["priceSourceUrl"] = None
                    rec["priceSourceType"] = "user_provided_table"
            if spec["rng"] != "keep":
                rec["priceRangeVnd"] = {"min": spec["rng"][0], "max": spec["rng"][1], "scope": "perPerson"}
            if spec["hours"] != "keep":
                if not rec.get("openingHours"):
                    rec["openingHoursSourceType"] = "user_provided_table"
                rec["openingHours"] = spec["hours"]
            has_price = rec.get("priceVnd") is not None or rec.get("priceRangeVnd")
            rec["priceStatus"] = "ESTIMATED" if has_price else "UNKNOWN"
            rec["priceNotes"] = (rec.get("priceNotes") or "") + " " + spec["note"]
            unverified = set(rec.get("unverifiedFields") or [])
            if rec.get("priceVnd"):
                unverified.add("priceVnd")
            if rec.get("openingHours"):
                unverified.add("openingHours")
            rec["unverifiedFields"] = sorted(unverified)
            rec["missingFields"] = [f for f, ok in (("priceVnd", has_price), ("openingHours", rec.get("openingHours"))) if not ok]
            seen.add(rec["id"])
            changed = True
        if changed:
            write(path, data)
assert seen == set(ATTR), set(ATTR) - seen
print("attractions merged", len(seen))

# Hotels -------------------------------------------------------------------
SKIP = {"Mường Thanh Luxury Cần Thơ / Châu Đốc (Hạng tiêu chuẩn)",  # identity unclear
        "Làng Nổi Tân Lập / Homestay Rừng Tràm Trà Sư"}               # two places, one row
# Same property as a Booking.com listing already in the dataset.
BOOKING_MATCH = {"Khách sạn Paris Châu Đốc": "HOTEL_VN_91_PARIS",
                 "Khách sạn Đồng Bảo Châu Đốc": "HOTEL_VN_91_DONG_BAO",
                 "Khách sạn Châu Phố": "HOTEL_VN_91_CHAU_PHO",
                 "Khách sạn Trung Nguyên Châu Đốc": "HOTEL_VN_91_CK",
                 "Victoria Chau Doc Hotel (Phòng tiêu chuẩn)": "HOTEL_VN_91_VICTORIA",
                 "Victoria Chau Doc Hotel (Hạng tiêu chuẩn)": "HOTEL_VN_91_VICTORIA"}


def slug(text):
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Z0-9]+", "_", text.upper()).strip("_")


def vnd_range(text):
    nums = [int(n.replace(".", "")) for n in re.findall(r"\d[\d.]*", text)]
    return nums[0], nums[-1]


def missing(rec):
    keys = ("roomType", "capacityAdults", "address", "latitude", "longitude", "sourceUrl")
    return [k for k in keys if rec.get(k) is None]


skipped = []
for city, (folder, dest_id, hub) in DEST.items():
    path = os.path.join(DATA, folder, "accomodation.json")
    hotels = json.load(open(path, encoding="utf-8"))
    by_id = {h["id"]: h for h in hotels}
    added = 0
    for row in rows:
        if row["thành phố"] != city or not row["accomodation"]:
            continue
        name = row["accomodation"]
        if name in SKIP:
            skipped.append(name)
            continue
        low, high = vnd_range(row["hotel price"])
        base, _, tier = name.partition(" (")
        tier = tier.rstrip(")") or None
        lat, lon = row.get("hotel lat"), row.get("hotel lon")
        fields = {"address": row.get("hotel address") or None, "latitude": lat, "longitude": lon,
                  "roomType": tier}
        if lat is not None:
            fields.update(coordinateSourceType="user_provided_table", coordinateKind="USER_PROVIDED_POINT")
            gap = min(km(lat, lon, *point) for point in HUBS[folder])
            if gap > FAR_KM:
                fields["distanceNote"] = f"About {gap:.0f} km from the {hub} hub; outside the main cluster."
        fields.update({
            "pricePerRoomNightVnd": low, "priceType": "from",
            "priceRangeVnd": {"min": low, "max": high, "scope": "perRoomNight"},
            "currency": "VND", "priceStatus": "ESTIMATED",
            "googlemapid": row["link googlmap của accomodation"],
            "userProvidedTable": {**TABLE, "rowName": name, "priceText": row["hotel price"]},
        })
        match = BOOKING_MATCH.get(name)
        if match:
            rec = by_id[match]
            usd = rec["bookingComListing"]["priceUsd"]
            note = (f"Room price range from the user's table. Booking.com city listing shows from ${usd} "
                    "(USD, undated); not converted.")
            if match == "HOTEL_VN_91_VICTORIA":
                note += " The two sources differ widely (about 2.4 million VND at 25,000 VND/USD); re-check."
            rec.update(fields, nameVi=base, priceNotes=note)
            rec["missingFields"] = missing(rec)
            continue
        hotels.append({
            "id": f"HOTEL_{dest_id}_{slug(name)}", "destinationId": dest_id,
            "city": hub, "cityEn": hub, "name": base, "nameEn": base, "propertyType": None,
            "capacityAdults": None, **fields,
            "source": "User-provided table", "sourceUrl": None,
            "priceNotes": "Per-night room price range from the user's table (Google Maps, Booking.com, "
                          "Traveloka); stay dates, taxes and occupancy not stated.",
        })
        hotels[-1]["missingFields"] = missing(hotels[-1])
        added += 1
    ids = [h["id"] for h in hotels]
    assert len(ids) == len(set(ids)), folder
    write(path, hotels)
    print(folder, "hotels added", added, "total", len(hotels))
print("skipped", skipped)
