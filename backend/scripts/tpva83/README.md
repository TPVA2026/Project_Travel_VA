# TPVA-83 data scripts

Curated data for Lam Dong (Da Lat), Quang Tri (Phong Nha - Dong Hoi) and
An Giang (Chau Doc). Run from the repo root, in this order, on a clean checkout
of the three destination folders:

```
python backend/scripts/tpva83/fill_tpva83.py backend/app/data
python backend/scripts/tpva83/merge_user_table.py backend/app/data backend/scripts/tpva83/user_table_v3_2026-12-05.csv
python backend/scripts/tpva83/add_user_attractions.py backend/app/data backend/scripts/tpva83/user_table_v3_2026-12-05.csv
python backend/scripts/tpva83/report_tpva83.py backend/app/data docs/tpva-83-data-sources.md
```

The scripts work with either attraction layout: one `attractions.json`, or the
four category files under `attractions/` (TPVA-75). After TPVA-75 is merged,
take its version of the three folders and run the scripts again.

- `fill_tpva83.py`: curates 28 existing OpenTripMap records with sourced prices,
  hours and durations; adds Booking.com hotel listings and Vexere fares.
- `merge_user_table.py`: merges the user-compiled table (Google Maps,
  Booking.com, Traveloka). Sourced values are kept; where the table differs,
  price ranges span both and opening windows use the overlap.
- `add_user_attractions.py`: adds the table's remaining attractions, curating
  an OpenTripMap record in place when one matches.
- `user_table.py`: reads the table (8- or 15-column version) and places its
  coordinates. A point from an OpenStreetMap object is kept and a difference
  over 1 km is flagged in `coordinateConflictKm`; records without a point, or
  with a coarse Wikidata point, use the table's point.
- `report_tpva83.py`: writes `docs/tpva-83-data-sources.md` (sources and missing
  fields per record) from the dataset.
- `cat83.json`: category of each record curated by `fill_tpva83.py`. With the
  category files, a curated record is moved to the file of its category.

## Attraction photos

`fetch_commons_images.py` adds photos for the curated attractions. It uses only
Wikimedia Commons files with a free licence (public domain, CC0, CC BY, CC BY-SA).

1. `python backend/scripts/tpva83/fetch_commons_images.py find candidates.json`
   lists candidate files per place: the Wikidata image (P18) of the place, then
   geotagged Commons photos within 2 km whose title shares a word with the name.
2. Review the list and keep only files that show the place (at most 2 per place).
   Nearby photos often show a street or another site, so check each one.
3. `python backend/scripts/tpva83/fetch_commons_images.py apply candidates.json`
   downloads 960 px copies to `frontend/public/images/attractions.<Province>/`,
   writes the author, licence and file page of each photo to `sources.json`
   there, and adds the paths to `frontend/src/services/placeImages.json`.
