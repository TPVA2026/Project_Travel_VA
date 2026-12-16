"""Collect OpenStreetMap opening_hours candidates for Hue project places.

By default this script only creates a review CSV. Pass --apply-simple-matches
to update unique, close matches whose schedule applies every day and can be
represented by the app's simple time-range format. OpenStreetMap data is under
the ODbL; retain attribution when using it.
"""

from __future__ import annotations

import argparse
import csv
from datetime import date
import json
import math
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DATA_FILES = (
    "backend/app/data/Hue/attractions/culture.json",
    "backend/app/data/Hue/attractions/nature.json",
    "backend/app/data/Hue/attractions/relaxation.json",
    "backend/app/data/Hue/attractions/sightseeing.json",
    "backend/app/data/Hue/restaurants.json",
)
ENDPOINTS = (
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
)
USER_AGENT = "TravelVA-Hue-OpeningHoursResearch/1.0 (educational project)"
SIMPLE_HOURS = re.compile(
    r"^(?:24/7|(?:Mo|Tu|We|Th|Fr|Sa|Su|PH|SH,?\s*)*\s*"
    r"\d{1,2}:\d{2}-\d{1,2}:\d{2}"
    r"(?:;\s*\d{1,2}:\d{2}-\d{1,2}:\d{2})*)$"
)


def normalize(value: str) -> str:
    value = value.lower().replace("đ", "d")
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", value)


def distance_m(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    rad = math.pi / 180
    d_lat, d_lon = (b_lat - a_lat) * rad, (b_lon - a_lon) * rad
    h = math.sin(d_lat / 2) ** 2 + math.cos(a_lat * rad) * math.cos(
        b_lat * rad
    ) * math.sin(d_lon / 2) ** 2
    return 6_371_000 * 2 * math.atan2(math.sqrt(h), math.sqrt(1 - h))


def load_places() -> list[dict]:
    places = []
    for relative in DATA_FILES:
        path = ROOT / relative
        for row in json.loads(path.read_text(encoding="utf-8")):
            lat, lon = row.get("latitude"), row.get("longitude")
            if lat is None or lon is None:
                continue
            places.append(
                {
                    "id": str(row.get("id", "")),
                    "name": str(row.get("name", "")),
                    "file": relative,
                    "lat": float(lat),
                    "lon": float(lon),
                    "current_hours": str(row.get("openingHours", "")),
                }
            )
    return places


def fetch_osm() -> list[dict]:
    # Bbox covers all Hue attractions/restaurants currently in the project data.
    query = (
        "[out:json][timeout:180];"
        "(nwr(16.00,107.00,16.75,108.20)[\"opening_hours\"];);"
        "out center tags;"
    )
    body = urlencode({"data": query}).encode()
    last_error: Exception | None = None
    for endpoint in ENDPOINTS:
        for attempt in range(2):
            request = Request(
                endpoint,
                data=body,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                },
                method="POST",
            )
            try:
                with urlopen(request, timeout=240) as response:
                    return json.loads(response.read().decode("utf-8"))["elements"]
            except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt == 0:
                    time.sleep(4)
    raise RuntimeError(f"Overpass endpoints failed: {last_error}")


def candidate_fields(element: dict) -> tuple[float, float, list[str], str, str]:
    if element.get("lat") is not None:
        lat, lon = float(element["lat"]), float(element["lon"])
    else:
        lat, lon = float(element["center"]["lat"]), float(element["center"]["lon"])
    tags = element.get("tags", {})
    names = [
        tags.get(key)
        for key in ("name", "name:vi", "name:en", "alt_name", "official_name")
        if tags.get(key)
    ]
    url = f"https://www.openstreetmap.org/{element['type']}/{element['id']}"
    return lat, lon, names, tags.get("opening_hours", ""), url


def make_report(places: list[dict], elements: list[dict]) -> list[dict]:
    candidates = [(*candidate_fields(element), element) for element in elements]
    report = []
    for place in places:
        expected_names = {normalize(place["name"])}
        matches = []
        for lat, lon, names, hours, url, _element in candidates:
            meters = distance_m(place["lat"], place["lon"], lat, lon)
            exact_name = any(normalize(name) in expected_names for name in names)
            if meters <= 200 and exact_name:
                matches.append((meters, names, hours, url))
        matches.sort(key=lambda match: match[0])
        if not matches:
            report.append(
                {
                    "placeId": place["id"],
                    "name": place["name"],
                    "file": place["file"],
                    "currentHours": place["current_hours"],
                    "matchedNames": "",
                    "osmHours": "",
                    "distanceMeters": "",
                    "osmUrl": "",
                    "matchCount": 0,
                    "decision": "NO_OSM_MATCH",
                    "attribution": "© OpenStreetMap contributors (ODbL)",
                }
            )
            continue
        meters, names, hours, url = matches[0]
        simple = bool(normalize_osm_hours(hours))
        decision = (
            "HIGH_CONFIDENCE_SIMPLE"
            if len(matches) == 1 and meters <= 100 and simple
            else "AMBIGUOUS"
            if len(matches) > 1
            else "REVIEW"
        )
        report.append(
            {
                "placeId": place["id"],
                "name": place["name"],
                "file": place["file"],
                "currentHours": place["current_hours"],
                "matchedNames": " | ".join(names),
                "osmHours": hours,
                "distanceMeters": round(meters, 1),
                "osmUrl": url,
                "matchCount": len(matches),
                "decision": decision,
                "attribution": "© OpenStreetMap contributors (ODbL)",
            }
        )
    return report


def normalize_osm_hours(raw: str) -> str | None:
    """Normalize only schedules explicitly tagged for every day of the week."""
    value = raw.strip()
    if value == "24/7":
        return value
    if not value.startswith("Mo-Su "):
        return None
    value = value.removeprefix("Mo-Su ").strip()
    # OSM uses commas for multiple intervals; the app accepts semicolon spans.
    value = re.sub(r",\s*", "; ", value)
    if not SIMPLE_HOURS.fullmatch(value):
        return None
    return re.sub(r"(\d{1,2}:\d{2})-(\d{1,2}:\d{2})", r"\1 - \2", value)


def find_object_bounds(text: str, place_id: str) -> tuple[int, int]:
    match = re.search(r'"id"\s*:\s*' + re.escape(json.dumps(place_id)), text)
    if not match:
        raise ValueError(f"Could not find JSON record {place_id}")
    start = text.rfind("{", 0, match.start())
    depth = 0
    in_string = escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return start, index + 1
    raise ValueError(f"Could not find end of JSON record {place_id}")


def apply_simple_matches(rows: list[dict]) -> int:
    updates: dict[str, list[dict]] = {}
    for row in rows:
        hours = normalize_osm_hours(row.get("osmHours", ""))
        row["normalizedHours"] = hours or ""
        if row["decision"] == "HIGH_CONFIDENCE_SIMPLE" and hours:
            updates.setdefault(row["file"], []).append(row)

    changed = 0
    for relative, file_rows in updates.items():
        path = ROOT / relative
        text = path.read_text(encoding="utf-8")
        replacements = []
        for row in file_rows:
            start, end = find_object_bounds(text, row["placeId"])
            record = json.loads(text[start:end])
            if record.get("name") != row["name"]:
                raise ValueError(f"Name changed during match for {row['placeId']}")
            hours = row["normalizedHours"]
            record["openingHours"] = hours
            record["openingHoursEn"] = hours
            source = {
                "url": row["osmUrl"],
                "publisher": "OpenStreetMap contributors",
                "accessedOn": date.today().isoformat(),
                "fields": ["openingHours"],
                "reportedValues": {"openingHours": row["osmHours"]},
                "notes": "Community-mapped opening_hours tag; normalized from an every-day schedule. Not independently confirmed by the venue.",
                "attribution": "© OpenStreetMap contributors (ODbL)",
            }
            sources = record.setdefault("sources", [])
            if not any(item.get("url") == row["osmUrl"] for item in sources):
                sources.append(source)
            record["openingHoursEvidence"] = {
                "status": "SOURCE_REPORTED",
                "sourceUrl": row["osmUrl"],
                "checkedOn": date.today().isoformat(),
                "method": "openstreetmap_opening_hours_tag_exact_name_near_coordinate",
                "note": "OSM reports this schedule for every day of the week. It is machine-readable but has not been independently confirmed by the venue.",
            }
            record["openingHoursNote"] = "Schedule reported by OpenStreetMap; not independently confirmed by the venue."
            replacement = json.dumps(record, ensure_ascii=False, indent=2).replace("\n", "\n  ")
            replacements.append((start, end, replacement))
        for start, end, replacement in sorted(replacements, reverse=True):
            text = text[:start] + replacement + text[end:]
        json.loads(text)
        path.write_text(text, encoding="utf-8")
        changed += len(file_rows)
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "reports/hue_osm_opening_hours_review.csv",
        help="CSV output path (default: reports/hue_osm_opening_hours_review.csv)",
    )
    parser.add_argument(
        "--apply-simple-matches",
        action="store_true",
        help="Apply unique OSM matches under 100 m with an every-day simple schedule.",
    )
    args = parser.parse_args()
    places = load_places()
    print(f"Loaded {len(places)} project places", flush=True)
    elements = fetch_osm()
    print(f"Received {len(elements)} OSM elements with opening_hours", flush=True)
    rows = make_report(places, elements)
    updated = apply_simple_matches(rows) if args.apply_simple_matches else 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    high = sum(row["decision"] == "HIGH_CONFIDENCE_SIMPLE" for row in rows)
    matched = sum(row["matchCount"] > 0 for row in rows)
    missing = len(rows) - matched
    print(f"Matched places: {matched}; no OSM match: {missing}")
    print(f"High-confidence machine-readable schedules: {high}")
    if args.apply_simple_matches:
        print(f"Project records updated with source-reported hours: {updated}")
    print(f"CSV written to {args.output.relative_to(ROOT) if args.output.is_relative_to(ROOT) else args.output}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Crawl failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
