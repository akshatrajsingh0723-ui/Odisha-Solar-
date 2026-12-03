"""Known solar installations in Odisha from OpenStreetMap (Overpass API). Licence: ODbL v1.0.

Saves the raw Overpass JSON (dated, with a .sha256 file) to data/raw/osm/ and a flat table to
data/processed/osm_solar_odisha.csv: one row per node/way/relation with its point (node position or
way/relation centre), the main tags, and a `kind` column:
  rooftop  power=generator + generator:source=solar + location=roof|rooftop
  plant    power=plant + plant:source=solar (solar farms / parks)
  other    any other solar generator (location not tagged, or ground)

IMPORTANT: OSM is volunteer-mapped. A building with no OSM solar nearby is NOT a confirmed roof without panels.
Usage: python src/fetch_osm_solar.py [--refresh]   (reuses today's or the latest saved snapshot unless --refresh)
"""
import glob, hashlib, json, os, sys, time
from datetime import date

import pandas as pd
import requests

RAW = "data/raw/osm"
OUT = "data/processed/osm_solar_odisha.csv"
QUERY = """[out:json][timeout:300];
area["ISO3166-2"="IN-OD"]["admin_level"="4"]->.a;
(
  nwr["power"="generator"]["generator:source"="solar"](area.a);
  nwr["power"="plant"]["plant:source"="solar"](area.a);
);
out center tags;"""
SERVERS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]
UA = {"User-Agent": "odisha-rooftop-solar-explorer/1.0 (open-data research script)"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(path):
    last = None
    for url in SERVERS:
        for attempt in range(2):
            try:
                r = requests.post(url, data={"data": QUERY}, headers=UA, timeout=330)
                if r.status_code == 200 and r.text.lstrip().startswith("{"):
                    js = r.json()
                    if "elements" in js and not js.get("remark", "").lower().startswith("runtime error"):
                        open(path, "w", encoding="utf-8").write(r.text)
                        print(f"saved {path} from {url}: {len(js['elements'])} elements", flush=True)
                        return
                last = f"{url} HTTP {r.status_code}: {r.text[:200]}"
            except requests.RequestException as e:
                last = f"{url}: {e}"
            print("retry:", last, flush=True)
            time.sleep(10)
    sys.exit(f"Overpass unavailable: {last}")


def main():
    os.makedirs(RAW, exist_ok=True)
    today = f"{RAW}/osm_solar_odisha_{date.today().isoformat()}.json"
    saved = sorted(glob.glob(f"{RAW}/osm_solar_odisha_????-??-??.json"))
    if "--refresh" in sys.argv or not saved:
        fetch(today)
        saved = [today]
    path = saved[-1]
    digest = sha256(path)
    open(path + ".sha256", "w").write(f"{digest}  {os.path.basename(path)}\n")
    js = json.load(open(path, encoding="utf-8"))
    rows = []
    for e in js["elements"]:
        t = e.get("tags", {})
        lat = e.get("lat", e.get("center", {}).get("lat"))
        lon = e.get("lon", e.get("center", {}).get("lon"))
        if lat is None:
            continue
        loc = t.get("location", "").lower()
        if t.get("power") == "plant":
            kind = "plant"
        elif loc in ("roof", "rooftop"):
            kind = "rooftop"
        else:
            kind = "other"
        rows.append({"osm_type": e["type"], "osm_id": e["id"], "lat": lat, "lon": lon, "kind": kind,
                     "power": t.get("power", ""), "location": t.get("location", ""),
                     "output_power": t.get("generator:output:electricity", t.get("plant:output:electricity", "")),
                     "name": t.get("name", "")})
    df = pd.DataFrame(rows, columns=["osm_type", "osm_id", "lat", "lon", "kind", "power", "location", "output_power", "name"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"{os.path.basename(path)} sha256 {digest}")
    print(f"{len(df)} solar features with a position ->", OUT)
    print(df["kind"].value_counts().to_string())
    print("snapshot:", os.path.basename(path), "osm_base:", js.get("osm3s", {}).get("timestamp_osm_base"))


if __name__ == "__main__":
    main()
