"""Place names in Odisha from OpenStreetMap (Overpass API), for the place search of the Site analysis tab. Licence: ODbL v1.0.

Saves the raw Overpass JSON (dated, with a .sha256 file) to data/raw/osm/ and a flat table to
data/processed/osm_places_odisha.csv (name, English name, Odia name, place type, lat, lon).
Only nodes are fetched: place=city/town/suburb/village/hamlet/neighbourhood.
The app filters this list in the browser, so place search needs no geocoding service at run time.

Usage: python src/fetch_osm_places.py [--refresh]   (reuses the latest saved snapshot unless --refresh)
"""
import glob
import json
import os
import sys
from datetime import date

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import fetch_osm_solar as fos  # noqa: E402  (same servers, retries and User-Agent)

RAW = "data/raw/osm"
OUT = "data/processed/osm_places_odisha.csv"
QUERY = """[out:json][timeout:300];
area["ISO3166-2"="IN-OD"]["admin_level"="4"]->.a;
node["place"~"^(city|town|suburb|village|hamlet|neighbourhood)$"]["name"](area.a);
out;"""


def main():
    os.makedirs(RAW, exist_ok=True)
    today = f"{RAW}/osm_places_odisha_{date.today().isoformat()}.json"
    saved = sorted(glob.glob(f"{RAW}/osm_places_odisha_????-??-??.json"))
    if "--refresh" in sys.argv or not saved:
        fos.QUERY = QUERY  # fetch() posts the module-level QUERY
        fos.fetch(today)
        saved = [today]
    path = saved[-1]
    digest = fos.sha256(path)
    with open(path + ".sha256", "w") as f:
        f.write(f"{digest}  {os.path.basename(path)}\n")
    js = json.load(open(path, encoding="utf-8"))
    rows = []
    for e in js["elements"]:
        t = e.get("tags", {})
        if e.get("type") != "node" or "lat" not in e:
            continue
        rows.append({"osm_id": e["id"], "name": t.get("name", "").strip(), "name_en": t.get("name:en", "").strip(),
                     "name_or": t.get("name:or", "").strip(), "place": t.get("place", ""),
                     "lat": round(e["lat"], 5), "lon": round(e["lon"], 5)})
    df = pd.DataFrame(rows)
    df = df[df["name"] != ""]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    df.to_csv(OUT, index=False)
    base = js.get("osm3s", {}).get("timestamp_osm_base", "?")
    print(f"{len(df)} places ({df['place'].value_counts().to_dict()}); OSM base {base}; sha256 {digest}; -> {OUT}")


if __name__ == "__main__":
    main()
