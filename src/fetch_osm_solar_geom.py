"""Outlines of the OSM solar features already in the snapshot. Licence: ODbL v1.0.

fetch_osm_solar.py asks Overpass for `out center`, which gives the middle of each feature's bounding box. For an L-shaped
or multi-part plant that point can fall beside the panels. This script asks for the full geometry of exactly the same
elements (by id, from the saved snapshot), saves the raw answer (dated, with a .sha256 file) to data/raw/osm/, and writes
data/processed/osm_solar_geom.geojson: one polygon or multipolygon per element, with a point that is always inside it
(shapely representative_point) and its area in m2.

Usage: python src/fetch_osm_solar_geom.py [--refresh]   (reuses the latest saved geometry snapshot unless --refresh)
"""
import glob, json, os, sys, time
from datetime import date

import shapely
from pyproj import Transformer
from shapely.geometry import LineString, MultiPolygon, Polygon, mapping
from shapely.ops import polygonize, unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_osm_solar import RAW, SERVERS, UA, sha256  # noqa: E402

import requests  # noqa: E402

OUT = "data/processed/osm_solar_geom.geojson"
# Albers equal-area for India, the same family process_farm_sites.py uses for areas.
TO_M = Transformer.from_crs("EPSG:4326", "+proj=aea +lat_1=12 +lat_2=24 +lat_0=20 +lon_0=84 +datum=WGS84",
                            always_xy=True).transform


def area_m2(g):
    return shapely.transform(g, lambda xy: list(zip(*TO_M(*xy.T)))).area


def source_snapshot():
    saved = sorted(glob.glob(f"{RAW}/osm_solar_odisha_????-??-??.json"))
    if not saved:
        sys.exit("no OSM solar snapshot: run python src/fetch_osm_solar.py first")
    return saved[-1]


def query_for(elements):
    ways = sorted(e["id"] for e in elements if e["type"] == "way")
    rels = sorted(e["id"] for e in elements if e["type"] == "relation")
    nodes = sorted(e["id"] for e in elements if e["type"] == "node")
    parts = []
    if ways:
        parts.append(f"way(id:{','.join(map(str, ways))});")
    if rels:
        parts.append(f"relation(id:{','.join(map(str, rels))});")
    if nodes:
        parts.append(f"node(id:{','.join(map(str, nodes))});")
    return "[out:json][timeout:300];\n(\n  " + "\n  ".join(parts) + "\n);\nout geom;"


def fetch(query, path):
    last = None
    # The main server asks for exponential backoff when it is at capacity; the mirrors get one try each at the end.
    plan = [SERVERS[0]] * 7 + SERVERS[1:]
    for attempt, url in enumerate(plan):
        if attempt:
            time.sleep(min(20 * 2 ** (attempt - 1), 320))
        try:
            r = requests.post(url, data={"data": query}, headers=UA, timeout=330)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                js = r.json()
                if "elements" in js and not js.get("remark", "").lower().startswith("runtime error"):
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(r.text)
                    print(f"saved {path} from {url}: {len(js['elements'])} elements", flush=True)
                    return
            last = f"{url} HTTP {r.status_code}: {r.text[:200]}"
        except requests.RequestException as e:
            last = f"{url}: {e}"
        print("retry:", last, flush=True)
    sys.exit(f"Overpass unavailable: {last}")


def element_geometry(e):
    """Polygon for a closed way, (multi)polygon from the outer rings of a relation minus its inner rings."""
    if e["type"] == "node":
        return None
    if e["type"] == "way":
        pts = [(p["lon"], p["lat"]) for p in e.get("geometry", []) if p]
        if len(pts) >= 4 and pts[0] == pts[-1]:
            g = Polygon(pts)
            return g if g.is_valid else shapely.make_valid(g)
        return None
    outer, inner = [], []
    for m in e.get("members", []):
        if m.get("type") != "way" or not m.get("geometry"):
            continue
        line = LineString([(p["lon"], p["lat"]) for p in m["geometry"] if p])
        (inner if m.get("role") == "inner" else outer).append(line)
    polys = list(polygonize(unary_union(outer))) if outer else []
    if not polys:
        return None
    g = unary_union(polys)
    if inner:
        holes = list(polygonize(unary_union(inner)))
        if holes:
            g = g.difference(unary_union(holes))
    return g if g.is_valid else shapely.make_valid(g)


def polygonal(g):
    """Keep only the polygon parts (make_valid can return a collection with stray lines)."""
    if g is None or g.is_empty:
        return None
    if isinstance(g, (Polygon, MultiPolygon)):
        return g
    parts = [p for p in getattr(g, "geoms", []) if isinstance(p, (Polygon, MultiPolygon))]
    return unary_union(parts) if parts else None


def main():
    src = source_snapshot()
    elements = json.load(open(src, encoding="utf-8"))["elements"]
    saved = sorted(glob.glob(f"{RAW}/osm_solar_geom_odisha_????-??-??.json"))
    if "--refresh" in sys.argv or not saved:
        path = f"{RAW}/osm_solar_geom_odisha_{date.today().isoformat()}.json"
        fetch(query_for(elements), path)
        saved = [path]
    path = saved[-1]
    digest = sha256(path)
    with open(path + ".sha256", "w") as f:
        f.write(f"{digest}  {os.path.basename(path)}\n")
    got = {(e["type"], e["id"]): e for e in json.load(open(path, encoding="utf-8"))["elements"]}
    feats, missing, no_geom = [], [], []
    for e in sorted(elements, key=lambda e: (e["type"], e["id"])):
        g_el = got.get((e["type"], e["id"]))
        if g_el is None:
            missing.append(f"{e['type']}/{e['id']}")
            continue
        g = polygonal(element_geometry(g_el))
        if g is None:
            no_geom.append(f"{e['type']}/{e['id']}")
            continue
        rp = g.representative_point()
        feats.append({"type": "Feature",
                      "properties": {"osm_type": e["type"], "osm_id": e["id"],
                                     "rep_lat": round(rp.y, 6), "rep_lon": round(rp.x, 6),
                                     "area_m2": round(area_m2(g), 1)},
                      "geometry": mapping(shapely.set_precision(g, 1e-6))})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "source": os.path.basename(path), "sha256": digest,
                   "features": feats}, f, separators=(",", ":"))
    print(f"{os.path.basename(path)} sha256 {digest}")
    print(f"{len(feats)} outlines -> {OUT}; {len(missing)} ids no longer in OSM {missing[:10]}; "
          f"{len(no_geom)} without a closed outline {no_geom[:10]}")


if __name__ == "__main__":
    main()
