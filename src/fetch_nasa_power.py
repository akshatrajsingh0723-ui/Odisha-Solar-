"""NASA POWER climatology (annual and monthly GHI, temperature) at a representative point inside each district."""
import json
import os
import time

import geopandas as gpd
import pandas as pd
import requests

os.makedirs("data/raw/nasa_power", exist_ok=True)
d = gpd.read_file("data/processed/odisha_districts_2011.geojson")
rows = []
for _, r in d.iterrows():
    p = r.geometry.representative_point()
    url = ("https://power.larc.nasa.gov/api/temporal/climatology/point?parameters=ALLSKY_SFC_SW_DWN,T2M"
           f"&community=RE&longitude={p.x:.4f}&latitude={p.y:.4f}&format=JSON")
    for attempt in range(4):
        try:
            resp = requests.get(url, timeout=60)
            resp.raise_for_status()
            j = resp.json()
            break
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    json.dump(j, open(f"data/raw/nasa_power/{r.DISTRICT}.json", "w"))
    pr = j["properties"]["parameter"]
    rows.append(dict(district=r.DISTRICT, lon=round(p.x, 4), lat=round(p.y, 4),
                     ghi_kwh_m2_day=pr["ALLSKY_SFC_SW_DWN"]["ANN"], ghi_monsoon_jul=pr["ALLSKY_SFC_SW_DWN"]["JUL"],
                     t2m_c=pr["T2M"]["ANN"], source=j["header"]["title"], api=j["header"]["api"]["version"],
                     range=j["header"].get("range")))
pd.DataFrame(rows).to_csv("data/processed/nasa_power_districts.csv", index=False)
print("NASA POWER districts:", len(rows))
