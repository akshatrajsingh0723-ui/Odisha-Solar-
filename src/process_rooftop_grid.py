"""Rooftop site finder inputs: VIDA footprints -> (1) a regular lat/lon grid of candidate roofs, (2) the largest roofs per district.

Streams each GeoParquet file in batches (memory-light, as in process_vida.py). A building's location is its bbox centre and
its district comes from the same point-in-polygon rule as process_vida.py, so per-district grid totals must equal
vida_district_bins.csv for the same filters (checked in tests/test_model.py).

Outputs (data/processed/):
  rooftop_grid.parquet   cell_id, district, area_cls, conf_cls, count, area_m2   (footprints >= 20 m2, confidence >= 0.65 or none)
  rooftop_cell_all.csv   cell_id, district, all_footprints                       (every footprint, for coverage checks)
  big_roofs.csv          per district, the TOP_N largest footprints >= BIG_MIN_M2 (centre, bbox, area, confidence, source)
Grid: cell_id = iy * 1000 + ix, ix = floor((lon - LON0) / GRID_DEG), iy = floor((lat - LAT0) / GRID_DEG).
Derived from ODbL data, so the outputs are ODbL too.
"""
import glob, json, os

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from shapely import STRtree, points

GRID_DEG, LON0, LAT0 = 0.01, 81.0, 17.5
BIG_MIN_M2, TOP_N = 500, 300
AREA_BINS = [20, 40, 60, 100, 200, 1e12]
AREA_LAB = ["20-40", "40-60", "60-100", "100-200", ">=200"]
CONF_BINS = [-10, 0, 0.65, 0.7, 0.75, 0.8, 0.9, 10]
CONF_LAB = ["na", "<0.65", "0.65-0.7", "0.7-0.75", "0.75-0.8", "0.8-0.9", ">=0.9"]
PARTS = "data/processed/rooftop_parts"

dist = gpd.read_file("data/processed/odisha_districts_2011.geojson")[["DISTRICT", "geometry"]]
names = dist.DISTRICT.values
tree = STRtree(dist.geometry.values)
os.makedirs(PARTS, exist_ok=True)

for f in sorted(glob.glob("data/raw/buildings/vida/*.parquet")):
    cell = os.path.basename(f).split(".")[0]
    done = f"{PARTS}/{cell}.done"
    if os.path.exists(done):
        print(cell, "cached", flush=True)
        continue
    grid_parts, all_parts, big_parts = [], [], []
    n = nin = 0
    for b in pq.ParquetFile(f).iter_batches(batch_size=250_000, columns=["bf_source", "confidence", "area_in_meters", "bbox"]):
        df = b.to_pandas()
        bb = pd.DataFrame(df.pop("bbox").tolist())
        x = ((bb.xmin + bb.xmax) / 2).values
        y = ((bb.ymin + bb.ymax) / 2).values
        pi, gi = tree.query(points(x, y), predicate="within")
        dname = np.full(len(df), None, object)
        dname[pi] = names[gi]
        n += len(df)
        keep = pd.notna(dname)
        if not keep.any():
            continue
        df = df[keep].reset_index(drop=True)
        bb = bb[keep].reset_index(drop=True)
        x, y = x[keep], y[keep]
        df["district"] = dname[keep]
        nin += len(df)
        ix = np.floor((x - LON0) / GRID_DEG).astype(np.int32)
        iy = np.floor((y - LAT0) / GRID_DEG).astype(np.int32)
        df["cell_id"] = iy * 1000 + ix
        all_parts.append(df.groupby(["cell_id", "district"]).size().rename("all_footprints").reset_index())

        df["area_cls"] = pd.cut(df.area_in_meters, AREA_BINS, labels=AREA_LAB, right=False)
        df["conf_cls"] = pd.cut(df.confidence.fillna(-1), CONF_BINS, labels=CONF_LAB, right=False)
        ok = df.area_cls.notna() & (df.conf_cls != "<0.65")
        g = (df[ok].groupby(["cell_id", "district", "area_cls", "conf_cls"], observed=True)
             .agg(count=("area_in_meters", "size"), area_m2=("area_in_meters", "sum")).reset_index())
        grid_parts.append(g)

        big = ok & (df.area_in_meters >= BIG_MIN_M2)
        if big.any():
            bd = df.loc[big, ["district", "area_in_meters", "confidence", "bf_source"]].copy()
            bd["lon"], bd["lat"] = x[big.values], y[big.values]
            for c in ["xmin", "ymin", "xmax", "ymax"]:
                bd[c] = bb.loc[big, c].values
            big_parts.append(bd)

    # A file can hold no Odisha buildings at all (it only touches the state's bounding box): then write nothing.
    if grid_parts:
        (pd.concat(grid_parts).groupby(["cell_id", "district", "area_cls", "conf_cls"], observed=True).sum().reset_index()
         .astype({"area_cls": str, "conf_cls": str}).to_parquet(f"{PARTS}/{cell}_grid.parquet", index=False))
    if all_parts:
        pd.concat(all_parts).groupby(["cell_id", "district"]).sum().reset_index().to_csv(f"{PARTS}/{cell}_all.csv", index=False)
    if big_parts:
        pd.concat(big_parts).to_csv(f"{PARTS}/{cell}_big.csv", index=False)
    open(done, "w").write(f"{n} {nin}\n")
    print(cell, "rows", n, "in Odisha", nin, flush=True)

grid = pd.concat([pd.read_parquet(p) for p in glob.glob(f"{PARTS}/*_grid.parquet")])
grid = grid.groupby(["cell_id", "district", "area_cls", "conf_cls"]).sum().reset_index()
grid["count"] = grid["count"].astype("int32")
grid["area_m2"] = grid["area_m2"].astype("float32")
grid.to_parquet("data/processed/rooftop_grid.parquet", index=False)

alls = pd.concat([pd.read_csv(p) for p in glob.glob(f"{PARTS}/*_all.csv")])
alls.groupby(["cell_id", "district"]).sum().reset_index().to_csv("data/processed/rooftop_cell_all.csv", index=False)

big = pd.concat([pd.read_csv(p) for p in glob.glob(f"{PARTS}/*_big.csv")])
big = big.sort_values("area_in_meters", ascending=False).groupby("district").head(TOP_N)
big.round({"lon": 6, "lat": 6, "xmin": 6, "ymin": 6, "xmax": 6, "ymax": 6, "area_in_meters": 1, "confidence": 3}) \
    .to_csv("data/processed/big_roofs.csv", index=False)
json.dump({"grid_deg": GRID_DEG, "lon0": LON0, "lat0": LAT0, "big_min_m2": BIG_MIN_M2, "top_n": TOP_N},
          open("data/processed/rooftop_grid_meta.json", "w"), indent=1)
print("grid rows", len(grid), "cells", grid.cell_id.nunique(), "| big roofs kept", len(big),
      "| footprints in Odisha", int(alls["all_footprints"].sum()))
