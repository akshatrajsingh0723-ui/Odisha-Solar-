"""Write the app's farm files from the pipeline output: app/data/farm_patches.csv and app/data/farm_meta.json.

- Picks the smallest minimum patch area (from MIN_AREA_STEPS) that keeps farm_patches.csv at or under SIZE_BUDGET bytes,
  and records what that drops per basis.
- Writes the contract columns of docs/TEAM_PLAN.md section 3 in order, then extras (footprint_ha, share_excluded_pct).
- farm_meta.json: build date, projection, cell size, every pipeline threshold, patch counts, sources with URL, licence,
  access date and SHA-256 of every saved file (from the data/raw/*/manifest.json files written by the fetch scripts), the
  evidence documents behind each default (src/farm_sources.py), and the OSM substations used, for the map.

Usage: python src/build_farm_data.py      (after src/process_farm_sites.py)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import farm_sources  # noqa: E402
from farm_common import CRS_AEA, CRS_NAME, PROC, RAW, load_manifest, sha256, today  # noqa: E402

APP = Path("app/data")
SIZE_BUDGET = 3_000_000  # bytes (TEAM_PLAN section 3: "at or under 3 MB")
MIN_AREA_STEPS = [1, 2, 3, 5, 8, 10, 12, 15, 20, 25, 30, 40, 50, 75, 100]
REQUIRED = ["patch_id", "district", "lat", "lon", "xmin", "ymin", "xmax", "ymax", "area_ha", "land_basis",
            "share_shrub_pct", "share_grass_pct", "share_bare_pct", "share_crop_pct", "slope_mean_pct", "slope_p90_pct",
            "dist_substation_km", "substation_kv", "dist_line_km", "in_protected", "dist_solar_plant_km"]
EXTRA = ["footprint_ha", "share_excluded_pct"]


def tidy(p: pd.DataFrame) -> pd.DataFrame:
    p = p.copy()
    for c in ["lat", "lon", "xmin", "ymin", "xmax", "ymax"]:
        p[c] = p[c].round(5)
    p["area_ha"] = p["area_ha"].round(2)
    for c in [c for c in p if c.startswith(("share_", "slope_"))]:
        p[c] = p[c].round(1)
    for c in ["dist_substation_km", "dist_line_km", "dist_solar_plant_km"]:
        p[c] = p[c].round(2)
    p["footprint_ha"] = p["footprint_ha"].round().astype(int)
    p["in_protected"] = p["in_protected"].astype(bool)
    # stable ids within a build: basis, district, then largest first
    p = p.sort_values(["land_basis", "district", "area_ha", "lat", "lon"], ascending=[True, True, False, True, True])
    p["patch_id"] = range(1, len(p) + 1)
    return p[REQUIRED + EXTRA].reset_index(drop=True)


def main() -> None:
    allp = pd.read_parquet(PROC / "patches_all.parquet")
    stats = json.loads((PROC / "process_stats.json").read_text())
    names = set(pd.read_csv(APP / "district_areas.csv")["district"])
    bad = set(allp["district"]) - names
    if bad:
        raise SystemExit(f"district names not in district_areas.csv: {bad}")

    for m in MIN_AREA_STEPS:
        out = tidy(allp[allp["area_ha"] >= m])
        csv = out.to_csv(index=False).encode()
        if len(csv) <= SIZE_BUDGET:
            break
    else:
        raise SystemExit("no minimum area fits the size budget")
    (APP / "farm_patches.csv").write_bytes(csv)
    print(f"minimum patch area {m} ha -> {len(out):,} patches, {len(csv) / 1e6:.2f} MB")

    dropped = {}  # against ALL connected open land, including the patches under the pipeline's 1 ha floor
    for b in ["open", "open+crop"]:
        kept = out[out["land_basis"] == b]
        n_all, ha_all = stats[b]["patches_before_floor"], stats[b]["area_ha_before_floor"]
        dropped[b] = {"patches": int(n_all - len(kept)), "area_ha": round(ha_all - float(kept["area_ha"].sum()), 1),
                      "share_of_area_pct": round(100 * (1 - float(kept["area_ha"].sum()) / ha_all), 1),
                      "all_patches": int(n_all), "all_area_ha": round(ha_all, 1)}
    th = dict(stats["thresholds"])
    th["pipeline_min_patch_ha"] = th.pop("min_patch_ha")
    th["min_patch_ha"] = float(m)

    wc, dem, osm = load_manifest(RAW / "worldcover"), load_manifest(RAW / "dem"), load_manifest(RAW / "osm_power")
    power = sorted(k for k in osm if k.startswith("osm_power_odisha_"))[-1]
    prot = sorted(k for k in osm if k.startswith("osm_protected_odisha_"))[-1]
    water = sorted(k for k in osm if k.startswith("osm_water_odisha_"))[-1]
    bnd = {p.name: sha256(p) for p in sorted(RAW.glob("boundaries/2011_Dist.*"))}
    subs = pd.read_csv(PROC / "osm_substations_used.csv", keep_default_na=False, na_values={"kv": [""]})
    kv = subs["kv"]
    src = farm_sources.SOURCES
    meta = {
        "built": today(),
        "projection": CRS_NAME,
        "projection_proj4": CRS_AEA,
        "cell_m": stats["grid"]["cell_m"],
        "area_definition": "area_ha = hectares of eligible WorldCover pixels (shrub, grass, bare; plus crop for open+crop) in the "
                           "patch's 1-ha cells, in the equal-area projection above. footprint_ha = number of cells (1 ha each).",
        "pipeline_thresholds": th,
        "n_patches": {b: int((out["land_basis"] == b).sum()) for b in ["open", "open+crop"]},
        "dropped_by_size_budget": dropped,
        "pipeline_stats": {b: stats[b] for b in ["open", "open+crop"]},
        "odisha_landcover_share_pct": stats["odisha_landcover_share_pct"],
        "licence": src["farm_csv"],
        "sources": {
            "worldcover": {**src["worldcover"], "accessed": min(v["accessed"] for k, v in wc.items() if k.endswith(".tif")),
                           "tiles": {k: v["sha256"] for k, v in sorted(wc.items()) if k.endswith(".tif")},
                           "product_user_manual_sha256": wc.get("WorldCover_PUM_V2.0.pdf", {}).get("sha256"),
                           "not_in_bucket": wc.get("_not_in_bucket", {}).get("tiles", [])},
            "dem": {**src["dem"], "accessed": min(v["accessed"] for k, v in dem.items() if k.endswith(".tif")),
                    "tiles": {k: v["sha256"] for k, v in sorted(dem.items()) if k.endswith(".tif")}},
            "osm_power": {**src["osm"], "snapshot": power, "sha256": osm[power]["sha256"], "osm_base": osm[power]["osm_base"],
                          "accessed": osm[power]["accessed"], "query": osm[power]["query"]},
            "osm_protected": {**src["osm"], "snapshot": prot, "sha256": osm[prot]["sha256"], "osm_base": osm[prot]["osm_base"],
                              "accessed": osm[prot]["accessed"], "query": osm[prot]["query"],
                              "polygons": stats["context"]["n_protected"]},
            "osm_water": {**src["osm"], "snapshot": water, "sha256": osm[water]["sha256"], "osm_base": osm[water]["osm_base"],
                          "accessed": osm[water]["accessed"], "query": osm[water]["query"],
                          "polygons": stats["context"]["n_water"],
                          "use": "cells whose centre lies in a water polygon are never eligible"},
            "boundaries": {"name": "DataMeet Census-2011 districts (Odisha subset, via src/fetch_boundaries.py)",
                           "url": "https://github.com/datameet/maps/tree/master/Districts/Census_2011", "licence": "CC BY 4.0",
                           "files": bnd},
            "osm_solar_plants": {"file": "app/data/osm_solar.csv", "rows_used": "kind == 'plant'",
                                 "n": stats["context"]["n_plants"], "sha256": sha256(APP / "osm_solar.csv"),
                                 "licence": src["osm"]["licence"]},
        },
        "evidence": [{**e, "accessed": farm_sources.ACCESSED} for e in farm_sources.EVIDENCE],
        "substations": {
            "n_osm": stats["context"]["n_subs_osm"], "n_used": int(len(subs)), "n_kv_tagged": int(kv.notna().sum()),
            "n_kv_33_or_less": int((kv <= 33).sum()),
            "excluded_types": th["substation_types_excluded"],
            "columns": ["lat", "lon", "kv", "name", "substation"],
            "rows": [[round(r.lat, 5), round(r.lon, 5), None if pd.isna(r.kv) else float(r.kv), r.name, r.substation]
                     for r in subs.itertuples()],
        },
    }
    (APP / "farm_meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    print(json.dumps({"n_patches": meta["n_patches"], "dropped_by_size_budget": dropped}, indent=1))
    print("wrote", APP / "farm_patches.csv", "and", APP / "farm_meta.json",
          f"({(APP / 'farm_meta.json').stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
