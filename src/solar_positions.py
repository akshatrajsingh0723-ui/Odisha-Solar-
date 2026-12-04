"""Where each OSM solar feature really is: outline-based points, plant sites, and hand corrections.

fetch_osm_solar.py stores the middle of each feature's bounding box ("out center"), which can sit beside an L-shaped or
multi-part plant. This module replaces that point with a point that is always inside the feature's own outline
(data/processed/osm_solar_geom.geojson, from fetch_osm_solar_geom.py), groups the polygons of one plant into a site, and
then applies the hand corrections in data/corrections/solar_corrections.csv (checked by a person on imagery; see
docs/validation/LABELLING_GUIDE.md). Used by build_app_data.py; can also be run alone to refresh app/data/osm_solar.csv
and app/data/osm_solar_geom.geojson without rebuilding the rest of app/data.

The output is deterministic: rows sorted by (osm_type, osm_id), coordinates rounded, no timestamps.

Usage: python src/solar_positions.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely
from shapely import wkt as shp_wkt
from shapely.geometry import mapping, shape

ROOT = Path(__file__).resolve().parents[1]
GEOM = ROOT / "data" / "processed" / "osm_solar_geom.geojson"
CORRECTIONS = ROOT / "data" / "corrections" / "solar_corrections.csv"
CORR_COLUMNS = ["osm_type", "osm_id", "action", "kind", "name", "lat", "lon", "wkt",
                "checker", "imagery", "imagery_date", "reason", "notes"]
ACTIONS = ("move", "outline", "hide", "add")
KINDS = ("plant", "rooftop", "other")
# Odisha's bounding box with a margin: a corrected point outside it is a typing mistake (lat/lon swapped, etc.).
LAT_RANGE, LON_RANGE = (17.5, 22.8), (81.2, 87.7)
SITE_GAP_M = 150  # plant polygons closer than this belong to one site (one plant mapped as several polygons)
TO_M = "+proj=aea +lat_1=12 +lat_2=24 +lat_0=20 +lon_0=84 +datum=WGS84"


def read_corrections(path: Path = CORRECTIONS) -> pd.DataFrame:
    """The hand-correction table, checked. Every row needs an action, a checker (human initials) and a reason."""
    if not Path(path).exists():
        return pd.DataFrame(columns=CORR_COLUMNS)
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    if list(df.columns) != CORR_COLUMNS:
        raise ValueError(f"{path}: columns must be exactly {CORR_COLUMNS}, got {list(df.columns)}")
    df = df.apply(lambda c: c.str.strip())
    problems = []
    for i, r in df.iterrows():
        where = f"row {i + 2} ({r['osm_type']}/{r['osm_id']})"
        if r["action"] not in ACTIONS:
            problems.append(f"{where}: action must be one of {ACTIONS}")
        if not r["checker"]:
            problems.append(f"{where}: checker (the initials of the person who looked) is required")
        if not r["reason"]:
            problems.append(f"{where}: reason is required")
        if r["osm_type"] not in ("node", "way", "relation", "manual"):
            problems.append(f"{where}: osm_type must be node, way, relation or manual")
        if not r["osm_id"].lstrip("-").isdigit():
            problems.append(f"{where}: osm_id must be a whole number")
        if r["action"] in ("move", "add"):
            try:
                lat, lon = float(r["lat"]), float(r["lon"])
                if not (LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LON_RANGE[0] <= lon <= LON_RANGE[1]):
                    problems.append(f"{where}: {lat}, {lon} is outside Odisha (lat and lon swapped?)")
            except ValueError:
                problems.append(f"{where}: lat and lon are required numbers for {r['action']}")
        if r["action"] == "outline":
            try:
                g = shp_wkt.loads(r["wkt"])
                if g.geom_type not in ("Polygon", "MultiPolygon") or not g.is_valid:
                    problems.append(f"{where}: wkt must be a valid POLYGON or MULTIPOLYGON")
            except Exception:  # noqa: BLE001 - any parse failure is a data error to report
                problems.append(f"{where}: wkt does not parse")
        if r["action"] == "add":
            if r["osm_type"] != "manual":
                problems.append(f"{where}: an added feature has osm_type 'manual'")
            if r["kind"] not in KINDS:
                problems.append(f"{where}: kind must be one of {KINDS}")
        if r["action"] != "add" and r["osm_type"] == "manual":
            problems.append(f"{where}: only 'add' can use osm_type 'manual'")
    dup = df[df.duplicated(["osm_type", "osm_id"], keep=False)]
    if len(dup):
        problems.append(f"one row per feature: duplicated {sorted(set(dup['osm_type'] + '/' + dup['osm_id']))}")
    if problems:
        raise ValueError(f"{path}:\n  " + "\n  ".join(problems))
    return df.sort_values(["osm_type", "osm_id"], key=lambda s: s if s.name == "osm_type" else s.astype(int))


def load_outlines(path: Path = GEOM) -> dict:
    if not Path(path).exists():
        return {}
    js = json.loads(Path(path).read_text(encoding="utf-8"))
    return {(f["properties"]["osm_type"], int(f["properties"]["osm_id"])): f for f in js["features"]}


def _area_m2(g) -> float:
    return float(gpd.GeoSeries([g], crs=4326).to_crs(TO_M).area.iloc[0])


def apply(osm: pd.DataFrame, outlines: dict, corr: pd.DataFrame) -> tuple[pd.DataFrame, list]:
    """osm: the table from fetch_osm_solar.py (osm_type, osm_id, lat, lon, kind, ...).
    Returns the table with lat/lon moved inside each outline, plus area_m2, pos_src and site_id columns, and the list of
    outline features to draw (GeoJSON Feature dicts)."""
    osm = osm.copy()
    osm["osm_id"] = osm["osm_id"].astype("int64")
    osm["pos_src"] = "osm_bbox_centre"
    osm["area_m2"] = float("nan")
    geoms = {}
    for i, r in osm.iterrows():
        f = outlines.get((r["osm_type"], int(r["osm_id"])))
        if f is None:
            continue
        p = f["properties"]
        osm.at[i, "lat"], osm.at[i, "lon"] = p["rep_lat"], p["rep_lon"]
        osm.at[i, "area_m2"] = p["area_m2"]
        osm.at[i, "pos_src"] = "osm_outline"
        geoms[i] = shape(f["geometry"])

    hidden = set()
    for _, c in corr.iterrows():
        key = (c["osm_type"], int(c["osm_id"]))
        if c["action"] == "add":
            row = {col: "" for col in osm.columns}
            row.update(osm_type="manual", osm_id=int(c["osm_id"]), lat=float(c["lat"]), lon=float(c["lon"]),
                       kind=c["kind"], power="plant" if c["kind"] == "plant" else "generator", name=c["name"],
                       area_m2=float("nan"), pos_src="hand")
            osm = pd.concat([osm, pd.DataFrame([row])], ignore_index=True)
            continue
        hit = osm.index[(osm["osm_type"] == key[0]) & (osm["osm_id"] == key[1])]
        if not len(hit):
            raise ValueError(f"{CORRECTIONS.name}: {key[0]}/{key[1]} is not in the OSM snapshot")
        i = hit[0]
        if c["action"] == "hide":
            hidden.add(i)
        elif c["action"] == "move":
            osm.at[i, "lat"], osm.at[i, "lon"] = float(c["lat"]), float(c["lon"])
            osm.at[i, "pos_src"] = "hand"
        elif c["action"] == "outline":
            g = shp_wkt.loads(c["wkt"])
            geoms[i] = g
            rp = g.representative_point()
            osm.at[i, "lat"], osm.at[i, "lon"] = rp.y, rp.x
            osm.at[i, "area_m2"] = _area_m2(g)
            osm.at[i, "pos_src"] = "hand"
        if c["name"]:
            osm.at[i, "name"] = c["name"]
    osm = osm.drop(index=sorted(hidden))
    geoms = {i: g for i, g in geoms.items() if i not in hidden}

    # Plant sites: plant outlines (or points) closer than SITE_GAP_M to each other are one site.
    plants = osm[osm["kind"] == "plant"]
    shapes = gpd.GeoSeries([geoms.get(i, shapely.Point(r["lon"], r["lat"])) for i, r in plants.iterrows()],
                           index=plants.index, crs=4326).to_crs(TO_M)
    site = {}
    for j, i in enumerate(plants.sort_values(["osm_type", "osm_id"]).index):
        if i in site:
            continue
        site[i] = j
        stack = [i]
        while stack:
            k = stack.pop()
            near = shapes.index[shapes.distance(shapes[k]) < SITE_GAP_M]
            for n in near:
                if n not in site:
                    site[n] = j
                    stack.append(n)
    osm["site_id"] = pd.Series(site, dtype="Int64").reindex(osm.index)
    # number sites 1..N by their first member, so the ids are stable and readable
    first = osm.dropna(subset=["site_id"]).groupby("site_id").head(1)
    renum = {old: new + 1 for new, old in enumerate(first.sort_values(["osm_type", "osm_id"])["site_id"])}
    osm["site_id"] = osm["site_id"].map(renum).astype("Int64")

    osm["lat"] = osm["lat"].astype(float).round(7)
    osm["lon"] = osm["lon"].astype(float).round(7)
    osm["area_m2"] = osm["area_m2"].astype(float).round(1)
    osm = osm.sort_values(["osm_type", "osm_id"]).reset_index(drop=True)
    feats = []
    for i, r in osm.iterrows():
        g = None
        if r["pos_src"] in ("osm_outline", "hand") and r["osm_type"] != "manual":
            key = (r["osm_type"], int(r["osm_id"]))
            gc = corr[(corr["osm_type"] == key[0]) & (corr["osm_id"].astype(int) == key[1]) & (corr["action"] == "outline")]
            if len(gc):
                g = shp_wkt.loads(gc.iloc[0]["wkt"])
            elif key in outlines:
                g = shape(outlines[key]["geometry"])
        if g is None:
            continue
        feats.append({"type": "Feature",
                      "properties": {"osm_type": r["osm_type"], "osm_id": int(r["osm_id"]), "kind": r["kind"]},
                      "geometry": mapping(shapely.set_precision(g, 1e-6))})
    return osm, feats


def build(out_dir: str = "app/data") -> pd.DataFrame:
    """Write <out_dir>/osm_solar.csv (one row per feature, district by point-in-polygon on the corrected point) and
    <out_dir>/osm_solar_geom.geojson (outlines to draw). Paths are relative to the project root."""
    os.chdir(ROOT)
    out, feats = apply(pd.read_csv("data/processed/osm_solar_odisha.csv"), load_outlines(), read_corrections())
    pts = gpd.GeoDataFrame(out, geometry=gpd.points_from_xy(out["lon"], out["lat"]), crs=4326)
    dist = gpd.read_file("data/processed/odisha_districts_2011.geojson")[["DISTRICT", "geometry"]].to_crs(4326)
    out = gpd.sjoin(pts, dist, how="left", predicate="within").rename(columns={"DISTRICT": "district"})
    out = pd.DataFrame(out.drop(columns=["geometry", "index_right"]))
    out.to_csv(f"{out_dir}/osm_solar.csv", index=False)
    with open(f"{out_dir}/osm_solar_geom.geojson", "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f, separators=(",", ":"))
    return out


def provenance() -> dict:
    """What to record in app/data/meta.json -> osm_solar about the outlines and the hand corrections."""
    geom = json.loads(GEOM.read_text(encoding="utf-8")) if GEOM.exists() else {}
    corr = read_corrections()
    return {"outlines_snapshot": geom.get("source"), "outlines_sha256": geom.get("sha256"),
            "position": "a point inside each feature's own OSM outline (shapely representative_point); "
                        "bounding-box centre where OSM has no closed outline",
            "hand_corrections": int(len(corr)),
            "corrections_file": "data/corrections/solar_corrections.csv"}


def main() -> None:
    before = pd.read_csv(ROOT / "data" / "processed" / "osm_solar_odisha.csv")[["osm_type", "osm_id", "lat", "lon"]]
    out = build()
    # keep app/data/meta.json in step without rebuilding everything else (build_app_data.py writes the same keys)
    meta_path = ROOT / "app" / "data" / "meta.json"
    meta = json.loads(meta_path.read_text())
    meta["osm_solar"].update(features=int(len(out)),
                             by_kind={k: int(v) for k, v in out["kind"].value_counts().items()}, **provenance())
    with open(meta_path, "w") as f:
        json.dump(meta, f, indent=1)
    m = out.merge(before, on=["osm_type", "osm_id"], suffixes=("", "_old"))
    moved = ((m["lat"] - m["lat_old"]).abs() + (m["lon"] - m["lon_old"]).abs()) > 1e-6
    print(f"{len(out)} features {out['pos_src'].value_counts().to_dict()}, {int(moved.sum())} moved, "
          f"{out['site_id'].nunique()} plant sites -> app/data/osm_solar.csv, app/data/osm_solar_geom.geojson")


if __name__ == "__main__":
    main()
