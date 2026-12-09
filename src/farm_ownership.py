"""Land ownership EVIDENCE for the solar farm candidate sites, from OpenStreetMap tags only.  Licence: ODbL v1.0.

There is no open land-ownership map of Odisha: Bhulekh (the state's land records) is a plot-by-plot lookup. So this script
never infers ownership from land cover or anything else. A site is marked only where OSM mappers tagged an area:
  ownership=private                                   -> "private"
  ownership=public|national|state|municipal|county|government -> "public" (government or public body)
  access=private on an area (landuse/leisure/amenity/man_made) with no ownership tag -> "private" (no public access, the
                                                          usual OSM tagging of private property; shown with its tag)
Everywhere else the site is "not known": check the plots on Bhulekh. Private land stays a candidate; it is only labelled.

Steps
 1. One dated Overpass snapshot (state area ["ISO3166-2"="IN-OD"]): data/raw/osm/osm_ownership_odisha_<date>.json + .sha256,
    reused unless --refresh (same servers, backoff and stale-mirror check as src/fetch_osm_power.py).
 2. Each candidate site's exact outline (app/data/farm_outlines.json) is overlaid on those areas in the equal-area grid
    projection; the share of the site under each class is recorded. A site without an exact outline is tested at its
    centre point only (recorded as basis "centre").
Output: app/data/farm_ownership.csv  patch_id, basis, private_pct, public_pct, evidence  (+ osm_base and sha256 in
        app/data/farm_ownership_meta.json)
Usage:  python src/farm_ownership.py [--refresh]
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import pandas as pd
import shapely
from pyproj import Transformer
from shapely.geometry import Point, Polygon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from farm_common import CRS_AEA, RAW, today, update_manifest, write_sha256  # noqa: E402
from fetch_osm_power import AREA, SERVERS, fetch, osm_polygons  # noqa: E402

OUT_RAW = RAW / "osm"
STEM = "osm_ownership_odisha"
QUERY = f"""[out:json][timeout:900];
{AREA}
(
  way["ownership"](area.a);
  relation["ownership"](area.a);
  way["access"="private"]["landuse"](area.a);
  relation["access"="private"]["landuse"](area.a);
  way["access"="private"]["leisure"](area.a);
  way["access"="private"]["amenity"](area.a);
  way["access"="private"]["man_made"](area.a);
);
out geom;"""
PUBLIC = {"public", "national", "state", "municipal", "county", "government"}
APP_DATA = ROOT / "app" / "data"
OUT_CSV = APP_DATA / "farm_ownership.csv"
OUT_META = APP_DATA / "farm_ownership_meta.json"


def snapshot(refresh: bool) -> Path:
    saved = sorted(glob.glob(str(OUT_RAW / f"{STEM}_????-??-??.json")))
    if refresh or not saved:
        OUT_RAW.mkdir(parents=True, exist_ok=True)
        path = OUT_RAW / f"{STEM}_{today()}.json"
        fetch(QUERY, path)
        saved = [str(path)]
    path = Path(saved[-1])
    digest = write_sha256(path)
    js = json.loads(path.read_text(encoding="utf-8"))
    update_manifest(OUT_RAW, path.name, {"query": QUERY, "servers": SERVERS, "bytes": path.stat().st_size, "sha256": digest,
                                         "accessed": path.stem[-10:], "osm_base": js.get("osm3s", {}).get("timestamp_osm_base"),
                                         "copyright": js.get("osm3s", {}).get("copyright")})
    return path


def classify(tags: dict) -> str | None:
    own = str(tags.get("ownership", "")).strip().lower()
    if own == "private":
        return "private"
    if own in PUBLIC:
        return "public"
    if not own and tags.get("access") == "private":
        return "private"
    return None  # other ownership values (e.g. religious, community) are not ownership classes we label


def evidence_tag(tags: dict) -> str:
    return f"ownership={tags['ownership']}" if tags.get("ownership") else "access=private"


def main() -> None:
    raw = snapshot("--refresh" in sys.argv)
    js = json.loads(raw.read_text(encoding="utf-8"))
    gdf = osm_polygons(raw, ["name", "ownership", "access", "landuse", "leisure", "amenity", "man_made", "operator"], "ownership")
    gdf["cls"] = [classify(r) for r in gdf.to_dict("records")]
    gdf = gdf[gdf["cls"].notna()].reset_index(drop=True)
    aea = gdf.to_crs(CRS_AEA)
    tree = shapely.STRtree(aea.geometry.values)
    fwd = Transformer.from_crs("EPSG:4326", CRS_AEA, always_xy=True)
    outl = json.loads((APP_DATA / "farm_outlines.json").read_text(encoding="utf-8"))
    patches = pd.read_csv(APP_DATA / "farm_patches.csv").set_index("patch_id")
    targets = sorted(int(k) for k in [*outl["outlines"], *outl["without_outline"]])
    rows = []
    for pid in targets:
        if str(pid) in outl["outlines"]:
            polys = [Polygon([fwd.transform(lo, la) for la, lo in rings[0]],
                             [[fwd.transform(lo, la) for la, lo in h] for h in rings[1:]]) for rings in outl["outlines"][str(pid)]]
            site, basis = shapely.union_all(polys), "outline"
        else:
            r = patches.loc[pid]
            site, basis = Point(fwd.transform(r.lon, r.lat)), "centre"
        share = {"private": 0.0, "public": 0.0}
        ev = []
        for j in tree.query(site, predicate="intersects"):
            g, rec = aea.geometry.iloc[j], gdf.iloc[j]
            pct = 100.0 if basis == "centre" else 100 * site.intersection(g).area / site.area
            if pct <= 0:
                continue
            share[rec["cls"]] = min(100.0, share[rec["cls"]] + pct)
            ev.append(f"{rec['osm_type']}/{rec['osm_id']} {evidence_tag(rec)}" + (f" ({rec['name']})" if rec["name"] else ""))
        rows.append({"patch_id": pid, "basis": basis, "private_pct": round(share["private"], 1),
                     "public_pct": round(share["public"], 1), "evidence": "; ".join(sorted(set(ev)))})
    df = pd.DataFrame(rows)
    df.to_csv(OUT_CSV, index=False, lineterminator="\n")  # same bytes on every OS
    meta = {"built_by": "src/farm_ownership.py", "snapshot": raw.name, "sha256": write_sha256(raw),
            "osm_base": js.get("osm3s", {}).get("timestamp_osm_base"), "licence": "ODbL v1.0, © OpenStreetMap contributors",
            "query": QUERY, "classes": {"private": "ownership=private, or access=private on an area without an ownership tag",
                                        "public": f"ownership in {sorted(PUBLIC)}"},
            "osm_areas_used": {"private": int((gdf["cls"] == "private").sum()), "public": int((gdf["cls"] == "public").sum())},
            "sites": int(len(df)), "sites_private": int((df["private_pct"] > 0).sum()),
            "sites_public": int((df["public_pct"] > 0).sum()),
            "caveat": "OSM ownership tags are sparse: 'not known' is the normal case and does not mean unowned or government."}
    OUT_META.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: meta[k] for k in ("snapshot", "osm_base", "osm_areas_used", "sites", "sites_private", "sites_public")}))


if __name__ == "__main__":
    main()
