"""TPVA-83: add the remaining attractions from the user's table (2026-12-05).

Run after merge_user_table.py: python add_user_attractions.py <data dir> <csv>.
Where an OpenTripMap record exists, it is curated in place (ID and coordinates
kept). Otherwise a new record is created with null coordinates.
"""
import csv
import glob
import json
import os
import re
import sys
import unicodedata

DATA, CSV_PATH = sys.argv[1], sys.argv[2]
CHECKED = "2026-12-05"
TABLE = {"type": "user_provided_table", "providedOn": CHECKED,
         "compiledFrom": ["Google Maps", "Booking.com", "Traveloka"],
         "notes": "Compiled by the task assignee; no per-row source URL."}
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from user_table import apply_coords, load_rows  # noqa: E402

ROWS = {r["name"]: r for r in load_rows(CSV_PATH) if r["name"]}

FOLDERS = {"LamDong": ("VN_68", "Da Lat"), "QuangTri": ("VN_44", "Phong Nha - Dong Hoi"),
           "AnGiang": ("VN_91", "Chau Doc")}


def s(row, nameEn, category, dur, *, otm=None, price=0, rng=None, hours=None, note=None, far=None):
    return dict(row=row, nameEn=nameEn, category=category, dur=dur, otm=otm, price=price, rng=rng,
                hours=hours, note=note, far=far)


SPECS = {
    "LamDong": [
        s("Quảng trường Lâm Viên", "Lam Vien Square", "sightseeing", 45, hours="24/7"),
        s("Chợ đêm Đà Lạt", "Da Lat Night Market", "sightseeing", 90, otm="OTM_VN_68_W407704132",
          hours="17:00 - 23:59", note="Table gives 17:00 - 03:00; the window is cut at midnight for daily planning."),
        s("Dinh Bảo Đại I (Dinh 1)", "Bao Dai Palace I", "culture", 60, otm="OTM_VN_68_N1152345096",
          price=90000, hours="07:00 - 17:30"),
        s("Đồi Mộng Mơ", "Dream Hill (Doi Mong Mo)", "relaxation", 120, otm="OTM_VN_68_W473551454",
          price=250000, hours="07:30 - 17:00"),
        s("Hồ Tuyền Lâm", "Tuyen Lam Lake", "nature", 90, otm="OTM_VN_68_N1160978736", hours="24/7"),
        s("Thác Pongour", "Pongour Waterfall", "nature", 90, otm="OTM_VN_68_N669403184",
          price=20000, hours="07:00 - 17:00", far="About 35 km from central Da Lat."),
        s("Thác Prenn", "Prenn Waterfall", "nature", 90, otm="OTM_VN_68_N4096525696",
          price=50000, hours="07:30 - 17:00"),
        s("Đường hầm Điêu Khắc (Hồ Vô Cực)", "Clay Tunnel (Infinity Lake)", "culture", 90,
          otm="OTM_VN_68_N6547332885", price=120000, hours="07:30 - 17:00"),
        s("Nhà thờ Con Gà (Nhà thờ Chánh Tòa)", "Da Lat Cathedral (Chicken Church)", "culture", 30,
          otm="OTM_VN_68_N1152350044", hours="05:15 - 18:30"),
        s("Nhà thờ Domaine de Marie", "Domaine de Marie Church", "culture", 30,
          otm="OTM_VN_68_N669359968", hours="07:00 - 17:30"),
        s("Đồi Chè Cầu Đất", "Cau Dat Tea Hill", "nature", 90, otm="OTM_VN_68_N5065340922",
          hours="07:00 - 17:30", far="About 15-20 km from central Da Lat."),
        s("Fresh Garden Đà Lạt", "Fresh Garden Da Lat", "relaxation", 90, price=120000, hours="07:30 - 17:30"),
        s("Mongo Land Đà Lạt", "Mongo Land Da Lat", "relaxation", 120, price=None, rng=(100000, 120000),
          hours="07:00 - 17:30"),
        s("Puppy Farm (Nông trại Cún)", "Puppy Farm", "relaxation", 90, price=100000, hours="07:30 - 17:30"),
        s("Bảo tàng Lâm Đồng", "Lam Dong Museum", "culture", 60, otm="OTM_VN_68_N1152350875",
          price=20000, hours="07:30 - 11:30 & 13:30 - 17:00",
          note="Split opening hours; the planner reads this as unknown rather than as one daily window."),
    ],
    "QuangTri": [
        s("Tượng đài Mẹ Suốt", "Me Suot Monument", "culture", 20, otm="OTM_VN_44_N8716478190", hours="24/7"),
        s("Thành cổ Đồng Hới", "Dong Hoi Citadel", "culture", 30, otm="OTM_VN_44_N4323130591", hours="24/7"),
        s("Đồi cát Quang Phú", "Quang Phu Sand Dunes", "nature", 90, hours="24/7",
          note="Free entry; sandboard rental 30,000 VND."),
        s("Bãi biển Bảo Ninh", "Bao Ninh Beach", "relaxation", 120, hours="24/7"),
        s("Chợ Đồng Hới", "Dong Hoi Market", "sightseeing", 60, hours="05:00 - 19:00"),
        s("Bảo tàng Tổng hợp Quảng Bình", "Quang Binh General Museum", "culture", 60,
          otm="OTM_VN_44_W975348817", hours="07:30 - 11:30 & 13:30 - 17:00",
          note="Split opening hours; the planner reads this as unknown rather than as one daily window."),
        s("Bãi Đá Nhảy", "Da Nhay Beach", "nature", 90, otm="OTM_VN_44_Q1320876", hours="24/7",
          far="About 30 km north of Dong Hoi."),
        s("Vũng Chùa - Đảo Yến", "Vung Chua - Yen Island (General Vo Nguyen Giap's resting place)", "culture", 60,
          otm="OTM_VN_44_N2495002567", hours="07:00 - 17:00", far="About 60 km north of Dong Hoi."),
        s("Đèo Ngang & Hoành Sơn Quan", "Ngang Pass & Hoanh Son Gate", "sightseeing", 60,
          otm="OTM_VN_44_N8250669293", hours="24/7", far="About 65 km north of Dong Hoi."),
        s("Thung lũng Hava (Thung lũng Ngọc Bích)", "Hava Valley", "nature", 240, price=None,
          rng=(150000, 250000), hours="07:30 - 16:30"),
        s("Công viên Ozo (Ozo Park)", "Ozo Park", "relaxation", 180, price=200000, hours="08:00 - 16:30"),
        s("Hang Tám Cô", "Eight Ladies Cave (Hang Tam Co)", "culture", 60, otm="OTM_VN_44_N4409318889",
          hours="07:00 - 17:00"),
        s("Suối khoáng nóng Bang", "Bang Hot Spring", "relaxation", 180, price=None, rng=(150000, 300000),
          hours="07:00 - 21:00", far="In Le Thuy, about 60 km from Dong Hoi."),
        s("Chùa Hoằng Phúc", "Hoang Phuc Pagoda", "culture", 45, otm="OTM_VN_44_Q20025373",
          hours="06:00 - 18:00", far="About 40 km north of Dong Hoi."),
        s("Nhà lưu niệm Đại tướng Võ Nguyên Giáp", "General Vo Nguyen Giap Memorial House", "culture", 45,
          hours="07:00 - 17:00", far="In Loc Thuy, Le Thuy, about 40 km south of Dong Hoi."),
        s("Làng bích họa Cảnh Dương", "Canh Duong Mural Village", "sightseeing", 60,
          otm="OTM_VN_44_N5538133321", hours="24/7", far="About 50 km north of Dong Hoi."),
    ],
    "AnGiang": [
        s("Chợ Châu Đốc (Vương quốc mắm)", "Chau Doc Market", "sightseeing", 60, hours="05:00 - 18:00"),
        s("Công viên 30/4 & Ngã ba sông Châu Đốc", "30/4 Park & Chau Doc River Junction", "relaxation", 45,
          hours="24/7"),
        s("Chùa Bồ Đề Đạo Tràng", "Bo De Dao Trang Pagoda", "culture", 30, otm="OTM_VN_91_N6518773230",
          hours="06:00 - 18:00"),
        s("Chùa Huỳnh Đạo", "Huynh Dao Pagoda", "culture", 30, hours="06:00 - 18:00"),
        s("Hồ Thủy Liêm & Chùa Vạn Linh (Núi Cấm)", "Thuy Liem Lake & Van Linh Pagoda (Cam Mountain)",
          "culture", 60, otm="OTM_VN_91_N6542793085", hours="06:00 - 18:00"),
        s("Công viên nước Thanh Long (Núi Cấm)", "Thanh Long Water Park (Cam Mountain)", "relaxation", 180,
          price=None, rng=(100000, 150000), hours="08:00 - 17:00"),
        s("Hồ Tà Pạ", "Ta Pa Lake", "nature", 60, hours="24/7", far="In Tri Ton, about 40 km from Chau Doc."),
        s("Chùa Tà Pạ", "Ta Pa Pagoda", "culture", 30, otm="OTM_VN_91_N1812082284", hours="06:00 - 18:00",
          far="In Tri Ton, about 40 km from Chau Doc."),
        s("Cánh đồng Thốt Nốt & Cổng Trời Tri Tôn", "Tri Ton Palm Fields & Sky Gate", "nature", 60,
          hours="24/7", far="In Tri Ton, about 35 km from Chau Doc."),
        s("Hồ Soài So", "Soai So Lake", "nature", 60, hours="24/7", far="In Tri Ton, about 45 km from Chau Doc."),
        s("Hồ Ô Thum", "O Thum Lake", "nature", 60, hours="07:00 - 21:00",
          far="In Tri Ton, about 45 km from Chau Doc."),
        s("Khu di tích lịch sử Đồi Tức Dụp", "Tuc Dup Hill Historic Site", "culture", 60,
          otm="OTM_VN_91_N6717760888", price=50000, hours="07:00 - 17:00",
          far="In Tri Ton, about 40 km from Chau Doc."),
        s("Chùa Lầu (Phước Lâm Tự)", "Lau Pagoda (Phuoc Lam Pagoda)", "culture", 30,
          otm="OTM_VN_91_W680976906", hours="06:00 - 18:00"),
        s("Chợ Tịnh Biên", "Tinh Bien Market", "sightseeing", 60, hours="06:00 - 18:00"),
        s("Búng Bình Thiên (Hồ Nước Trời)", "Bung Binh Thien Lake", "nature", 90, hours="06:00 - 18:00",
          note="Free entry; boat hire 100,000 - 200,000 VND.", far="In An Phu, about 30 km from Chau Doc."),
    ],
}


def slug(text):
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Z0-9]+", "_", text.upper()).strip("_")


def write(path, data):
    with open(path, "w", encoding="utf-8", newline="\r\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def fields(spec, hub):
    row = ROWS[spec["row"]]
    known = spec["price"] is not None or spec["rng"] is not None
    hours_daily = bool(re.fullmatch(r"\d\d:\d\d - \d\d:\d\d|24/7", spec["hours"] or ""))
    out = {
        "name": spec["row"], "nameEn": spec["nameEn"], "city": hub, "cityEn": hub,
        "category": spec["category"], "source": "TPVA-83 curated", "sourceUrl": None,
        "googlemapid": row["map"],
        "priceVnd": spec["price"], "priceScope": "perPerson", "priceStatus": "ESTIMATED" if known else "UNKNOWN",
        "priceSourceType": "user_provided_table", "priceCheckedOn": CHECKED,
        "priceNotes": " ".join(filter(None, [f"Table: {row['price']}; {row['hours']}.", spec["note"]])),
        "openingHours": spec["hours"], "openingHoursSourceType": "user_provided_table",
        "durationMin": spec["dur"], "durationStatus": "ESTIMATED",
        "durationEstimateNote": "Planning allowance for this site type; no source states a visit length.",
        "unverifiedFields": sorted({"openingHours"} | ({"priceVnd"} if spec["price"] else set())),
        "userProvidedTable": {**TABLE, "rowName": spec["row"], "googleMapsSearchUrl": row["map"],
                              "priceText": row["price"], "openingHoursText": row["hours"]},
        "curatedOn": CHECKED,
        "intro": f"{spec['nameEn']} ({spec['row']}) in the {hub} area.",
        "introEvidence": "curated_name", "introSources": [row["map"]],
    }
    if spec["rng"]:
        out["priceRangeVnd"] = {"min": spec["rng"][0], "max": spec["rng"][1], "scope": "perPerson"}
    if spec["far"]:
        out["distanceNote"] = spec["far"] + " Outside the main sightseeing cluster."
    out["missingFields"] = [f for f, ok in (("priceVnd", known), ("openingHours", hours_daily)) if not ok]
    return out


for folder, specs in SPECS.items():
    dest_id, hub = FOLDERS[folder]
    split = glob.glob(os.path.join(DATA, folder, "attractions", "*.json"))
    files = {p: json.load(open(p, encoding="utf-8")) for p in
             (split or [os.path.join(DATA, folder, "attractions.json")])}
    index = {rec["id"]: rec for rows in files.values() for rec in rows}
    curated = added = 0
    for spec in specs:
        if spec["otm"]:
            rec = index[spec["otm"]]
            assert rec.get("source") == "OpenTripMap", spec["otm"]
            otm = {k: rec.pop(k, None) for k in ("source", "sourceId", "sourceUrl", "kinds", "rate")}
            otm["name"] = rec.get("name")
            rec.update(fields(spec, hub))
            rec.update(importedFrom=otm, coordinateSourceUrl=otm["sourceUrl"], coordinateKind="OPENTRIPMAP_POINT")
            if split:  # move the record to the file of its category
                source = next(p for p, rows in files.items() if rec in rows)
                target = os.path.join(DATA, folder, "attractions", spec["category"] + ".json")
                if target != source:
                    files[source].remove(rec)
                    files[target].append(rec)
            apply_coords(rec, ROWS[spec["row"]])
            curated += 1
        else:
            new_id = f"ATTR_{dest_id}_{slug(spec['nameEn'])}"
            assert new_id not in index, new_id
            rec = {"id": new_id, "destinationId": dest_id, **fields(spec, hub),
                   "latitude": None, "longitude": None}
            rec["missingFields"] = rec["missingFields"] + ["latitude", "longitude"]
            apply_coords(rec, ROWS[spec["row"]])
            target = (os.path.join(DATA, folder, "attractions", spec["category"] + ".json") if split
                      else os.path.join(DATA, folder, "attractions.json"))
            files[target].append(rec)
            index[new_id] = rec
            added += 1
    for path, rows in files.items():
        write(path, rows)
    print(folder, "curated in place", curated, "new", added)
