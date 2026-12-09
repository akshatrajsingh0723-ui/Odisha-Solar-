"""Static data for the interactive map website (site/), published free on GitHub Pages.

    python src/build_site.py

The website runs in the browser with no server, so every number it shows comes from these files. They are written by the
app's own tested Python (app/model.py, app/farms.py) with the DEFAULT assumptions (model.Params(), farms.FarmParams()).
The browser only filters by distance and adds up (site/js/analysis.js); tests/test_site_parity.py checks that, for many
points, the browser's sums equal app/site_analysis.analyse_area exactly.

Files (compact: arrays of columns, short keys), all under site/data/:
  meta.json        defaults, grid constants, district names and GHI, state totals, sources and as-on dates
  districts.json   per-district stats (same numbers as the Streamlit app's Priority list / District profile)
  districts.geojson, odisha.geojson   simplified boundaries (DataMeet CC BY 4.0, modified) - copied
  cells.json       rooftop grid (0.01 deg, about 1.1 km): candidate roofs, home-size roofs, roof m2, home roof m2
  roofs.json       the listed large roofs (300 largest >= 500 m2 per district, after the default filters, the greenhouse /
                   farm-shed shape rule and the roofs hidden by hand in app/data/roof_exclusions.csv)
  farms.json       every open-land patch (default land basis) with the default screening verdict; for the patches that
                   pass, the exact outline (app/data/farm_outlines.json, null when it could not be rebuilt) and the OSM
                   ownership evidence (app/data/farm_ownership.csv: % of the site tagged private / public, tags, basis)
  solar.json       solar features mapped in OpenStreetMap (point inside each outline, plant site, position source)
  solar_geom.json  outlines of those features (and hand-drawn ones from data/corrections/solar_corrections.csv)
  review.json      for the map's Review mode: the validation samples' id columns, the label vocabularies and column
                   orders (src/validation_common.py), and the correction file's columns (src/solar_positions.py);
                   for hiding large roofs: the columns, reasons and rows of app/data/roof_exclusions.csv (app/model.py)
  subs.json        OSM substations (as used by the app for the nearest-substation distance)
  cities.json      cities and towns (OSM) with the OSM-mapped solar within 5 km
  places.json      every OSM place name in Odisha, for search - copied from the app's site picker
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import farms  # noqa: E402
import model  # noqa: E402
import site_analysis as sa  # noqa: E402

sys.path.insert(0, str(ROOT / "src"))
import solar_positions  # noqa: E402
import validation_common as vc  # noqa: E402

OUT = ROOT / "site" / "data"
PICKER = ROOT / "app" / "components" / "site_picker"
CITY_RADIUS_KM = 5.0
CITY_KINDS = ("city", "town")


def _dump(obj, path: Path) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def _r(x, nd):
    """Round for JSON; None for NaN."""
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return None
    return round(float(x), nd)


def home_area_per_cell(data: dict, p: model.Params) -> pd.DataFrame:
    """Roof area of home-size candidate roofs per (cell, district): the part of rooftop_cells' roof_area_m2 that
    belongs to roofs under home_max_m2. Same filter as model.rooftop_cells (model._grid_filter)."""
    g = model._grid_filter(data["grid"], p)
    return (g[g["home"]].groupby(["cell_id", "district"])["area_m2"].sum().rename("home_area_m2").reset_index())


def cities(places: dict, osm: pd.DataFrame) -> list[list]:
    """Cities and towns with the number of OSM-mapped solar features within CITY_RADIUS_KM.
    Row: [name, alternative names, lat, lon, kind, district index, osm generators, osm plants]."""
    out = []
    gen = osm[osm["kind"] != "plant"]
    plant = osm[osm["kind"] == "plant"]
    for name, alt, lat, lon, kind, d in places["places"]:
        if kind not in CITY_KINDS:
            continue
        n_gen = int((sa.haversine_km(lat, lon, gen["lat"], gen["lon"]) <= CITY_RADIUS_KM).sum())
        n_plant = int((sa.haversine_km(lat, lon, plant["lat"], plant["lon"]) <= CITY_RADIUS_KM).sum())
        out.append([name, alt, lat, lon, kind, d, n_gen, n_plant])
    return out


def build(out: Path = OUT) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    data = model.load_data()
    p = model.Params()
    fp = farms.FarmParams()
    fd = farms.load_farm_data()
    places = json.loads((PICKER / "places.json").read_text(encoding="utf-8"))
    names = list(places["district_names"])
    didx = {d: i for i, d in enumerate(names)}
    gm = data["meta"]["rooftop_grid"]
    solar = data["solar"].set_index("district")
    if sorted(names) != sorted(solar.index):
        raise ValueError("district names differ between places.json and solar_resource.csv")

    # ---- rooftop grid: one row per (cell, district) ----
    cells = model.rooftop_cells(data, p)
    cells = cells.merge(home_area_per_cell(data, p), on=["cell_id", "district"], how="left").fillna({"home_area_m2": 0})
    cells = cells.sort_values(["cell_id", "district"]).reset_index(drop=True)
    _dump({"cols": ["id", "d", "n", "h", "a", "ha"],
           "id": cells["cell_id"].astype(int).tolist(),
           "d": cells["district"].map(didx).astype(int).tolist(),
           "n": cells["candidates"].astype(int).tolist(),
           "h": cells["home_roofs"].astype(int).tolist(),
           "a": cells["roof_area_m2"].round().astype(int).tolist(),
           "ha": cells["home_area_m2"].round().astype(int).tolist()}, out / "cells.json")

    # ---- listed large roofs (default filters) ----
    big = model.big_roofs(data, p)
    _dump({"cols": ["lat", "lon", "a", "d", "k", "r", "x0", "y0", "x1", "y1", "src"],
           "rows": [[_r(b.lat, 6), _r(b.lon, 6), _r(b.area_in_meters, 1), didx[b.district], int(bool(b.known_solar_osm)),
                     int(b.rank_in_district), _r(b.xmin, 6), _r(b.ymin, 6), _r(b.xmax, 6), _r(b.ymax, 6), str(b.bf_source)]
                    for b in big.itertuples()]}, out / "roofs.json")

    # ---- farm patches: every patch of the default land basis, with the default screening verdict ----
    patches = fd["patches"]
    allp = patches[patches["land_basis"] == fp.land_basis].copy()
    screened = farms.screen(patches, fp, data["solar"], p.performance_ratio)
    passed = set(screened["patch_id"].astype(int))

    def reason(r) -> str:
        if r.area_ha < fp.min_area_ha:
            return "size"
        if fp.land_basis == "open" and r.share_crop_pct > fp.max_crop_share_pct:
            return "crop"
        if r.slope_p90_pct > fp.max_slope_pct:
            return "slope"
        if r.dist_substation_km > fp.max_substation_km:
            return "substation"
        if fp.exclude_protected and bool(r.in_protected):
            return "protected"
        if r.dist_solar_plant_km < fp.min_dist_solar_plant_km:
            return "plant"
        return ""

    # exact outlines (src/farm_outlines.py) and OSM ownership evidence (src/farm_ownership.py) of the sites that pass
    outl = json.loads((ROOT / "app" / "data" / "farm_outlines.json").read_text(encoding="utf-8"))
    own = pd.read_csv(ROOT / "app" / "data" / "farm_ownership.csv", keep_default_na=False).set_index("patch_id")
    own_meta = json.loads((ROOT / "app" / "data" / "farm_ownership_meta.json").read_text(encoding="utf-8"))
    rows = []
    for r in allp.itertuples():
        ok = int(r.patch_id) in passed
        why = "" if ok else reason(r)
        if ok == bool(why):
            raise ValueError(f"patch {r.patch_id}: screening verdict and reason disagree")
        pid = int(r.patch_id)
        shape = outl["outlines"].get(str(pid)) if ok else None  # None: the map shows a marker only, never a box
        o = own.loc[pid] if ok and pid in own.index else None
        rows.append([pid, _r(r.lat, 5), _r(r.lon, 5), _r(r.xmin, 5), _r(r.ymin, 5), _r(r.xmax, 5), _r(r.ymax, 5),
                     _r(r.area_ha, 2), didx[r.district], int(ok), why, _r(r.slope_p90_pct, 1), _r(r.dist_substation_km, 2),
                     _r(r.substation_kv, 1), int(bool(r.in_protected)), _r(r.dist_solar_plant_km, 2),
                     _r(r.share_shrub_pct, 1), _r(r.share_grass_pct, 1), _r(r.share_bare_pct, 1), _r(r.share_crop_pct, 1),
                     shape,
                     None if o is None else _r(o["private_pct"], 1), None if o is None else _r(o["public_pct"], 1),
                     "" if o is None else str(o["evidence"]), "" if o is None else str(o["basis"])])
    _dump({"cols": ["id", "lat", "lon", "x0", "y0", "x1", "y1", "ha", "d", "ok", "why", "slope", "sub_km", "kv", "prot",
                    "plant_km", "shrub", "grass", "bare", "crop", "shape", "priv", "pub", "own_ev", "own_at"],
           "rows": rows}, out / "farms.json")

    # ---- OSM solar features and substations ----
    osm = data["osm_solar"]
    # pos: where the point comes from. o = inside the feature's own OSM outline, b = OSM bounding-box centre (no outline),
    # h = corrected by hand (data/corrections/solar_corrections.csv). site: plant polygons of one plant share a site number.
    pos = {"osm_outline": "o", "osm_bbox_centre": "b", "hand": "h"}
    _dump({"cols": ["lat", "lon", "kind", "name", "type", "id", "d", "site", "pos", "m2"],
           "rows": [[_r(o.lat, 6), _r(o.lon, 6), "plant" if o.kind == "plant" else "panels",
                     "" if pd.isna(o.name) else str(o.name), str(o.osm_type), int(o.osm_id), didx[o.district],
                     int(o.site_id) if pd.notna(o.site_id) else None, pos[o.pos_src],
                     _r(o.area_m2, 0) if pd.notna(o.area_m2) else None]
                    for o in osm.itertuples()]}, out / "solar.json")
    # outlines of the OSM solar features (and hand-drawn ones), 6 decimals (about 0.1 m)
    geom = json.loads((ROOT / "app" / "data" / "osm_solar_geom.geojson").read_text(encoding="utf-8"))
    _dump({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"type": f["properties"]["osm_type"], "id": f["properties"]["osm_id"]},
         "geometry": f["geometry"]} for f in geom["features"]]}, out / "solar_geom.json")
    subs = fd["substations"]
    _dump({"cols": ["lat", "lon", "kv", "name"],
           "rows": [[_r(s.lat, 5), _r(s.lon, 5), _r(s.kv, 1) if pd.notna(s.kv) else None, "" if pd.isna(s.name) else str(s.name)]
                    for s in subs.itertuples()]}, out / "subs.json")

    # ---- per-district stats (the Streamlit app's numbers at default settings) ----
    df, summary = model.compute(data, p)
    ft = farms.district_totals(screened, names).set_index("district")
    allp_n = allp.groupby("district")["patch_id"].count()
    osm_n = osm.groupby(["district", osm["kind"].eq("plant")]).size()
    dist = {}
    for r in df.itertuples():
        dist[r.district] = {
            "rank": int(r.priority_rank), "tier": r.priority_tier, "score": _r(r.priority_score, 1),
            "installs": _r(r.installs, 0), "applications": _r(r.applications, 0), "pending": _r(r.pending, 0),
            "conversion_pct": _r(r.conversion_pct, 1), "capacity_mw": _r(r.capacity_mw, 1), "avg_kw": _r(r.avg_system_kw, 2),
            "added_7d": _r(r.added_7d, 0), "candidates": int(r.candidates), "footprints": int(r.all_footprints),
            "potential_mw": _r(r.potential_mw, 1), "potential_gwh": _r(r.potential_gwh, 1), "untapped_mw": _r(r.untapped_mw, 1),
            "penetration_pct": _r(r.penetration_pct, 2), "gap_pct": _r(r.adoption_gap_pct, 1),
            "ghi": _r(r.ghi_kwh_m2_day, 3), "yield": _r(r.yield_kwh_per_kwp, 0), "area_km2": _r(r.area_km2, 0),
            "coverage_flag": bool(r.coverage_flag), "recs": list(r.recommendations),
            "farm_patches": int(ft.loc[r.district, "patches"]), "farm_patches_all": int(allp_n.get(r.district, 0)),
            "farm_ha": _r(ft.loc[r.district, "area_ha"], 0), "farm_mw": _r(ft.loc[r.district, "capacity_mw"], 1),
            "farm_gwh": _r(ft.loc[r.district, "generation_gwh"], 1),
            "osm_panels": int(osm_n.get((r.district, False), 0)), "osm_plants": int(osm_n.get((r.district, True), 0)),
        }
    _dump(dist, out / "districts.json")

    # ---- meta: defaults, constants, state totals, sources ----
    m = data["meta"]
    fmeta = fd["meta"]
    state = {k: (_r(v, 2) if isinstance(v, float) else v) for k, v in summary.items() if k not in ("fit", "coverage_flagged")}
    state.update({"districts": len(names), "farm_patches": int(len(screened)), "farm_patches_all": int(len(allp)),
                  "farm_ha": _r(screened["area_ha"].sum(), 0), "farm_mw": _r(screened["capacity_mw"].sum(), 1),
                  "farm_gwh": _r(screened["generation_gwh"].sum(), 1), "large_roofs": int(len(big)),
                  "large_roofs_free": int((~big["known_solar_osm"]).sum()),
                  "osm_panels": int((osm["kind"] != "plant").sum()), "osm_plants": int((osm["kind"] == "plant").sum()),
                  "official": m["official_state"], "tracker": {k: m["tracker"][k] for k in
                                                              ("installs", "applications", "capacity_mw", "as_on", "source", "url")},
                  "coverage_flagged": summary["coverage_flagged"]})
    _dump({"built_from": "src/build_site.py (app/model.py, app/farms.py, default assumptions)",
           "params": {k: v for k, v in vars(p).items()}, "farm_params": fp.as_dict(),
           "grid": {k: gm[k] for k in ("grid_deg", "lon0", "lat0", "big_min_m2", "top_n")},
           "roof_filter": model.big_roof_removals(data, p),
           "max_radius_km": sa.MAX_RADIUS_KM, "city_radius_km": CITY_RADIUS_KM,
           "districts": names, "ghi": [_r(solar.loc[d, "ghi_kwh_m2_day"], 4) for d in names],
           "state": state,
           "as_on": {"osm_solar": m["osm_solar"]["as_on"], "tracker": m["tracker"]["as_on"],
                     "official": m["official_state"]["as_on"], "farms": fmeta.get("built")},
           "farm_ha_per_mw_source": "MNRE Lok Sabha reply, PIB release 1941142 (20 Jul 2023): about four acres per MW",
           "farm_outlines": {"built": outl["built"], **outl["checks"]},
           "farm_ownership": {k: own_meta[k] for k in ("osm_base", "osm_areas_used", "sites", "sites_private",
                                                       "sites_public", "caveat")}},
          out / "meta.json")

    # ---- boundaries and place names (copied) ----
    shutil.copyfile(ROOT / "app" / "data" / "districts.geojson", out / "districts.geojson")
    shutil.copyfile(PICKER / "odisha.geojson", out / "odisha.geojson")
    shutil.copyfile(PICKER / "places.json", out / "places.json")
    _dump({"cols": ["name", "alt", "lat", "lon", "kind", "d", "osm_panels", "osm_plants"], "rows": cities(places, osm)},
          out / "cities.json")
    # ---- Review mode: what to label and how (no labels: the labels are made in the browser and downloaded as CSV) ----
    def sample(path, id_cols):
        df = vc.read_sample(path)
        return {"cols": id_cols, "rows": df[id_cols].values.tolist()}
    _dump({"roof": {"sample": sample(vc.ROOF_CSV, vc.ROOF_ID_COLUMNS), "columns": vc.ROOF_COLUMNS,
                    "labels": {k: list(v) for k, v in vc.ROOF_LABELS.items()}},
           "farm": {"sample": sample(vc.FARM_CSV, vc.FARM_ID_COLUMNS), "columns": vc.FARM_COLUMNS,
                    "labels": {k: list(v) for k, v in vc.FARM_LABELS.items()}},
           "corrections": {"columns": solar_positions.CORR_COLUMNS, "actions": list(solar_positions.ACTIONS),
                           "kinds": list(solar_positions.KINDS)},
           "roof_exclusions": {"columns": model.ROOF_EXCL_COLUMNS, "reasons": list(model.ROOF_EXCL_REASONS),
                               "file": f"app/data/{model.ROOF_EXCLUSIONS_FILE}",
                               "rows": [[_r(v, 6) if c in ("lat", "lon") else _r(v, 1) if c == "area_in_meters" else str(v)
                                         for c, v in zip(model.ROOF_EXCL_COLUMNS, r)]
                                        for r in data["roof_exclusions"][model.ROOF_EXCL_COLUMNS].itertuples(index=False)]}},
          out / "review.json")
    return {"cells": len(cells), "roofs": len(big), "farms": len(rows), "solar": len(osm), "subs": len(subs)}


if __name__ == "__main__":
    print(build())
    for f in sorted(OUT.iterdir()):
        print(f"{f.name:20s} {f.stat().st_size / 1024:8.0f} kB")
