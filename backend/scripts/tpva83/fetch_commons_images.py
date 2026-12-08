"""TPVA-83: find and download freely licensed photos for curated attractions.

Only Wikimedia Commons files are used, and only with a free licence
(public domain, CC0, CC BY, CC BY-SA). Each saved photo keeps its author,
licence and file page in sources.json, so the credit can be shown or checked.

Usage (from the repo root):
  python backend/scripts/tpva83/fetch_commons_images.py find  candidates.json
  python backend/scripts/tpva83/fetch_commons_images.py apply candidates.json

`find` writes candidate files per place for a person to review: remove any
file that does not show the place, then run `apply`. `apply` downloads the
kept files (at most MAX_PER_PLACE per place), writes
frontend/public/images/attractions.<PROVINCE>/sources.json and adds the
paths to frontend/src/services/placeImages.json.
"""
import glob
import html
import json
import math
import re
import sys
import time
import unicodedata
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[3]
PROVINCES = ["LamDong", "AnGiang", "QuangTri"]
MAX_PER_PLACE = 2
THUMB_WIDTH = 960
NEAR_KM = 2.0  # a geotagged Commons photo must be this close to the place
UA = {"User-Agent": "TPVA-course-project-image-fetcher/1.0 (educational, non-commercial)"}
FREE_LICENCE = re.compile(r"^(cc0|cc[- ]by(-sa)?[- ]?\d|public domain|pd)", re.I)
COMMONS = "https://commons.wikimedia.org/w/api.php"
WIKIDATA = "https://www.wikidata.org/w/api.php"
# Words that do not identify a place on their own.
STOP = {"chua", "nha", "tho", "ho", "nui", "thac", "dong", "cho", "khu", "du", "lich", "the", "of",
        "va", "and", "lake", "temple", "pagoda", "church", "cave", "market", "park", "cong", "vien",
        "bai", "bien", "suoi", "lang", "da", "lat", "an", "giang", "quang", "tri", "binh", "vn"}


def plain(text):
    text = unicodedata.normalize("NFD", str(text or "")).replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn").lower()


def tokens(text):
    return {t for t in re.findall(r"[a-z0-9]+", plain(text)) if len(t) > 1 and t not in STOP}


def km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(min(1.0, math.sqrt(h)))


def get(client, url, **params):
    """GET with a pause between calls; on 429/5xx wait as asked (Retry-After) and retry."""
    for attempt in range(6):
        time.sleep(1)
        response = client.get(url, params={"format": "json", **params})
        if response.status_code == 429 or response.status_code >= 500:
            retry_after = response.headers.get("Retry-After", "")
            time.sleep(int(retry_after) if retry_after.isdigit() else 10 * (attempt + 1))
            continue
        response.raise_for_status()
        return response.json()
    response.raise_for_status()


def places():
    for province in PROVINCES:
        for path in sorted(glob.glob(str(ROOT / f"backend/app/data/{province}/attractions/*.json"))):
            for record in json.load(open(path, encoding="utf-8")):
                if record.get("source") != "OpenTripMap":
                    yield province, record


def otm_wikidata():
    found = {}
    for path in glob.glob(str(ROOT / "backend/app/data/opentripmap_vietnam_cache/*.json")):
        for item in json.load(open(path, encoding="utf-8")):
            if isinstance(item, dict) and item.get("xid") and item.get("wikidata"):
                found[item["xid"]] = item["wikidata"]
    return found


def wikidata_images(client, qid):
    data = get(client, WIKIDATA, action="wbgetentities", ids=qid, props="claims")
    claims = data.get("entities", {}).get(qid, {}).get("claims", {})
    return ["File:" + c["mainsnak"]["datavalue"]["value"]
            for c in claims.get("P18", []) if c["mainsnak"].get("datavalue")]


def commons_near(client, here, name):
    """Geotagged Commons files near the place whose title shares a name word."""
    data = get(client, COMMONS, action="query", list="geosearch", gsnamespace=6,
               gscoord=f"{here[0]}|{here[1]}", gsradius=int(NEAR_KM * 1000), gslimit=100)
    wanted = tokens(name)
    hits = []
    for item in data.get("query", {}).get("geosearch", []):
        overlap = wanted & tokens(item["title"])
        if overlap:
            hits.append((-len(overlap), item["dist"], item["title"]))
    return [title for *_, title in sorted(hits)]


def commons_search(client, here, name):
    """Commons text search, kept only when the file is geotagged near the place."""
    titles = []
    for query in {name, plain(name)}:
        data = get(client, COMMONS, action="query", list="search", srnamespace=6,
                   srsearch=query, srlimit=20)
        titles += [item["title"] for item in data.get("query", {}).get("search", [])]
    if not titles:
        return []
    kept = []
    for i in range(0, len(titles), 50):
        data = get(client, COMMONS, action="query", prop="coordinates",
                   titles="|".join(titles[i:i + 50]), colimit="max")
        for page in data.get("query", {}).get("pages", {}).values():
            coords = page.get("coordinates") or []
            if coords and km(here, (coords[0]["lat"], coords[0]["lon"])) <= NEAR_KM:
                kept.append(page["title"])
    return list(dict.fromkeys(kept))


def file_info(client, titles):
    """Licence, author and a THUMB_WIDTH-wide URL for each Commons file."""
    out = {}
    for i in range(0, len(titles), 40):
        data = get(client, COMMONS, action="query", prop="imageinfo", titles="|".join(titles[i:i + 40]),
                   iiprop="url|extmetadata|mime|size", iiurlwidth=THUMB_WIDTH)
        for page in data.get("query", {}).get("pages", {}).values():
            info = (page.get("imageinfo") or [None])[0]
            if not info or info.get("mime") not in ("image/jpeg", "image/png"):
                continue
            meta = info.get("extmetadata", {})
            value = lambda key: html.unescape(re.sub(r"<[^>]+>", "", (meta.get(key) or {}).get("value", ""))).strip()
            licence = value("LicenseShortName")
            if not FREE_LICENCE.match(licence):
                continue
            out[page["title"]] = {
                "file": page["title"], "thumbUrl": info.get("thumburl") or info["url"],
                "filePage": info.get("descriptionurl"), "authorName": value("Artist") or None,
                "license": licence, "licenseUrl": value("LicenseUrl") or None,
                "width": info.get("width"), "height": info.get("height"),
            }
    return out


def find(out_path):
    wikidata = otm_wikidata()
    result = []
    with httpx.Client(headers=UA, timeout=60) as client:
        for province, record in places():
            here = (record.get("latitude"), record.get("longitude"))
            names = [n for n in (record.get("name"), record.get("nameEn")) if n]
            qid = wikidata.get(record["id"].split("_")[-1])
            titles, how = [], []
            if qid:
                titles += wikidata_images(client, qid)
                how += ["wikidata:P18"] * len(titles)
            if None not in here:
                for name in names:
                    for title in commons_near(client, here, name) + commons_search(client, here, name):
                        if title not in titles:
                            titles.append(title)
                            how.append("commons:near")
            info = file_info(client, titles[:12])
            candidates = [{**info[t], "foundBy": h} for t, h in zip(titles, how) if t in info]
            result.append({"province": province, "placeId": record["id"], "name": record.get("name"),
                           "wikidata": qid, "candidates": candidates})
            print(f"{province:9} {record['id'][:40]:40} {len(candidates)} candidate(s)", flush=True)
    Path(out_path).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


def apply(in_path):
    entries = json.loads(Path(in_path).read_text(encoding="utf-8"))
    manifest_path = ROOT / "frontend/src/services/placeImages.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sources = {p: [] for p in PROVINCES}
    with httpx.Client(headers=UA, timeout=120, follow_redirects=True) as client:
        for entry in entries:
            folder = ROOT / f"frontend/public/images/attractions.{entry['province']}"
            folder.mkdir(parents=True, exist_ok=True)
            files = []
            for index, cand in enumerate(entry["candidates"][:MAX_PER_PLACE], 1):
                ext = ".png" if cand["thumbUrl"].lower().endswith(".png") else ".jpg"
                name = f"{entry['placeId']}_{index:02d}{ext}"
                for attempt in range(6):
                    response = client.get(cand["thumbUrl"])
                    if response.status_code != 429:
                        break
                    retry_after = response.headers.get("Retry-After", "")
                    time.sleep(int(retry_after) if retry_after.isdigit() else 10 * (attempt + 1))
                response.raise_for_status()
                (folder / name).write_bytes(response.content)
                files.append({"file": name, "sourceType": "wikimedia_commons",
                              "sourceUrl": cand["filePage"], "commonsFile": cand["file"],
                              "authorName": cand["authorName"], "license": cand["license"],
                              "licenseUrl": cand["licenseUrl"], "foundBy": cand["foundBy"]})
                time.sleep(0.5)
            if not files:
                continue
            sources[entry["province"]].append({"placeId": entry["placeId"], "placeName": entry["name"],
                                               "files": files})
            manifest[entry["placeId"].upper()] = [
                f"/images/attractions.{entry['province']}/{f['file']}" for f in files]
            print(f"{entry['placeId'][:40]:40} {len(files)} file(s)", flush=True)
    for province, images in sources.items():
        if images:
            folder = ROOT / f"frontend/public/images/attractions.{province}"
            note = ("Photos from Wikimedia Commons under the licence shown per file. "
                    "Credit the author and licence when reusing a photo.")
            (folder / "sources.json").write_text(
                json.dumps({"note": note, "images": images}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8")
    # Same compact one-line format as the existing manifest.
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    {"find": find, "apply": apply}[sys.argv[1]](sys.argv[2])
