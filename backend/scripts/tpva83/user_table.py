"""Read the user's compiled table and place its coordinates on records.

Supports the 8-column table (v1) and the 15-column table with addresses and
coordinates (v3). The header repeats "price", so columns are read by position.
"""
import csv
import math

V1 = ["city", "hotel", "hotel price", "hotel map", "name", "map", "price", "hours"]
V3 = ["city", "hotel", "hotel price", "hotel address", None, "hotel lat", "hotel lon", "hotel map",
      "name", None, "lat", "lon", "map", "price", "hours"]
# Older key names used by merge_user_table.py.
ALIASES = {"thành phố": "city", "accomodation": "hotel", "link googlmap của accomodation": "hotel map",
           "tham quan": "name", "link googlmap của tham quan": "map", "open-close time": "hours"}
CONFLICT_KM = 1.0


def _number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def load_rows(path):
    raw = list(csv.reader(open(path, encoding="utf-8"), delimiter="|"))
    cols = V3 if len(raw[0]) >= len(V3) else V1
    rows = []
    for values in raw[1:]:
        values = values + [""] * (len(cols) - len(values))
        row = {key: value.strip() for key, value in zip(cols, values) if key}
        for key in ("hotel lat", "hotel lon", "lat", "lon"):
            row[key] = _number(row.get(key))
        for old, new in ALIASES.items():
            row[old] = row.get(new, "")
        rows.append(row)
    return rows


def km(lat1, lon1, lat2, lon2):
    """Haversine distance in km."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def apply_coords(rec, row):
    """Use the table's point for records without one or with a coarse Wikidata point.

    A point from an OpenStreetMap object is kept; the table's point is stored
    next to it and a difference above CONFLICT_KM is flagged for review.
    """
    lat, lon = row.get("lat"), row.get("lon")
    if lat is None or lon is None:
        return
    table = rec.setdefault("userProvidedTable", {})
    table["latitude"], table["longitude"] = lat, lon
    imported = rec.get("importedFrom") or {}
    coarse = str(imported.get("sourceId") or "").startswith("Q")
    if rec.get("latitude") is None or coarse:
        if rec.get("latitude") is not None:
            imported["coordinates"] = {"latitude": rec["latitude"], "longitude": rec["longitude"],
                                       "kind": "WIKIDATA_POINT"}
        rec["latitude"], rec["longitude"] = lat, lon
        rec["coordinateSourceType"] = "user_provided_table"
        rec["coordinateSourceUrl"] = row.get("map") or None
        rec["coordinateKind"] = "USER_PROVIDED_POINT"
        rec.pop("coordinateConflictKm", None)
        rec["missingFields"] = [f for f in rec.get("missingFields", []) if f not in ("latitude", "longitude")]
    else:
        gap = round(km(rec["latitude"], rec["longitude"], lat, lon), 2)
        if gap > CONFLICT_KM:
            rec["coordinateConflictKm"] = gap
