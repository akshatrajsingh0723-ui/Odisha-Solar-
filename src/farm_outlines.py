"""Exact outlines of the solar farm candidate sites, rebuilt cell by cell from ESA WorldCover (for the map website).

Why: farm_patches.csv stores each patch as a bounding box only. Drawn on the map, that box is a median 3.7 times the patch's
own area and covers the land around it, often cropland. This script recovers the patch's own 100 m cells, so the map can
outline only the land that was screened.

Method (the rules of src/process_farm_sites.py, thresholds read from app/data/farm_meta.json; nothing new is assumed):
 1. Targets: every `open` patch that passes app/farms.py screen() with the default FarmParams (what the map website shows).
 2. For each target, the WorldCover 10 m pixels inside its bounding box are read straight from the public bucket the pipeline
    downloaded from (cloud-optimised GeoTIFF: HTTP range requests fetch only the blocks needed, not the 562 MB of tiles).
    Each pixel centre goes to the 100 m Albers equal-area cell that contains it (the pipeline grid has its cell edges on
    multiples of 100 m in that projection, so no grid origin is needed).
 3. A cell is open land under the pipeline rule: shrub + grass + bare >= open_min_share_pct of its valid pixels and
    excluded classes < excluded_max_share_pct. Only cells lying wholly inside the patch's bounding box are considered.
 4. The 8-connected group of those cells whose cell count, eligible hectares, cropland share and bounding box ALL match the
    patch's row in farm_patches.csv is the patch. If no group matches, the patch gets no outline and the map shows a marker
    only, never a box. Cells the pipeline removed for OSM water, the slope cap or the district mask are not re-checked
    here: when one touches a patch, the group comes out larger than the patch, the match fails, and it is counted.

Output:  app/data/farm_outlines.json  {"built", "source", "method", "checks", "outlines": {patch_id: [polygon, ...]}}
         polygon = [ring, ...] (first ring outer, others holes), ring = [[lat, lon], ...] rounded to 5 decimals (about 1 m)
Usage:   python src/farm_outlines.py            (needs internet; about 2-10 minutes)
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import shapely
from pyproj import Transformer
from rasterio.windows import Window
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))
import farms  # noqa: E402
import model  # noqa: E402
from farm_common import CELL_M, CRS_AEA  # noqa: E402
from process_farm_sites import GROUPS, LUT  # noqa: E402  (same class -> group table as the pipeline)

OUT = ROOT / "app" / "data" / "farm_outlines.json"
TILE = "ESA_WorldCover_10m_2021_v200_{}_Map.tif"
GDAL_ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", VSI_CACHE="TRUE",
                GDAL_CACHEMAX=256, GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="3")  # cache in MB
# Tolerances for the match: farm_patches.csv rounds degrees to 5 decimals, hectares to 2 and shares to 1.
TOL_DEG, TOL_HA, TOL_PCT = 1.2e-5, 0.006, 0.051
SHRUB, GRASS, CROP, BARE, EXCL = (GROUPS.index(g) for g in ("shrub", "grass", "crop", "bare", "excluded"))


def tile_names(x0: float, y0: float, x1: float, y1: float) -> list[str]:
    """WorldCover 3x3 degree tiles touching the box, named by their south-west corner (e.g. N18E084)."""
    lat = range(math.floor(y0 / 3) * 3, math.floor(y1 / 3) * 3 + 1, 3)
    lon = range(math.floor(x0 / 3) * 3, math.floor(x1 / 3) * 3 + 1, 3)
    return [f"N{a:02d}E{o:03d}" for a in lat for o in lon]


def read_pixels(src, x0: float, y0: float, x1: float, y1: float):
    """Class groups and pixel-centre lon/lat for the tile's pixels inside the box (empty if none)."""
    T = src.transform
    c0 = max(0, math.floor((x0 - T.c) / T.a))
    c1 = min(src.width, math.ceil((x1 - T.c) / T.a))
    r0 = max(0, math.floor((T.f - y1) / -T.e))
    r1 = min(src.height, math.ceil((T.f - y0) / -T.e))
    if c1 <= c0 or r1 <= r0:
        return None
    win = Window(c0, r0, c1 - c0, r1 - r0)
    g = LUT[src.read(1, window=win)]
    t = src.window_transform(win)
    rr, cc = np.nonzero(g != 255)
    return g[rr, cc], t.c + (cc + 0.5) * t.a, t.f + (rr + 0.5) * t.e  # pixel centres, as in process_farm_sites._count


def rebuild(row, srcs: dict, fwd: Transformer, inv: Transformer, th: dict):
    """(outline polygons or None, diagnostics) for one patch row of farm_patches.csv."""
    m = 0.0005  # read a little beyond the box; cells outside it are dropped below
    parts = []
    for name in tile_names(row.xmin - m, row.ymin - m, row.xmax + m, row.ymax + m):
        px = read_pixels(srcs[name], row.xmin - m, row.ymin - m, row.xmax + m, row.ymax + m)
        if px is not None and len(px[0]):
            parts.append(px)
    if not parts:
        return None, {"reason": "no WorldCover pixels"}
    g = np.concatenate([p[0] for p in parts]).astype(np.int64)
    x, y = fwd.transform(np.concatenate([p[1] for p in parts]), np.concatenate([p[2] for p in parts]))
    kx = np.floor(x / CELL_M).astype(np.int64)        # cell column: edges at multiples of 100 m
    ky = np.floor(-y / CELL_M).astype(np.int64)       # cell row counted downwards, as the pipeline's iy
    kx0, ky0 = int(kx.min()), int(ky.min())
    nx, ny = int(kx.max()) - kx0 + 1, int(ky.max()) - ky0 + 1
    counts = np.bincount(((ky - ky0) * nx + (kx - kx0)) * len(GROUPS) + g,
                         minlength=ny * nx * len(GROUPS)).reshape(ny, nx, len(GROUPS))
    valid = counts.sum(axis=2)
    elig = counts[..., SHRUB] + counts[..., GRASS] + counts[..., BARE]
    excl = counts[..., EXCL]
    # cell corners in lon/lat, to keep only cells wholly inside the patch's bounding box
    jx, jy = np.meshgrid(np.arange(nx + 1) + kx0, np.arange(ny + 1) + ky0)
    clon, clat = inv.transform(jx * CELL_M, -jy * CELL_M)
    lo_min = np.minimum.reduce([clon[:-1, :-1], clon[:-1, 1:], clon[1:, :-1], clon[1:, 1:]])
    lo_max = np.maximum.reduce([clon[:-1, :-1], clon[:-1, 1:], clon[1:, :-1], clon[1:, 1:]])
    la_min = np.minimum.reduce([clat[:-1, :-1], clat[:-1, 1:], clat[1:, :-1], clat[1:, 1:]])
    la_max = np.maximum.reduce([clat[:-1, :-1], clat[:-1, 1:], clat[1:, :-1], clat[1:, 1:]])
    inside = ((lo_min >= row.xmin - TOL_DEG) & (lo_max <= row.xmax + TOL_DEG)
              & (la_min >= row.ymin - TOL_DEG) & (la_max <= row.ymax + TOL_DEG))
    mask = (inside & (valid > 0) & (elig * 100 >= th["open_min_share_pct"] * valid)
            & (excl * 100 < th["excluded_max_share_pct"] * valid))
    lab, n = ndimage.label(mask, structure=np.ones((3, 3), bool))
    best = None
    for k in range(1, n + 1):
        sel = lab == k
        n_cells = int(sel.sum())
        if n_cells != int(row.footprint_ha):
            continue
        area = float((elig[sel] / valid[sel]).sum()) * CELL_M ** 2 / 1e4
        crop = 100 * float(counts[..., CROP][sel].sum()) / float(valid[sel].sum())
        bb = (float(lo_min[sel].min()), float(la_min[sel].min()), float(lo_max[sel].max()), float(la_max[sel].max()))
        ok = (abs(area - row.area_ha) <= TOL_HA and abs(crop - row.share_crop_pct) <= TOL_PCT
              and all(abs(a - b) <= TOL_DEG for a, b in zip(bb, (row.xmin, row.ymin, row.xmax, row.ymax))))
        if ok:
            if best is not None:
                return None, {"reason": "two groups match"}
            best = sel
    if best is None:
        sizes = np.bincount(lab.ravel())[1:]
        return None, {"reason": "no group matches", "largest_group_cells": int(sizes.max()) if len(sizes) else 0}
    iy, ix = np.nonzero(best)
    gx, gy = (ix + kx0) * CELL_M, -(iy + ky0) * CELL_M            # top-left corner of each cell in metres
    cells = shapely.box(gx, gy - CELL_M, gx + CELL_M, gy)
    shape = shapely.simplify(shapely.union_all(cells), 0.01)       # drops only the collinear corners along straight edges
    shape = shapely.transform(shape, lambda c: np.column_stack(inv.transform(c[:, 0], c[:, 1])))
    polys = list(shape.geoms) if shape.geom_type == "MultiPolygon" else [shape]
    ring = lambda r: [[round(la, 5), round(lo, 5)] for lo, la in r.coords]  # noqa: E731  (Leaflet order: lat, lon)
    return [[ring(p.exterior), *(ring(h) for h in p.interiors)] for p in polys], {"cells": int(best.sum())}


def main() -> None:
    t0 = time.time()
    fp, p = farms.FarmParams(), model.Params()
    fd = farms.load_farm_data()
    meta, patches = fd["meta"], fd["patches"]
    th = meta["pipeline_thresholds"]
    wc = meta["sources"]["worldcover"]
    targets = farms.screen(patches, fp, model.load_data()["solar"], p.performance_ratio)
    rows = patches.set_index("patch_id").loc[targets["patch_id"]].reset_index()
    rows = rows.sort_values(["ymin", "xmin"]).reset_index(drop=True)   # neighbours share cached blocks
    print(f"{len(rows)} patches pass the default screening; reading WorldCover from {wc['tiles_url']}", flush=True)
    fwd = Transformer.from_crs("EPSG:4326", CRS_AEA, always_xy=True)
    inv = Transformer.from_crs(CRS_AEA, "EPSG:4326", always_xy=True)
    outlines, failed = {}, {}
    with rasterio.Env(**GDAL_ENV):
        srcs: dict = {}
        needed = sorted({t for r in rows.itertuples() for t in tile_names(r.xmin - 0.001, r.ymin - 0.001, r.xmax + 0.001, r.ymax + 0.001)})
        for name in needed:
            srcs[name] = rasterio.open("/vsicurl/" + wc["tiles_url"] + TILE.format(name))
        for i, r in enumerate(rows.itertuples(), 1):
            geom, diag = rebuild(r, srcs, fwd, inv, th)
            if geom is None:
                failed[str(int(r.patch_id))] = diag
            else:
                outlines[str(int(r.patch_id))] = geom
            if i % 25 == 0 or i == len(rows):
                print(f"  {i}/{len(rows)}: {len(outlines)} outlined, {len(failed)} without outline, {time.time() - t0:.0f}s", flush=True)
        for s in srcs.values():
            s.close()
    out = {
        "built": date.today().isoformat(),
        "built_by": "src/farm_outlines.py",
        "source": {"name": wc["name"], "tiles_url": wc["tiles_url"], "tiles_read": [TILE.format(n) for n in needed],
                   "licence": wc["licence"], "attribution": wc["attribution"], "citation": wc["citation"],
                   "read": "HTTP range requests on the cloud-optimised tiles (only the blocks covering each patch)"},
        "method": ("Cells of the pipeline's 100 m Albers grid inside each patch's bounding box, kept when open land under "
                   "farm_meta.json pipeline_thresholds; the 8-connected group whose cell count, eligible hectares, cropland "
                   "share and bounding box all match farm_patches.csv is the patch. No match: no outline (marker only)."),
        "targets": "open patches passing app/farms.py screen() with default FarmParams",
        "farm_params": fp.as_dict(),
        "checks": {"targets": int(len(rows)), "outlined": len(outlines), "without_outline": len(failed),
                   "tolerances": {"deg": TOL_DEG, "ha": TOL_HA, "pct": TOL_PCT}},
        "without_outline": dict(sorted(failed.items(), key=lambda kv: int(kv[0]))),
        "outlines": dict(sorted(outlines.items(), key=lambda kv: int(kv[0]))),
    }
    OUT.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"{len(outlines)} of {len(rows)} outlined -> {OUT} ({OUT.stat().st_size / 1e3:.0f} kB) in {time.time() - t0:.0f}s")
    if failed:
        reasons = pd.Series([d["reason"] for d in failed.values()]).value_counts()
        print("without outline:", reasons.to_dict())


if __name__ == "__main__":
    main()
