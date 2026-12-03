"""Build the small, committed data bundle the app reads (app/data/). Run after the raw->processed scripts.

Inputs (processed, reproducible from data/raw via src/*.py):
  data/processed/odisha_districts_2011.geojson   DataMeet Census-2011 districts, Odisha subset
  data/processed/vida_district_bins.csv          VIDA Google+Microsoft footprints aggregated by district/area/confidence
  data/processed/nasa_power_districts.csv        NASA POWER climatology at a point inside each district
  data/processed/adoption_districts.csv          tracker district table (third-party, scraped from national portal)
  data/raw/adoption/solentra_odisha_daily_raw.csv tracker daily state series
"""
import csv, hashlib, json, os, re
from datetime import date

import geopandas as gpd
import pandas as pd

OUT = "app/data"
os.makedirs(OUT, exist_ok=True)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# 1. District polygons: simplified for the web (about 0.5 km tolerance), coordinates rounded.
d = gpd.read_file("data/processed/odisha_districts_2011.geojson")[["DISTRICT", "censuscode", "geometry"]]
d["area_km2"] = d.to_crs(6933).area / 1e6
d["geometry"] = d.geometry.simplify(0.005, preserve_topology=True)
d = d.rename(columns={"DISTRICT": "district"})
gj = json.loads(d.to_json(drop_id=True))
for f in gj["features"]:
    def rnd(c):
        return [rnd(x) for x in c] if isinstance(c[0], list) else [round(c[0], 4), round(c[1], 4)]
    f["geometry"]["coordinates"] = rnd(f["geometry"]["coordinates"])
json.dump(gj, open(f"{OUT}/districts.geojson", "w"), separators=(",", ":"))
d.drop(columns="geometry").to_csv(f"{OUT}/district_areas.csv", index=False)

# 2. Building bins (already small).
pd.read_csv("data/processed/vida_district_bins.csv").to_csv(f"{OUT}/building_bins.csv", index=False)

# 3. Solar resource.
pd.read_csv("data/processed/nasa_power_districts.csv")[
    ["district", "lon", "lat", "ghi_kwh_m2_day", "ghi_monsoon_jul", "t2m_c"]
].to_csv(f"{OUT}/solar_resource.csv", index=False)

# 4. Adoption (district) and the daily state series.
adoption = pd.read_csv("data/processed/adoption_districts.csv")
tracker_as_on = str(adoption["as_on"].iloc[0])
_snap = f"data/raw/adoption/solentra_odisha_{tracker_as_on}.html"
# The page itself is not committed (third-party, no licence); its SHA-256 is recorded in a .sha256 file next to the CSVs.
tracker_sha256 = sha256(_snap) if os.path.exists(_snap) else open(_snap + ".sha256").read().split()[0]
adoption.drop(columns="as_on").to_csv(f"{OUT}/adoption.csv", index=False)
rows = list(csv.reader(open("data/raw/adoption/solentra_odisha_daily_raw.csv", encoding="utf-8")))[1:]
num = lambda s: int(re.sub(r"[^\d]", "", s))
daily = []
for r in rows:
    day, mon = r[0].split()
    m = {"Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}[mon]
    daily.append({"date": date(2026, m, int(day)).isoformat(), "applications": num(r[1]), "installs": num(r[2])})
pd.DataFrame(daily).sort_values("date").to_csv(f"{OUT}/tracker_daily.csv", index=False)

# 5. Metadata: official anchors and provenance (shown in the app's Methods tab).
meta = {
    "built": date.today().isoformat(),
    "official_state": {
        "source": "Lok Sabha Unstarred Question 1698, answered 29-07-2026, Annexure (MNRE)",
        "as_on": "2026-07-27",
        "installs": 143890, "households": 144978, "subsidy_cr": 692.34,
        "sha256": sha256("data/raw/adoption/LokSabha_AU1698_2026-07-29_annexure.pdf"),
    },
    "tracker": {
        "source": "Solentra PM Surya Ghar tracker (third-party; states it reads pmsuryaghar.gov.in daily; not affiliated with MNRE)",
        "url": "https://solentra.in/pm-surya-ghar/odisha.html",
        "as_on": tracker_as_on,
        "installs": int(adoption["installs"].sum()), "applications": int(adoption["applications"].sum()),
        "capacity_mw": round(float(adoption["capacity_mw"].sum()), 1), "subsidy_cr": round(float(adoption["subsidy_cr"].sum()), 1),
        "sha256": tracker_sha256,
    },
    "buildings": {
        "source": "Google-Microsoft Open Buildings, combined by VIDA (Google V3 + Microsoft), source.coop",
        "licence": "ODbL v1.0",
        "files": 16, "buildings_in_odisha": int(pd.read_csv(f"{OUT}/building_bins.csv")["count"].sum()),
    },
    "solar": {"source": "NASA POWER climatology API v2.10.2, Jan 2001 - Dec 2025, one point per district"},
    "boundaries": {"source": "DataMeet Census-2011 districts", "licence": "CC BY 4.0"},
}
json.dump(meta, open(f"{OUT}/meta.json", "w"), indent=1)
for f in sorted(os.listdir(OUT)):
    print(f, os.path.getsize(f"{OUT}/{f}"), "bytes")
