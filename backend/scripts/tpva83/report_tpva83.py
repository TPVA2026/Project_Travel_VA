"""Write the TPVA-83 source and missing-field report from the dataset.

python backend/scripts/tpva83/report_tpva83.py backend/app/data docs/tpva-83-data-sources.md
"""
import glob
import json
import os
import sys
from collections import Counter

DATA, OUT = sys.argv[1], sys.argv[2]
PROVINCES = [("LamDong", "Lâm Đồng — khu Đà Lạt"), ("QuangTri", "Quảng Trị — khu Phong Nha – Đồng Hới"),
             ("AnGiang", "An Giang — khu Châu Đốc")]
FIELD_VI = {"priceVnd": "giá vé", "openingHours": "giờ mở cửa", "latitude": "vĩ độ", "longitude": "kinh độ",
            "roomType": "hạng phòng", "capacityAdults": "sức chứa", "address": "địa chỉ",
            "sourceUrl": "link nguồn", "pricePerRoomNightVnd": "giá VND"}


def load_attractions(folder):
    split = sorted(glob.glob(os.path.join(DATA, folder, "attractions", "*.json")))
    rows = []
    for path in split or [os.path.join(DATA, folder, "attractions.json")]:
        rows += json.load(open(path, encoding="utf-8"))
    return [r for r in rows if r.get("source") == "TPVA-83 curated"]


def vnd(n):
    return "—" if n is None else ("Miễn phí" if n == 0 else f"{n:,.0f}".replace(",", "."))


def price_text(r):
    rng = r.get("priceRangeVnd")
    if rng:
        return f"{vnd(rng['min'])}–{vnd(rng['max'])}"
    return vnd(r.get("priceVnd")) if r.get("priceStatus") != "UNKNOWN" else "chưa rõ"


def source_text(r):
    urls = []
    for key in ("priceSourceUrl", "openingHoursSourceUrl", "durationSourceUrl", "sourceUrl"):
        if r.get(key) and r[key] not in urls:
            urls.append(r[key])
    links = [f"[{i + 1}]({u})" for i, u in enumerate(urls)]
    if r.get("userProvidedTable"):
        links.append("bảng tổng hợp")
    return ", ".join(links) or "—"


def notes(r):
    out = []
    missing = [FIELD_VI.get(f, f) for f in r.get("missingFields", [])]
    if missing:
        out.append("thiếu " + ", ".join(missing))
    if r.get("coordinateConflictKm"):
        out.append(f"toạ độ bảng lệch {r['coordinateConflictKm']} km")
    if r.get("coordinateSourceType") == "user_provided_table":
        out.append("toạ độ từ bảng")
    if r.get("distanceNote"):
        out.append("xa khu trung tâm")
    if r.get("openingHours") and " & " in r["openingHours"]:
        out.append("giờ chia 2 ca, planner coi là chưa rõ")
    return "; ".join(out) or "—"


lines = [
    "# TPVA-83 — Nguồn dữ liệu và các trường còn thiếu",
    "",
    "Sinh tự động bởi `backend/scripts/tpva83/report_tpva83.py` từ dữ liệu trong `backend/app/data`. "
    "Đừng sửa tay; chạy lại script sau khi đổi dữ liệu.",
    "",
    "## Cách đọc",
    "",
    "- Mọi giá là **ước tính** (`priceStatus: ESTIMATED`), không phải báo giá đặt chỗ. Giá 0 chỉ dùng khi một "
    "nguồn ghi miễn phí.",
    "- **Bảng tổng hợp**: bảng do người phụ trách tổng hợp từ Google Maps, Booking.com, Traveloka ngày "
    "05/12/2026 (`backend/scripts/tpva83/user_table_v3_2026-12-05.csv`); không có link cho từng dòng.",
    "- Khi nguồn web và bảng tổng hợp lệch nhau, giá lưu dạng khoảng bao cả hai (`priceRangeVnd`) và giờ mở cửa "
    "lấy phần giao nhau. Giá trị gốc của từng nguồn nằm trong `priceNotes` và `userProvidedTable`.",
    "- Toạ độ: giữ điểm OpenStreetMap của bản ghi OpenTripMap; dùng toạ độ bảng khi bản ghi chưa có toạ độ hoặc "
    "chỉ có điểm Wikidata (thô). Lệch hơn 1 km được ghi ở `coordinateConflictKm` để kiểm tra trên bản đồ.",
    "- Thời lượng tham quan: phần lớn là mức dự trù theo loại điểm (`durationStatus: ESTIMATED`); "
    "`SOURCED` khi nguồn có nêu.",
    "",
]
all_urls = Counter()

for folder, title in PROVINCES:
    attrs = load_attractions(folder)
    hotels = json.load(open(os.path.join(DATA, folder, "accomodation.json"), encoding="utf-8"))
    transport = json.load(open(os.path.join(DATA, folder, "transport.json"), encoding="utf-8"))
    with_coords = sum(r.get("latitude") is not None for r in attrs)
    with_hours = sum(bool(r.get("openingHours")) for r in attrs)
    with_price = sum(r.get("priceStatus") != "UNKNOWN" for r in attrs)
    lines += [f"## {title}", "",
              f"- Điểm tham quan curated: **{len(attrs)}** (toạ độ {with_coords}, giờ mở cửa {with_hours}, "
              f"giá {with_price}).",
              f"- Khách sạn / lựa chọn phòng: **{len(hotels)}**.",
              f"- Giá phương tiện: **{len(transport)}** tuyến.", "",
              "### Điểm tham quan", "",
              "| Tên | Loại | Giá vé người lớn (VND) | Giờ mở cửa | Thời lượng | Nguồn | Ghi chú |",
              "|---|---|---|---|---|---|---|"]
    for r in sorted(attrs, key=lambda r: (r.get("category") or "", r["name"])):
        for key in ("priceSourceUrl", "openingHoursSourceUrl", "durationSourceUrl", "sourceUrl"):
            if r.get(key):
                all_urls[r[key]] += 1
        dur = f"{r.get('durationMin')} phút" + (" (nguồn)" if r.get("durationStatus") == "SOURCED" else "")
        lines.append(f"| {r['name']} | {r.get('category')} | {price_text(r)} | {r.get('openingHours') or '—'} "
                     f"| {dur} | {source_text(r)} | {notes(r)} |")
    conflicts = sorted((r for r in attrs if r.get("coordinateConflictKm")),
                       key=lambda r: -r["coordinateConflictKm"])
    if conflicts:
        lines += ["", "**Toạ độ cần kiểm tra trên bản đồ** (OpenStreetMap / bảng tổng hợp):", ""]
        for r in conflicts:
            imp = r.get("importedFrom") or {}
            t = r["userProvidedTable"]
            lines.append(f"- {r['name']}: {r['latitude']:.5f}, {r['longitude']:.5f} "
                         f"([OpenTripMap]({imp.get('sourceUrl')})) / {t['latitude']}, {t['longitude']} "
                         f"— lệch {r['coordinateConflictKm']} km")

    priced = [h for h in hotels if h.get("pricePerRoomNightVnd") is not None]
    usd_only = [h for h in hotels if h.get("priceStatus") == "REFERENCE_ONLY"]
    far = [h for h in hotels if h.get("distanceNote")]
    miss = Counter(f for h in hotels for f in h.get("missingFields", []))
    lows = [h["pricePerRoomNightVnd"] for h in priced]
    lines += ["", "### Khách sạn", "",
              f"- Có giá VND: {len(priced)}/{len(hotels)}"
              + (f", từ {vnd(min(lows))} đến {vnd(max(h['priceRangeVnd']['max'] for h in priced))} VND/đêm"
                 if lows else "") + ".",
              f"- Có toạ độ: {sum(h.get('latitude') is not None for h in hotels)}/{len(hotels)}."]
    if usd_only:
        lines.append(f"- {len(usd_only)} listing Booking.com chỉ có giá USD, chưa có toạ độ: "
                     + ", ".join(h["name"] for h in usd_only) + ".")
    if far:
        lines.append("- Ở xa khu trung tâm: " + "; ".join(f"{h['name']} ({h['distanceNote'].split(';')[0]})"
                                                          for h in far) + ".")
    conflict_notes = [h for h in hotels if "differ widely" in (h.get("priceNotes") or "")]
    for h in conflict_notes:
        lines.append(f"- {h['name']}: bảng tổng hợp và Booking.com lệch nhiều về giá; cần kiểm tra lại.")
    if miss:
        lines.append("- Trường còn thiếu (số bản ghi): "
                     + ", ".join(f"{FIELD_VI.get(k, k)} {v}" for k, v in miss.most_common()) + ".")

    lines += ["", "### Giá phương tiện", "", "| Từ | Đến | Loại | Giá (VND/người, 1 chiều) | Nguồn |",
              "|---|---|---|---|---|"]
    for t in transport:
        all_urls[t["sourceUrl"]] += 1
        lines.append(f"| {t['from']} | {t['to']} | {t['kindOfTransport']} | {vnd(t['price'])} "
                     f"| [{t['sourceUrl'].split('/')[2]}]({t['sourceUrl']}) |")
    lines.append("")

lines += [
    "## Lưu ý về giá phương tiện",
    "",
    "- Giá máy bay là giá một chiều thấp nhất Vexere hiển thị ngày 05/12/2026; thay đổi theo ngày bay.",
    "- TP.HCM → Đà Lạt (249.000đ) là giá giường nằm đôi nhà xe Trung Đức Phát trên Vexere.",
    "- TP.HCM → Châu Đốc (150.000đ, nhà xe Hùng Cường) lấy từ một bài blog (mia.vn).",
    "- Cần Thơ → Châu Đốc (140.000đ) và Đồng Tháp → Châu Đốc (100.000đ) là giá thấp nhất của cả tuyến trên "
    "MoMo (tuyến có điểm trả tại Châu Đốc); MoMo không ghi giá riêng cho Châu Đốc.",
    "- Chưa có: tàu hoặc xe khách Hà Nội/Huế → Đồng Hới.",
    "",
    "## Danh sách nguồn web",
    "",
]
lines += [f"- {u}" for u in sorted(all_urls)]
lines.append("")

with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(lines))
print("wrote", OUT, len(lines), "lines")
