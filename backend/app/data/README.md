# Dataset by destination

Each entry in `destinations.json` declares a `dataFolder`. Empty collections are
JSON arrays `[]`.

| File | Contents |
| --- | --- |
| destinations.json | 11 destinations: the ten pilot destinations plus Nha Trang |
| `<dataFolder>/restaurants.json` | Dining venues for that destination |
| `<dataFolder>/attractions/{sightseeing,culture,nature,relaxation}.json` | Places grouped by primary category |
| `<dataFolder>/accomodation.json` | Lodging room/rate options for that destination |
| `<dataFolder>/transport.json` | Reference transport fares to that destination; `[]` when unavailable |

Examples: `Hue/`, `NhaTrang/`, `DaNang/`, `HoChiMinh/`. Folder names use
unaccented PascalCase. The lodging filename is intentionally `accomodation.json`.
The loader validates folder names, unique IDs and each record's `destinationId`.
The loader combines the four attraction files into the existing `attractions`
collection. Transport references use
`app/schemas/transport_reference.py`. The former root collection files are removed.

Planning resolves the request destination through `destinations.json` before
opening place files. For example, `Huế`/`Hue`/`H` reads only
`Hue/attractions/*.json`, `Hue/restaurants.json`, `Hue/accomodation.json` and
`Hue/transport.json`, plus
shared route evidence. Generate, Evaluate, Rank and revision use this scoped
loader. The destination list and input validation read only the manifest.
Place-name requests from the UI include the destination to use the same scope.
`load_dataset()` without arguments remains available for nationwide discovery;
`load_dataset(request=...)` with a missing/unknown/ambiguous destination returns
an empty dataset rather than opening every folder.

Store each attraction in one category file. For the initial split, a specific
curated `interestTags` value took priority. OpenTripMap records were grouped by
their `kinds`: relaxation (such as beaches and parks), then nature, then culture
(including historic and religious sites). General or unmatched records went
into `sightseeing.json`. Later records use their `category` field. The split
preserves the original IDs and metadata.

Every place references destinations.json through destinationId. Place IDs were
preserved. Province IDs H (Hue), HCM and NT are legacy IDs kept for compatibility;
NT now labels Khanh Hoa, retains Nha Trang as name/legacyCity and VN_56 as an
explicit alias. Imported VN_56 place references were remapped to NT and retain
legacyDestinationId. No ambiguous physical-place duplicates were auto-merged.

The attraction with mixed restaurant/religion tags remains flagged for manual
classification review. Dining currently covers Hue only; it is not a complete
nationwide restaurant inventory. Lodging includes room/rate options and sourced
properties imported from main; records without dated quotes remain unknown.
Multiple room options may belong to the same hotel. Estimated prices remain ESTIMATED.

For Hue itinerary generation, the 10 curated attractions and 10 curated dining
venues form the planning set. Imported OpenTripMap records remain available for
discovery; their coordinates alone do not establish an entrance, opening hours,
ticket price, or visit duration. Numeric dining estimates and any attraction
price with an unverified price field or scope must be treated as UNVERIFIED by
the candidate generator and cost evaluator. A missing price stays NO_DATA,
not zero.

travel_matrix.json is the only source of route evidence; there is no external
routing service.
They are not substitutes for exact visitor hours or booking quotes.

`Hue/transport.json` preserves the nine reference transport fares imported from
main. Other destinations currently have empty transport arrays. The confirmed MVP
policy uses VND per adult, one-way, with service fees included, fixed for all
dates. Terminal transfers are excluded. Sources remain pending (`sourceUrl: null`);
these are ESTIMATED references, not verified booking quotes. The projection uses
the cheapest fare matching the origin and requested modes, multiplies it by the
traveler count once, and never adds an inferred return fare. With no mode selected,
the cheapest available mode is explicitly labelled as a projection assumption.
Unmatched routes/modes remain unknown. Verified totals and budget feasibility do
not treat these estimates as confirmed spend.

archive/legacy-20261112 holds the exact pre-migration source snapshots, including
the former OpenTripMap and Hue enrichment files. They are not read at runtime.
The OpenTripMap import tooling has been removed; curated canonical data is
edited directly.

Backend compatibility: per-destination restaurants.json is combined as dining and
accomodation.json as hotels. The date-independent demo cost projection still
labels hotel from-prices and published meal estimates separately from verified
totals. TRAVEL_DATASET_PROFILE is no longer used by the loader.

## Destination folders

Set `TRAVEL_DATA_DIR` in `backend/.env` to load the dataset from another
checkout. The directory should contain `destinations.json`, the matching
destination folders, and `travel_matrix.json`. The loader accepts either
`attractions.json` or the four category files under `attractions/`.
Restart the backend after changing this setting.

The ten pilot destinations use English in the primary display fields.
Vietnamese destination aliases remain available for lookup, and source names
and URLs are retained for attribution. Attractions have an English `intro`
and `nameEn`; descriptions use
`descriptionEn` where available. Other display fields include `cityEn`,
`addressEn`, `openingHoursEn`, `priceDisplayEn`, `bestTimeToVisitEn`,
`fromEn` and `toEn`. OpenTripMap introductions for sparsely documented
places use the recorded name and classification.

| ID | Destination | Folder |
| --- | --- | --- |
| H | Huế | `Hue/` |
| NT | Khánh Hoà | `NhaTrang/` |
| HCM | Thành phố Hồ Chí Minh | `HoChiMinh/` |
| VN_01 | Hà Nội | `HaNoi/` |
| VN_04 | Cao Bằng | `CaoBang/` |
| VN_08 | Tuyên Quang | `TuyenQuang/` |
| VN_11 | Điện Biên | `DienBien/` |
| VN_12 | Lai Châu | `LaiChau/` |
| VN_14 | Sơn La | `SonLa/` |
| VN_15 | Lào Cai | `LaoCai/` |
| VN_19 | Thái Nguyên | `ThaiNguyen/` |
| VN_20 | Lạng Sơn | `LangSon/` |
| VN_22 | Quảng Ninh | `QuangNinh/` |
| VN_24 | Bắc Ninh | `BacNinh/` |
| VN_25 | Phú Thọ | `PhuTho/` |
| VN_31 | Hải Phòng | `HaiPhong/` |
| VN_33 | Hưng Yên | `HungYen/` |
| VN_37 | Ninh Bình | `NinhBinh/` |
| VN_38 | Thanh Hoá | `ThanhHoa/` |
| VN_40 | Nghệ An | `NgheAn/` |
| VN_42 | Hà Tĩnh | `HaTinh/` |
| VN_44 | Quảng Trị | `QuangTri/` |
| VN_48 | Đà Nẵng | `DaNang/` |
| VN_51 | Quảng Ngãi | `QuangNgai/` |
| VN_52 | Gia Lai | `GiaLai/` |
| VN_66 | Đắk Lắk | `DakLak/` |
| VN_68 | Lâm Đồng | `LamDong/` |
| VN_75 | Đồng Nai | `DongNai/` |
| VN_80 | Tây Ninh | `TayNinh/` |
| VN_82 | Đồng Tháp | `DongThap/` |
| VN_86 | Vĩnh Long | `VinhLong/` |
| VN_91 | An Giang | `AnGiang/` |
| VN_92 | Cần Thơ | `CanTho/` |
| VN_96 | Cà Mau | `CaMau/` |
