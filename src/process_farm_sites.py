"""Ground-mounted solar screening: WorldCover land cover + Copernicus DEM slope + OSM grid context -> candidate land patches.

Method (all thresholds are in THRESHOLDS below and are copied into app/data/farm_meta.json):
 1. Grid: 100 m cells (1 ha) in an Albers equal-area projection covering Odisha (farm_common.CRS_AEA). A cell belongs to
    Odisha when its centre lies inside a Census-2011 district polygon.
 2. Land cover: every 10 m WorldCover pixel is assigned to the cell that contains its centre (exact projection of each pixel
    centre, read in windows so memory stays small). Per cell we count shrubland (20), grassland (30), cropland (40),
    bare/sparse (60), "excluded" = tree (10) + built-up (50) + water (80) + herbaceous wetland (90) + mangroves (95),
    and other valid classes (snow 70, moss 100). No-data pixels are ignored.
 3. Slope: Copernicus DEM GLO-90 reprojected to the same grid (bilinear), slope in percent = 100 x |gradient|,
    central differences on the 100 m grid.
 4. Cells whose centre lies in an OSM water polygon (rivers bank to bank, reservoirs at full level, lakes, ponds) are dropped:
    WorldCover often shows dry riverbeds and reservoir drawdown zones as bare ground or grass.
    A cell is eligible for basis
      open       when shrub + grass + bare >= 50 % of its valid pixels and excluded < 50 %,
      open+crop  when shrub + grass + bare + crop >= 50 % and excluded < 50 % (cropland: agrivoltaic / stilt only),
    and its slope is at most THRESHOLDS["cell_max_slope_pct"] (a loose cap; the app's slider does the real filtering).
 5. Eligible cells are joined 8-connected into patches. A component larger than split_component_ha is cut along a
    split_block_km grid so one row never stands for a whole plain of farmland.
 6. Per patch: area_ha = sum over its cells of (eligible pixels / valid pixels) x 1 ha, so excluded and (for `open`) crop
    pixels never add area; land-cover shares over all valid pixels in its cells; mean and 90th-percentile cell slope;
    the shortest distance from any of its cell centres to an OSM substation, an OSM power line (densified every 50 m)
    and an existing solar plant; whether any cell touches an OSM protected area; the district that contains its centroid
    (area-weighted; if the centroid falls outside every district, the district holding most of its cells).
Patches under min_patch_ha are dropped here; src/build_farm_data.py raises the minimum further to fit the 3 MB budget.

Inputs:  data/raw/worldcover/*.tif, data/raw/dem/*.tif (fetch_worldcover.py, fetch_dem.py),
         data/processed/farm/osm_substations.csv, osm_lines.geojson, osm_protected.geojson, osm_water.geojson (fetch_osm_power.py),
         app/data/osm_solar.csv (kind == "plant"), data/processed/odisha_districts_2011.geojson (fetch_boundaries.py)
Outputs: data/processed/farm/lc_counts.npy, slope_pct.npy (cached cell grids), patches_all.parquet, process_stats.json
Usage:   python src/process_farm_sites.py [--recount]     (--recount ignores the cached land-cover and slope grids)
"""
from __future__ import annotations

import glob
import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.windows import Window
from scipy import ndimage
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).parent))
from farm_common import CELL_M, CRS_AEA, CRS_NAME, PROC, RAW, load_manifest, odisha_districts, sha256  # noqa: E402

THRESHOLDS = {
    "open_min_share_pct": 50.0,      # shrub+grass+bare (+crop for open+crop) at least this share of a cell's valid pixels (loose; assumption)
    "excluded_max_share_pct": 50.0,  # tree+built-up+water+wetland+mangrove strictly below this share (loose; assumption)
    "cell_max_slope_pct": 20.0,      # loose cap on a cell's slope, above every cited screening limit; the app slider filters further
    "min_patch_ha": 1.0,             # floor here; build_farm_data.py raises it to keep farm_patches.csv <= 3 MB
    "split_component_ha": 2500.0,    # connected components larger than this are cut along the block grid below
    "split_block_km": 5.0,
    "line_densify_m": 50.0,          # power lines are sampled every 50 m for the distance search (error <= 25 m)
    # Substations a plant cannot feed into the public grid at: railway traction and private industrial ones (OSM tag substation=*).
    # Most OSM substations in Odisha carry no substation=* tag, so untagged ones are all kept.
    "substation_types_excluded": ["traction", "industrial"],
    # Cells whose centre lies in an OSM water polygon (natural=water, landuse=reservoir) are never eligible: rivers are mapped
    # bank to bank and reservoirs at full level, so this removes dry-season sand bars and drawdown zones that WorldCover
    # (a 2021 composite) shows as bare ground or grass.
    "exclude_osm_water": "natural=water or landuse=reservoir, cell centre inside",
}
GROUPS = ["shrub", "grass", "crop", "bare", "excluded", "other"]
WC_CLASS_GROUP = {20: 0, 30: 1, 40: 2, 60: 3, 10: 4, 50: 4, 80: 4, 90: 4, 95: 4, 70: 5, 100: 5}
LUT = np.full(256, 255, np.uint8)
for _k, _v in WC_CLASS_GROUP.items():
    LUT[_k] = _v
WIN = 2000  # WorldCover window edge in pixels (about 0.17 degrees); about 250 MB per worker
COUNTS = PROC / "lc_counts.npy"
SLOPE = PROC / "slope_pct.npy"
GRIDINFO = PROC / "grid.json"


# ---------------- grid ----------------
def make_grid():
    d = odisha_districts()
    da = d.to_crs(CRS_AEA)
    xmin, ymin, xmax, ymax = da.total_bounds
    x0 = math.floor((xmin - 2000) / CELL_M) * CELL_M
    y0 = math.floor((ymin - 2000) / CELL_M) * CELL_M
    x1 = math.ceil((xmax + 2000) / CELL_M) * CELL_M
    y1 = math.ceil((ymax + 2000) / CELL_M) * CELL_M
    nx, ny = int(round((x1 - x0) / CELL_M)), int(round((y1 - y0) / CELL_M))
    T = Affine(CELL_M, 0, x0, 0, -CELL_M, y1)
    didx = rasterize([(g, i + 1) for i, g in enumerate(da.geometry)], out_shape=(ny, nx), transform=T, fill=0,
                     dtype="uint8", all_touched=False)
    return d, da, T, nx, ny, didx


# ---------------- land cover counts (parallel, windowed) ----------------
_W: dict = {}


def _init(T: tuple, nx: int, ny: int) -> None:
    from pyproj import Transformer
    _W.update(tr=Transformer.from_crs("EPSG:4326", CRS_AEA, always_xy=True), T=Affine(*T[:6]), nx=nx, ny=ny)


def _count(task):
    path, row, col, h, w = task
    with rasterio.open(path) as src:
        win = Window(col, row, w, h)
        a = src.read(1, window=win)
        t = src.window_transform(win)
    g = LUT[a]
    rr, cc = np.nonzero(g != 255)
    if rr.size == 0:
        return None
    lon = t.c + (cc + 0.5) * t.a
    lat = t.f + (rr + 0.5) * t.e
    x, y = _W["tr"].transform(lon, lat)
    T = _W["T"]
    ix = np.floor((x - T.c) / CELL_M).astype(np.int64)
    iy = np.floor((T.f - y) / CELL_M).astype(np.int64)
    ok = (ix >= 0) & (ix < _W["nx"]) & (iy >= 0) & (iy < _W["ny"])
    if not ok.any():
        return None
    ix, iy, gg = ix[ok], iy[ok], g[rr[ok], cc[ok]].astype(np.int64)
    x0, y0 = int(ix.min()), int(iy.min())
    wx, wy = int(ix.max()) - x0 + 1, int(iy.max()) - y0 + 1
    cnt = np.bincount(((iy - y0) * wx + (ix - x0)) * len(GROUPS) + gg, minlength=wy * wx * len(GROUPS))
    assert cnt.max() < 256
    return y0, x0, cnt.reshape(wy, wx, len(GROUPS)).astype(np.uint8)


def land_cover_counts(T, nx, ny, outline) -> tuple[np.ndarray, dict]:
    from shapely.geometry import box
    tifs = sorted(glob.glob(str(RAW / "worldcover" / "ESA_WorldCover_10m_2021_v200_*_Map.tif")))
    if not tifs:
        raise SystemExit("no WorldCover tiles: run python src/fetch_worldcover.py")
    shape = outline.buffer(0.02)
    tasks, info = [], {}
    for p in tifs:
        with rasterio.open(p) as src:
            info[os.path.basename(p)] = {"nodata": src.nodata, "dtype": src.dtypes[0], "crs": str(src.crs), "res": src.res}
            for row in range(0, src.height, WIN):
                for col in range(0, src.width, WIN):
                    win = Window(col, row, min(WIN, src.width - col), min(WIN, src.height - row))
                    if box(*rasterio.windows.bounds(win, src.transform)).intersects(shape):
                        tasks.append((p, row, col, int(win.height), int(win.width)))
    print(f"land cover: {len(tifs)} tiles, {len(tasks)} windows of {WIN} px", flush=True)
    counts = np.zeros((ny, nx, len(GROUPS)), np.uint8)
    t0 = time.time()
    workers = max(1, (os.cpu_count() or 2) - 2)
    with ProcessPoolExecutor(max_workers=workers, initializer=_init, initargs=(tuple(T), nx, ny)) as ex:
        for i, res in enumerate(ex.map(_count, tasks, chunksize=2), 1):
            if res is not None:
                y0, x0, c = res
                view = counts[y0:y0 + c.shape[0], x0:x0 + c.shape[1]]
                view += c  # a cell holds at most ~126 WorldCover pixels, so uint8 cannot overflow
            if i % 100 == 0 or i == len(tasks):
                print(f"  {i}/{len(tasks)} windows, {time.time() - t0:.0f}s", flush=True)
    return counts, info


# ---------------- slope ----------------
def slope_grid(T, nx, ny, outline) -> tuple[np.ndarray, dict]:
    from rasterio.merge import merge
    from rasterio.warp import Resampling, reproject
    tifs = sorted(glob.glob(str(RAW / "dem" / "Copernicus_DSM_COG_30_*_DEM.tif")))
    if not tifs:
        raise SystemExit("no DEM tiles: run python src/fetch_dem.py")
    xmin, ymin, xmax, ymax = outline.buffer(0.1).bounds
    srcs = [rasterio.open(p) for p in tifs]
    info = {"tiles": len(tifs), "nodata": srcs[0].nodata, "res_deg": srcs[0].res, "crs": str(srcs[0].crs)}
    # Snap the mosaic bounds outward to the tiles' own pixel lattice. rasterio.merge rounds each tile's destination offset,
    # so unsnapped bounds would paste every tile about 0.7 pixel (~65 m) off its georeferencing.
    t0 = srcs[0].transform
    step_x, step_y = t0.a, -t0.e
    left = t0.c + math.floor((xmin - t0.c) / step_x) * step_x
    right = t0.c + math.ceil((xmax - t0.c) / step_x) * step_x
    top = t0.f - math.floor((t0.f - ymax) / step_y) * step_y
    bottom = t0.f - math.ceil((t0.f - ymin) / step_y) * step_y
    for s_ in srcs:  # every tile must sit on the same lattice for the snap to hold
        fx, fy = (s_.transform.c - t0.c) / step_x, (t0.f - s_.transform.f) / step_y
        assert abs(fx - round(fx)) < 1e-6 and abs(fy - round(fy)) < 1e-6, s_.name
    arr, tr = merge(srcs, bounds=(left, bottom, right, top), nodata=-32768.0, dtype="float32")
    for s in srcs:
        s.close()
    dem = np.full((ny, nx), np.nan, np.float32)
    reproject(arr[0], dem, src_transform=tr, src_crs="EPSG:4326", src_nodata=-32768.0, dst_transform=T, dst_crs=CRS_AEA,
              dst_nodata=np.nan, resampling=Resampling.bilinear)
    gy, gx = np.gradient(dem, CELL_M)
    slope = (100.0 * np.hypot(gx, gy)).astype(np.float32)
    info.update(elev_min=float(np.nanmin(dem)), elev_max=float(np.nanmax(dem)))
    return slope, info


# ---------------- context layers ----------------
def context_layers(T, nx, ny):
    import geopandas as gpd
    import shapely
    from pyproj import Transformer
    tr = Transformer.from_crs("EPSG:4326", CRS_AEA, always_xy=True)
    subs_all = pd.read_csv(PROC / "osm_substations.csv", dtype={"substation": str}, keep_default_na=False,
                           na_values={"kv": [""]})
    subs = subs_all[~subs_all["substation"].isin(THRESHOLDS["substation_types_excluded"])].reset_index(drop=True)
    subs.to_csv(PROC / "osm_substations_used.csv", index=False)
    print(f"substations: {len(subs_all)} in OSM, {len(subs_all) - len(subs)} excluded by type, {len(subs)} used", flush=True)
    sx, sy = tr.transform(subs["lon"].to_numpy(), subs["lat"].to_numpy())
    lines = gpd.read_file(PROC / "osm_lines.geojson").to_crs(CRS_AEA)
    pts = shapely.get_coordinates(shapely.segmentize(lines.geometry.values, THRESHOLDS["line_densify_m"]))
    plants = pd.read_csv("app/data/osm_solar.csv")
    plants = plants[plants["kind"] == "plant"]
    px, py = tr.transform(plants["lon"].to_numpy(), plants["lat"].to_numpy())
    prot = gpd.read_file(PROC / "osm_protected.geojson").to_crs(CRS_AEA)
    prot = prot[prot.geometry.notna() & ~prot.geometry.is_empty]
    prot_mask = rasterize([(g, 1) for g in prot.geometry], out_shape=(ny, nx), transform=T, fill=0, dtype="uint8",
                          all_touched=True).astype(bool) if len(prot) else np.zeros((ny, nx), bool)
    water = gpd.read_file(PROC / "osm_water.geojson").to_crs(CRS_AEA)
    water = water[water.geometry.notna() & ~water.geometry.is_empty]
    water_mask = rasterize([(g, 1) for g in water.geometry], out_shape=(ny, nx), transform=T, fill=0, dtype="uint8",
                           all_touched=False).astype(bool)
    return {
        "water_mask": water_mask, "n_water": len(water),
        "subs": subs, "n_subs_osm": len(subs_all), "sub_tree": cKDTree(np.c_[sx, sy]),
        "line_tree": cKDTree(pts), "n_line_pts": len(pts), "n_lines": len(lines),
        "plant_tree": cKDTree(np.c_[px, py]), "n_plants": len(plants),
        "prot_mask": prot_mask, "n_protected": len(prot),
    }


# ---------------- patches ----------------
def label_and_split(mask: np.ndarray) -> np.ndarray:
    """8-connected labels; components above split_component_ha are re-labelled block by block."""
    st = np.ones((3, 3), bool)
    lab, n = ndimage.label(mask, structure=st)
    sizes = np.bincount(lab.ravel())
    giant = np.flatnonzero(sizes * CELL_M ** 2 / 1e4 > THRESHOLDS["split_component_ha"])
    giant = giant[giant > 0]
    if len(giant):
        gmask = np.isin(lab, giant)
        B = int(round(THRESHOLDS["split_block_km"] * 1000 / CELL_M))
        nxt = n + 1
        for by in range(0, mask.shape[0], B):
            for bx in range(0, mask.shape[1], B):
                sub = gmask[by:by + B, bx:bx + B]
                if not sub.any():
                    continue
                l2, k = ndimage.label(sub, structure=st)
                blk = lab[by:by + B, bx:bx + B]
                blk[sub] = l2[sub] + (nxt - 1)
                nxt += k
    print(f"  {n} components, {len(giant)} split into blocks", flush=True)
    return lab


def patch_table(basis: str, counts: np.ndarray, slope: np.ndarray, didx: np.ndarray, T, ctx: dict, dnames: list,
                districts_ll) -> tuple[pd.DataFrame, dict]:
    import geopandas as gpd
    from pyproj import Transformer
    def band(i: int) -> np.ndarray:  # one class at a time, so the 6-class uint8 grid is never copied whole
        return counts[..., i].astype(np.int32)
    valid = counts.sum(axis=2, dtype=np.int32)
    elig_px = band(0) + band(1) + band(3) + (band(2) if basis == "open+crop" else 0)
    excl = band(4)
    ok_slope = np.nan_to_num(slope, nan=np.inf) <= THRESHOLDS["cell_max_slope_pct"]
    mask = ((valid > 0) & (didx > 0) & (elig_px * 100 >= THRESHOLDS["open_min_share_pct"] * valid)
            & (excl * 100 < THRESHOLDS["excluded_max_share_pct"] * valid))
    stats = {"cells_landcover_ok": int(mask.sum()), "cells_removed_by_osm_water": int((mask & ctx["water_mask"]).sum())}
    mask &= ~ctx["water_mask"]
    stats["cells_removed_by_slope_cap"] = int((mask & ~ok_slope).sum())
    mask &= ok_slope
    stats["cells_eligible"] = int(mask.sum())
    lab = label_and_split(mask)

    cell = np.flatnonzero(mask)
    _, p = np.unique(lab.ravel()[cell], return_inverse=True)
    del lab
    w = (elig_px.ravel()[cell] / valid.ravel()[cell]) * (CELL_M ** 2 / 1e4)  # eligible hectares in each cell
    area = np.bincount(p, weights=w)
    keep_patch = area >= THRESHOLDS["min_patch_ha"]
    stats.update(patches_before_floor=int(len(area)), patches_after_floor=int(keep_patch.sum()),
                 area_ha_before_floor=float(area.sum()))
    sel = keep_patch[p]
    cell, p, w = cell[sel], p[sel], w[sel]
    _, p = np.unique(p, return_inverse=True)
    n_p = int(p.max()) + 1
    area = np.bincount(p, weights=w, minlength=n_p)
    n_cells = np.bincount(p, minlength=n_p)

    iy, ix = np.divmod(cell, mask.shape[1])
    x = T.c + (ix + 0.5) * CELL_M
    y = T.f - (iy + 0.5) * CELL_M
    cxy = np.c_[x, y]
    out = pd.DataFrame({"land_basis": basis, "area_ha": area, "footprint_ha": n_cells * CELL_M ** 2 / 1e4})
    vsum = np.bincount(p, weights=valid.ravel()[cell], minlength=n_p)
    for gi, name in [(0, "shrub"), (1, "grass"), (3, "bare"), (2, "crop"), (4, "excluded")]:
        out[f"share_{name}_pct"] = 100 * np.bincount(p, weights=counts[..., gi].ravel()[cell], minlength=n_p) / vsum
    # slope: mean and nearest-rank 90th percentile over the patch's cells
    s = slope.ravel()[cell]
    out["slope_mean_pct"] = np.bincount(p, weights=s, minlength=n_p) / n_cells
    order = np.lexsort((s, p))
    start = np.r_[0, np.cumsum(n_cells)[:-1]]
    out["slope_p90_pct"] = s[order][start + np.ceil(0.9 * n_cells).astype(np.int64) - 1]
    # centroid (area-weighted) and bounding box
    inv = Transformer.from_crs(CRS_AEA, "EPSG:4326", always_xy=True)
    cx = np.bincount(p, weights=w * x, minlength=n_p) / area
    cy = np.bincount(p, weights=w * y, minlength=n_p) / area
    out["lon"], out["lat"] = inv.transform(cx, cy)
    half = CELL_M / 2
    corners = [inv.transform(x + dx, y + dy) for dx in (-half, half) for dy in (-half, half)]
    lon_c = np.column_stack([cc[0] for cc in corners])
    lat_c = np.column_stack([cc[1] for cc in corners])
    g = pd.DataFrame({"p": p, "lo_min": lon_c.min(1), "lo_max": lon_c.max(1), "la_min": lat_c.min(1), "la_max": lat_c.max(1)})
    bb = g.groupby("p").agg(xmin=("lo_min", "min"), xmax=("lo_max", "max"), ymin=("la_min", "min"), ymax=("la_max", "max"))
    out = out.join(bb.reset_index(drop=True))
    # distances (km) from the nearest cell centre of the patch
    d, j = ctx["sub_tree"].query(cxy, workers=-1)
    nd = pd.DataFrame({"p": p, "d": d, "j": j}).sort_values("d").drop_duplicates("p").set_index("p").sort_index()
    out["dist_substation_km"] = nd["d"].to_numpy() / 1000
    sub = ctx["subs"].iloc[nd["j"].to_numpy()]
    out["substation_kv"] = sub["kv"].to_numpy()
    out["substation_osm"] = (sub["osm_type"] + "/" + sub["osm_id"].astype(str)).to_numpy()
    d, _ = ctx["line_tree"].query(cxy, workers=-1)
    out["dist_line_km"] = pd.Series(d).groupby(p).min().to_numpy() / 1000
    out["in_protected"] = np.bincount(p, weights=ctx["prot_mask"].ravel()[cell], minlength=n_p) > 0
    d, _ = ctx["plant_tree"].query(cxy, workers=-1)
    out["dist_solar_plant_km"] = pd.Series(d).groupby(p).min().to_numpy() / 1000
    # district: centroid in polygon, else the district holding most of the patch's cells
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(out["lon"], out["lat"]), crs=4326)
    hit = gpd.sjoin(pts, districts_ll[["district", "geometry"]], predicate="within", how="left")
    hit = hit[~hit.index.duplicated()]
    out["district"] = hit["district"].to_numpy()
    di = didx.ravel()[cell]
    maj = pd.DataFrame({"p": p, "d": di}).value_counts().reset_index().drop_duplicates("p").set_index("p")["d"].sort_index()
    fallback = out["district"].isna()
    out.loc[fallback, "district"] = [dnames[k - 1] for k in maj.to_numpy()[fallback.to_numpy()]]
    stats.update(patches=int(n_p), district_by_majority=int(fallback.sum()), area_ha=float(area.sum()),
                 in_protected=int(out["in_protected"].sum()))
    return out, stats


def main() -> None:
    t0 = time.time()
    PROC.mkdir(parents=True, exist_ok=True)
    d, da, T, nx, ny, didx = make_grid()
    outline = d.geometry.union_all()
    print(f"grid {nx} x {ny} cells of {CELL_M:.0f} m; {int((didx > 0).sum()):,} cells inside Odisha", flush=True)
    gridinfo = {"crs": CRS_AEA, "transform": list(T)[:6], "nx": nx, "ny": ny, "method": 2,  # 2 = DEM mosaic snapped to its grid
                "worldcover": {k: v["sha256"] for k, v in load_manifest(RAW / "worldcover").items() if k.endswith(".tif")},
                "dem": {k: v["sha256"] for k, v in load_manifest(RAW / "dem").items() if k.endswith(".tif")}}
    cached = (GRIDINFO.exists() and COUNTS.exists() and SLOPE.exists() and "--recount" not in sys.argv
              and json.loads(GRIDINFO.read_text()).get("inputs") == gridinfo)
    if cached:
        counts, slope = np.load(COUNTS), np.load(SLOPE)
        info = json.loads(GRIDINFO.read_text())["info"]
        print("using cached land-cover and slope grids", flush=True)
    else:
        counts, wc_info = land_cover_counts(T, nx, ny, outline)
        slope, dem_info = slope_grid(T, nx, ny, outline)
        np.save(COUNTS, counts)
        np.save(SLOPE, slope)
        info = {"worldcover": wc_info, "dem": dem_info}
        GRIDINFO.write_text(json.dumps({"inputs": gridinfo, "info": info}, indent=1))
    inside = didx > 0
    valid = counts.sum(axis=2)
    print(f"cells inside Odisha with land cover: {int((inside & (valid > 0)).sum()):,}; "
          f"without: {int((inside & (valid == 0)).sum()):,}; slope NaN inside: {int((inside & np.isnan(slope)).sum()):,}", flush=True)
    ctx = context_layers(T, nx, ny)
    print(f"context: {len(ctx['subs'])} substations, {ctx['n_lines']} lines ({ctx['n_line_pts']} points), "
          f"{ctx['n_plants']} solar plants, {ctx['n_protected']} protected polygons, {ctx['n_water']} water polygons "
          f"({int((ctx['water_mask'] & inside).sum()):,} cells)", flush=True)
    dnames = d["district"].tolist()
    tables, stats = [], {}
    for basis in ["open", "open+crop"]:
        print(f"basis {basis}", flush=True)
        tab, st = patch_table(basis, counts, slope, didx, T, ctx, dnames, d)
        tables.append(tab)
        stats[basis] = st
        print(f"  {st}", flush=True)
    allp = pd.concat(tables, ignore_index=True)
    allp.to_parquet(PROC / "patches_all.parquet", index=False)
    # Odisha-wide land-cover shares (sanity check against WorldCover's own statistics)
    tot = counts[inside].sum(axis=0).astype(float)
    stats["odisha_landcover_share_pct"] = {g: round(100 * v / tot.sum(), 2) for g, v in zip(GROUPS, tot)}
    stats["grid"] = {"crs": CRS_AEA, "crs_name": CRS_NAME, "cell_m": CELL_M, "nx": nx, "ny": ny,
                     "cells_in_odisha": int(inside.sum())}
    stats["thresholds"] = THRESHOLDS
    stats["inputs"] = {"worldcover": info.get("worldcover"), "dem": info.get("dem"),
                       "osm_solar_csv_sha256": sha256("app/data/osm_solar.csv")}
    stats["context"] = {k: ctx[k] for k in ("n_lines", "n_line_pts", "n_plants", "n_protected", "n_subs_osm", "n_water")} | {
        "n_substations_used": len(ctx["subs"])}
    stats["seconds"] = round(time.time() - t0)
    (PROC / "process_stats.json").write_text(json.dumps(stats, indent=1, default=str))
    print(json.dumps({k: stats[k] for k in ("open", "open+crop", "odisha_landcover_share_pct")}, indent=1))
    print(f"{len(allp):,} patches -> {PROC / 'patches_all.parquet'} in {stats['seconds']} s")


if __name__ == "__main__":
    main()
