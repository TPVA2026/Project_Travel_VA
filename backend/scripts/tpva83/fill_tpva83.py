"""TPVA-83: curate Da Lat, Phong Nha - Dong Hoi and Chau Doc data in place.

Run from backend/app/data. Keeps existing OpenTripMap IDs and coordinates,
moves the OpenTripMap provenance to importedFrom, and adds sourced facts.
"""
import glob
import json
import os
import sys

CHECKED = "2026-12-05"
DATA = sys.argv[1]
# Category per curated ID, used when attractions are still a single attractions.json.
CATEGORY = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cat83.json")))

# Sources ------------------------------------------------------------------
FINHAY = "https://www.finhay.com.vn/dia-diem-du-lich-da-lat"
VW_FLOWER = "https://vinwonders.com/vi/wonderpedia/news/vuon-hoa-thanh-pho-da-lat/"
VW_LOVE = "https://vinwonders.com/vi/wonderpedia/news/thung-lung-tinh-yeu-da-lat/"
JB_PRICES = "https://junglebosstours.com/vi/kham-pha/blog-du-lich/gia-ve-diem-du-lich-quang-binh-1-ngay"
JB_PARADISE = "https://junglebosstours.com/vi/kham-pha/blog-du-lich/dong-thien-duong-quang-binh"
JB_MOOC = "https://junglebosstours.com/vi/kham-pha/blog-du-lich/suoi-nuoc-mooc-quang-binh"
JB_DONGHOI = "https://junglebosstours.com/vi/kham-pha/blog-du-lich/du-lich-dong-hoi-quang-binh"
VT_PHONGNHA = "https://www.vietnamtourism.com/vi/ve-vuon-quoc-gia-phong-nha-ke-bang-huong-dan-gia-2026-va-cac"
VP_QBQ = "https://vinpearl.com/vi/ghe-tham-di-tich-lich-su-tram-nam-tuoi-quang-binh-quan"
VP_TAMTOA = "https://vinpearl.com/vi/kham-pha-ve-dep-doc-dao-cua-nha-tho-tam-toa-quang-binh"
VT_CHAUDOC = "https://www.vietnamtourism.com/vi/huong-dan-du-lich-chau-doc-nui-sam-rung-tra-su-nha-be"
VNE_CHAUDOC = "https://vnexpress.net/cam-nang-du-lich-chau-doc-4733356.html"
VW_TRASU = "https://vinwonders.com/vi/wonderpedia/news/rung-tram-tra-su-an-giang/"
MS_TRASU = "https://mekongsmile.com/?p=68324"
VW_NUICAM = "https://vinwonders.com/vi/wonderpedia/news/khu-du-lich-lam-vien-nui-cam-an-giang/"
SPL_NUICAM = ("https://sunparadiseland.com/SunParadiseLandPhuQuoc/tin-tuc/"
              "cap-treo-nui-cam-kinh-nghiem-moi-nhat-2026-gia-ve-di-chuyen-va-trai-nghiem-tron-ven-34846")

EST_NOTE = "Planning allowance for this site type; no source states a visit length."


def a(id, name, nameEn, *, source, price=None, child=None, rng=None, priceSrc=None, priceNote=None,
      hours=None, hoursSrc=None, hoursNote=None, dur, durSrc=None, durNote=None, desc=None):
    return dict(id=id, name=name, nameEn=nameEn, source=source, price=price, child=child, rng=rng,
                priceSrc=priceSrc, priceNote=priceNote, hours=hours, hoursSrc=hoursSrc,
                hoursNote=hoursNote, dur=dur, durSrc=durSrc, durNote=durNote, desc=desc)


PLACES = {
    "LamDong": ("Da Lat", [
        a("OTM_VN_68_N6861462190", "Hồ Xuân Hương", "Xuan Huong Lake", source=FINHAY,
          price=0, child=0, priceSrc=FINHAY, priceNote="Source lists the lake as free (\"Miễn phí\").",
          dur=60),
        a("OTM_VN_68_W263418651", "Ga Đà Lạt", "Da Lat Railway Station", source=FINHAY,
          priceSrc=FINHAY,
          priceNote="No station entry price found. The optional Da Lat - Trai Mat train ride is listed at "
                    "60,000-148,000 VND per adult one way, depending on seat.",
          dur=45, durNote="Station visit allowance; the optional train ride takes about 30 minutes each way."),
        a("OTM_VN_68_Q10752061", "Vườn hoa thành phố Đà Lạt", "Da Lat Flower Park", source=VW_FLOWER,
          price=40000, child=20000, priceSrc=VW_FLOWER,
          priceNote="Children under 5 free. Single-entry ticket; source says prices may change yearly.",
          hours="07:00 - 18:00", hoursSrc=VW_FLOWER, dur=120, durSrc=VW_FLOWER,
          durNote="Source suggests a morning; 120 minutes is the planning allowance."),
        a("OTM_VN_68_N1492323130", "Biệt thự Hằng Nga (Crazy House)", "Crazy House", source=FINHAY,
          price=80000, child=30000, priceSrc=FINHAY,
          priceNote="Source gives about 80,000 VND per adult and 30,000 VND per child (1.2-1.4 m).",
          dur=60),
        a("OTM_VN_68_N5274759821", "Dinh III Bảo Đại", "Bao Dai Summer Palace (Palace III)", source=FINHAY,
          rng=(40000, 50000), child=25000, priceSrc=FINHAY,
          priceNote="Source is inconsistent: about 40,000 VND in the text, 50,000 VND in its price table.",
          dur=60),
        a("OTM_VN_68_N1160978725", "Thiền viện Trúc Lâm", "Truc Lam Zen Monastery", source=FINHAY,
          price=0, child=0, priceSrc=FINHAY, priceNote="Source lists the monastery as free (\"Miễn phí\").",
          dur=60),
        a("OTM_VN_68_N4502225092", "Thác Datanla", "Datanla Waterfall", source=FINHAY,
          price=50000, child=25000, priceSrc=FINHAY,
          priceNote="Gate ticket only. The alpine coaster is extra (about 200,000 VND return per source).",
          dur=90),
        a("OTM_VN_68_N2688028631", "Núi Langbiang", "Langbiang Mountain", source=FINHAY,
          price=60000, child=30000, priceSrc=FINHAY,
          priceNote="Gate ticket only. Shared jeep to the viewpoint about 120,000 VND per person return.",
          dur=180, durSrc=FINHAY,
          durNote="Source gives 3-4 hours to hike to the summit; jeep visitors need less."),
        a("OTM_VN_68_W473771564", "Thung lũng Tình Yêu", "Valley of Love", source=VW_LOVE,
          price=250000, child=125000, priceSrc=VW_LOVE,
          priceNote="Child price for 1-1.39 m; under 1 m free. Source table is headed 2024 (article dated "
                    "19/07/2025) and says prices may change. Horse carts and vintage cars are extra.",
          hours="07:00 - 17:00", hoursSrc=VW_LOVE, dur=180, durSrc=VW_LOVE,
          durNote="Source suggests a half-day session; 180 minutes is the planning allowance."),
        a("OTM_VN_68_N4004067949", "Chùa Linh Phước", "Linh Phuoc Pagoda", source=FINHAY,
          price=0, child=0, priceSrc=FINHAY, priceNote="Source lists the pagoda as free (\"Miễn phí\").",
          dur=60),
    ]),
    "QuangTri": ("Phong Nha - Dong Hoi", [
        a("OTM_VN_44_N3093700681", "Động Phong Nha", "Phong Nha Cave", source=JB_PRICES,
          price=150000, child=0, rng=(150000, 205000), priceSrc=JB_PRICES,
          priceNote="150,000 VND per visitor 1.3 m and over; under 1.3 m free. The boat is extra and sources "
                    "disagree: 550,000 VND per round-trip boat for up to 12 people (Jungle Boss) or 55,000 VND "
                    "per person (vietnamtourism.com). The range adds the per-person boat fare.",
          dur=150, durSrc=VT_PHONGNHA, durNote="Source gives 2-3 hours including the boat trip."),
        a("OTM_VN_44_N3499399985", "Động Tiên Sơn", "Tien Son Cave", source=JB_PRICES,
          price=80000, child=0, priceSrc=JB_PRICES,
          priceNote="80,000 VND per visitor 1.3 m and over; under 1.3 m free. Usually combined with the "
                    "Phong Nha Cave boat trip.",
          dur=60),
        a("OTM_VN_44_N2733843565", "Động Thiên Đường", "Paradise Cave", source=JB_PARADISE,
          price=250000, child=125000, priceSrc=JB_PARADISE,
          priceNote="Ticket for the 1 km walkway; electric car 20,000 VND extra. Child price for 1.1-1.3 m; "
                    "under 1.1 m free. The 7 km tour is 2,000,000 VND per guest.",
          hours="07:30 - 16:00", hoursSrc=JB_PARADISE,
          hoursNote="Source gives 07:00-16:30 in summer and 07:30-16:00 in winter; the shorter winter window "
                    "is used for planning.",
          dur=120, durSrc=VT_PHONGNHA, durNote="Sources give 1-2 hours (vietnamtourism.com) to 2-3 hours."),
        a("OTM_VN_44_N5063396623", "Sông Chày - Hang Tối", "Chay River - Dark Cave", source=JB_PRICES,
          rng=(150000, 270000), child=65000, priceSrc=JB_PRICES,
          priceNote="Standard tour (tour phổ thông): 150,000 VND low season to 270,000 VND peak season for "
                    "visitors 1.3 m and over; child (1.1-1.3 m) 65,000-110,000 VND. The exploration tour with "
                    "zipline and mud bath is 254,000-450,000 VND. vietnamtourism.com gives a single 350,000 VND fee.",
          dur=150, durSrc=VT_PHONGNHA, durNote="Source gives 2-3 hours."),
        a("OTM_VN_44_N4387487189", "Suối Nước Moọc", "Mooc Spring", source=JB_MOOC,
          rng=(80000, 180000), priceSrc=JB_MOOC,
          priceNote="Basic entry 80,000 VND per person; full-service package 180,000 VND (Jungle Boss Mooc "
                    "guide). The Jungle Boss price list gives 180,000 VND adult and 100,000 VND child (1.1-1.3 m). "
                    "Under 1 m free.",
          hours="07:45 - 16:30", hoursSrc=JB_MOOC,
          hoursNote="Ticket sales hours, every day including holidays.",
          dur=180, durSrc=JB_MOOC, durNote="Source recommends 3-4 hours (half a day)."),
        a("OTM_VN_44_N4801183023", "Vườn thực vật Phong Nha", "Phong Nha Botanic Garden", source=JB_PRICES,
          price=40000, priceSrc=JB_PRICES, priceNote="40,000 VND per visitor; no child price found.",
          dur=120),
        a("OTM_VN_44_Q1960947", "Biển Nhật Lệ", "Nhat Le Beach", source=JB_DONGHOI,
          priceNote="No source states an entry fee or that entry is free; left unknown.",
          dur=120),
        a("OTM_VN_44_N8706712863", "Quảng Bình Quan", "Quang Binh Gate", source=VP_QBQ,
          priceNote="No ticket price found; left unknown.", dur=30),
        a("OTM_VN_44_W343077412", "Chứng tích nhà thờ Tam Tòa", "Tam Toa Church Ruins", source=VP_TAMTOA,
          priceNote="No ticket price found; left unknown.", dur=30),
    ]),
    "AnGiang": ("Chau Doc", [
        a("OTM_VN_91_W170294233", "Miếu Bà Chúa Xứ Núi Sam", "Ba Chua Xu Temple", source=VT_CHAUDOC,
          priceNote="No ticket price found; left unknown.",
          dur=60, durSrc=VT_CHAUDOC, durNote="Source gives 45-60 minutes."),
        a("OTM_VN_91_N4293357289", "Núi Sam", "Sam Mountain", source=VT_CHAUDOC, priceSrc=VNE_CHAUDOC,
          priceNote="No entry price found. Optional cable car: 150,000 VND per adult round trip "
                    "(VnExpress, April 2024).",
          dur=120, durSrc=VT_CHAUDOC, durNote="Source gives 1-2 hours for the summit."),
        a("OTM_VN_91_N1814474832", "Chùa Tây An", "Tay An Pagoda", source=VT_CHAUDOC,
          priceNote="No ticket price found; left unknown.",
          dur=30, durSrc=VT_CHAUDOC, durNote="Source gives 30 minutes."),
        a("OTM_VN_91_N4375003791", "Lăng Thoại Ngọc Hầu", "Thoai Ngoc Hau Tomb", source=VT_CHAUDOC,
          priceNote="No ticket price found; left unknown.",
          dur=20, durSrc=VT_CHAUDOC, durNote="Source gives 20 minutes."),
        a("OTM_VN_91_W696698299", "Chùa Hang (Phước Điền Tự)", "Hang Pagoda", source=VT_CHAUDOC,
          priceNote="No ticket price found; left unknown.",
          dur=30, durSrc=VT_CHAUDOC, durNote="Source gives 30 minutes."),
        a("OTM_VN_91_N3913935263", "Thánh đường Mubarak", "Mubarak Mosque", source=VT_CHAUDOC,
          priceNote="No ticket price found; left unknown.", dur=30),
        a("OTM_VN_91_N5520336324", "Làng bè Châu Đốc", "Chau Doc Floating Village", source=VT_CHAUDOC,
          priceSrc=VT_CHAUDOC,
          priceNote="No per-person price. Boat hire is 150,000-200,000 VND per hour per boat (July 2026 "
                    "guidance); the ferry is 5,000 VND each way. Source notes the fish-farm houses are not a "
                    "floating market.",
          dur=60),
        a("OTM_VN_91_N4303562091", "Rừng tràm Trà Sư", "Tra Su Cajuput Forest", source=MS_TRASU,
          price=120000, child=0, rng=(120000, 270000), priceSrc=MS_TRASU,
          priceNote="Entrance 120,000 VND; children under 1.3 m free (sources differ on the band). Boats are "
                    "extra; entrance plus both boat rides is 270,000 VND per adult (mekongsmile, Aug 2026). "
                    "The observation tower is not included.",
          hours="06:30 - 18:00", hoursSrc=MS_TRASU,
          dur=150, durSrc=MS_TRASU, durNote="Source suggests 2-3 hours."),
        a("OTM_VN_91_N4991925425", "Núi Cấm (Khu du lịch Lâm Viên Núi Cấm)", "Cam Mountain", source=VW_NUICAM,
          price=20000, child=10000, priceSrc=VW_NUICAM,
          priceNote="Gate ticket only. Cable car round trip is extra and sources disagree: 200,000-220,000 VND "
                    "(Sun Paradise Land, Feb 2026) or 350,000 VND (VinWonders, Oct 2025).",
          hours="07:30 - 17:00", hoursSrc=SPL_NUICAM,
          hoursNote="Cable car operating hours; may change with weather.",
          dur=240),
    ]),
}

DEST = {"LamDong": "VN_68", "QuangTri": "VN_44", "AnGiang": "VN_91"}


def curate(rec, spec, hub, category):
    otm = {k: rec.get(k) for k in ("source", "sourceId", "sourceUrl", "name", "kinds", "rate")}
    unverified = []
    rec.update({
        "name": spec["name"], "nameEn": spec["nameEn"], "city": hub, "cityEn": hub,
        "category": category,
        "source": "TPVA-83 curated", "sourceUrl": spec["source"],
        "importedFrom": otm,
        "coordinateSourceUrl": otm["sourceUrl"], "coordinateKind": "OPENTRIPMAP_POINT",
        "curatedOn": CHECKED,
    })
    for key in ("sourceId", "kinds", "rate"):
        rec.pop(key, None)
    rec["priceVnd"] = spec["price"]
    rec["priceScope"] = "perPerson"
    if spec["price"] is not None or spec["child"] is not None:
        rec["ticketPricesVnd"] = {"adult": spec["price"], "child": spec["child"]}
    if spec["rng"]:
        rec["priceRangeVnd"] = {"min": spec["rng"][0], "max": spec["rng"][1], "scope": "perPerson"}
    known_price = spec["price"] is not None or spec["rng"] is not None
    rec["priceStatus"] = "ESTIMATED" if known_price else "UNKNOWN"
    rec["priceSourceUrl"] = spec["priceSrc"] if known_price or spec["priceSrc"] else None
    rec["priceNotes"] = spec["priceNote"]
    rec["priceCheckedOn"] = CHECKED
    if known_price and spec["price"] != 0:
        unverified.append("priceVnd")
    rec["openingHours"] = spec["hours"]
    rec["openingHoursSourceUrl"] = spec["hoursSrc"]
    if spec["hoursNote"]:
        rec["openingHoursNotes"] = spec["hoursNote"]
    if spec["hours"]:
        unverified.append("openingHours")
    rec["durationMin"] = spec["dur"]
    rec["durationStatus"] = "SOURCED" if spec["durSrc"] else "ESTIMATED"
    rec["durationSourceUrl"] = spec["durSrc"]
    rec["durationEstimateNote"] = spec["durNote"] or EST_NOTE
    rec["unverifiedFields"] = unverified
    missing = [f for f, v in (("priceVnd", known_price), ("openingHours", spec["hours"])) if not v]
    rec["missingFields"] = missing
    rec["intro"] = f"{spec['nameEn']} ({spec['name']}) in the {hub} area."
    rec["introEvidence"] = "curated_name"
    rec["introSources"] = [spec["source"]]


def write(path, rows):
    with open(path, "w", encoding="utf-8", newline="\r\n") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


for folder, (hub, specs) in PLACES.items():
    by_id = {s["id"]: s for s in specs}
    done = set()
    split = glob.glob(os.path.join(DATA, folder, "attractions", "*.json"))
    files = {p: json.load(open(p, encoding="utf-8"))
             for p in (split or [os.path.join(DATA, folder, "attractions.json")])}
    changed = set()
    for path, rows in list(files.items()):
        for rec in list(rows):
            if rec["id"] not in by_id:
                continue
            curate(rec, by_id[rec["id"]], hub, CATEGORY[rec["id"]])
            done.add(rec["id"])
            changed.add(path)
            # Split layout: a curated record moves to the file of its category.
            target = os.path.join(DATA, folder, "attractions", CATEGORY[rec["id"]] + ".json")
            if split and target != path:
                rows.remove(rec)
                files[target].append(rec)
                changed.add(target)
    for path in changed:
        write(path, files[path])
    missing = set(by_id) - done
    assert not missing, (folder, missing)
    print(folder, "curated", len(done))

# Hotels -------------------------------------------------------------------
BK = "https://www.booking.com/hotel/vn/{}.html"
CITY = {"LamDong": "https://www.booking.com/city/vn/dalat.html",
        "QuangTri": ["https://www.booking.com/city/vn/dong-hoi.html", "https://www.booking.com/city/vn/phong-nha.html"],
        "AnGiang": "https://www.booking.com/city/vn/chau-doc.html"}


def h(slug, name, area, usd, basis, extraction, url_slug=None):
    return dict(slug=slug, name=name, area=area, usd=usd, basis=basis, extraction=extraction, url_slug=url_slug)


# Da Lat and Phong Nha - Dong Hoi lodging comes only from the user's table
# (merge_user_table.py). Their Booking.com city listings had USD from-prices and
# no coordinates, so they were dropped. Chau Doc keeps the five listings that
# match rows of the table.
HOTELS = {
    "LamDong": ("Da Lat", CITY["LamDong"], []),
    "QuangTri": ("Phong Nha - Dong Hoi", None, []),
    "AnGiang": ("Chau Doc", CITY["AnGiang"], [
        h("VICTORIA", "Victoria Chau Doc Hotel", "Chau Doc, Bassac riverfront", 94.41, "PRICE_FROM_1_NIGHT_2_ADULTS", "VERBATIM", "victoria-chau-doc"),
        h("CHAU_PHO", "Chau Pho Hotel", "Chau Doc", 42.68, "PRICE_FROM_1_NIGHT_2_ADULTS", "VERBATIM", "khach-san-chau-pho"),
        h("PARIS", "Paris Hotel Châu Đốc", "Chau Doc", 28.38, "PRICE_FROM_1_NIGHT_2_ADULTS", "VERBATIM", "paris-chau-doc"),
        h("CK", "The CK Hotel", "Chau Doc", 23.95, "PRICE_FROM_1_NIGHT_2_ADULTS", "VERBATIM", "trung-nguyen"),
        h("DONG_BAO", "Dong Bao Hotel", "Chau Doc", 11.18, "PRICE_FROM_1_NIGHT_2_ADULTS", "VERBATIM", "dong-bao"),
    ]),
}

for folder, (hub, city_page, specs) in HOTELS.items():
    rows = []
    for s in specs:
        page = city_page or (CITY["QuangTri"][1] if s["area"] == "Phong Nha" else CITY["QuangTri"][0])
        missing = ["pricePerRoomNightVnd", "roomType", "capacityAdults", "address", "latitude", "longitude"]
        note = ("Booking.com city listing shows a USD from-price without stay dates, taxes or room type; "
                "it is kept as a reference and not converted to VND.")
        if s["extraction"] == "PAGE_SUMMARY":
            note += " The figure came from a summary of the fetched page, not verbatim text; re-check it."
        if s["usd"] is None:
            note = "Listed on the Booking.com city page without a price."
        rows.append({
            "id": f"HOTEL_{DEST[folder]}_{s['slug']}",
            "destinationId": DEST[folder],
            "city": hub, "cityEn": hub,
            "name": s["name"], "nameEn": s["name"], "area": s["area"],
            "address": None, "latitude": None, "longitude": None,
            "propertyType": "hotel",
            "roomType": None, "capacityAdults": None,
            "pricePerRoomNightVnd": None, "currency": "VND",
            "priceStatus": "REFERENCE_ONLY",
            "source": "Booking.com",
            "sourceUrl": BK.format(s["url_slug"]) if s["url_slug"] else page,
            "priceNotes": note,
            "bookingComListing": {
                "cityPageUrl": page, "accessedOn": CHECKED, "snapshotType": "INDEXED_PUBLIC_LISTING",
                "priceUsd": s["usd"], "priceCurrency": "USD" if s["usd"] is not None else None,
                "priceBasis": s["basis"], "extraction": s["extraction"],
                "liveAvailabilityVerified": False, "quote": None,
            },
            "missingFields": missing,
        })
    write(os.path.join(DATA, folder, "accomodation.json"), rows)
    print(folder, "hotels", len(rows))

# Transport ----------------------------------------------------------------
VX = "https://vexere.com/vn/ve-may-bay/{}"


def t(folder, n, frm, fid, to, kind, price, url, note):
    return {
        "id": f"TPVA83_{folder.upper()}_TRANSPORT_{n:02d}", "destinationId": DEST[folder],
        "fromDestinationId": fid, "from": frm, "to": to, "kindOfTransport": kind, "price": price,
        "currency": "VND", "priceScope": "perPerson", "tripType": "oneWay", "passengerType": "adult",
        "serviceFeesIncluded": True, "priceStatus": "ESTIMATED", "sourceUrl": url,
        "sourceStatus": "PROVIDED", "excludedCosts": ["terminalTransfers"],
    }


TRANSPORT = {
    "LamDong": [
        t("LamDong", 1, "Ho Chi Minh City", "HCM", "Da Lat", "bus", 249000,
          "https://vexere.com/vi-VN/ve-xe-khach-tu-sai-gon-di-da-lat-lam-dong-129t23991.html", ""),
        t("LamDong", 2, "Ho Chi Minh City", "HCM", "Da Lat", "flight", 1110781,
          VX.format("tu-sai-gon-di-da-lat-lam-dong.29.457.vi"), ""),
        t("LamDong", 3, "Hanoi", "VN_01", "Da Lat", "flight", 1542781,
          VX.format("tu-ha-noi-di-da-lat.24.457.vi"), ""),
    ],
    "QuangTri": [
        t("QuangTri", 1, "Hanoi", "VN_01", "Dong Hoi", "flight", 787181,
          VX.format("tu-ha-noi-di-quang-binh.24.46.vi"), ""),
        t("QuangTri", 2, "Ho Chi Minh City", "HCM", "Dong Hoi", "flight", 1542781,
          VX.format("tu-ho-chi-minh-di-quang-binh.29.46.vi"), ""),
    ],
    "AnGiang": [
        t("AnGiang", 1, "Ho Chi Minh City", "HCM", "Chau Doc", "bus", 150000,
          "https://mia.vn/cam-nang-du-lich/xe-khach-hung-cuong-17835", ""),
        # Route-wide lowest fares; the routes drop off in Chau Doc but no Chau Doc fare is listed.
        t("AnGiang", 2, "Can Tho", "VN_92", "Chau Doc", "bus", 140000,
          "https://www.momo.vn/ve-xe/ve-xe-khach-tu-can-tho-di-an-giang", ""),
        t("AnGiang", 3, "Dong Thap", "VN_82", "Chau Doc", "bus", 100000,
          "https://www.momo.vn/ve-xe/ve-xe-khach-tu-dong-thap-di-an-giang", ""),
    ],
}
for folder, rows in TRANSPORT.items():
    write(os.path.join(DATA, folder, "transport.json"), rows)
    print(folder, "transport", len(rows))
