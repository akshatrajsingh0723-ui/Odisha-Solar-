"""Download DataMeet Census-2011 district boundaries (CC BY 4.0) and write the 30-district Odisha subset."""
import os

import geopandas as gpd
import requests

BASE = "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2011/2011_Dist"
OUT = "data/raw/boundaries"
os.makedirs(OUT, exist_ok=True)
os.makedirs("data/processed", exist_ok=True)

for ext in ["shp", "shx", "dbf", "prj"]:
    path = f"{OUT}/2011_Dist.{ext}"
    if not os.path.exists(path):
        r = requests.get(f"{BASE}.{ext}", timeout=120)
        r.raise_for_status()
        open(path, "wb").write(r.content)

d = gpd.read_file(f"{OUT}/2011_Dist.shp")
od = d[d["ST_NM"] == "Odisha"]
assert len(od) == 30, f"expected 30 Odisha districts, got {len(od)}"
od.to_file("data/processed/odisha_districts_2011.geojson", driver="GeoJSON")
print("Odisha districts:", len(od))
