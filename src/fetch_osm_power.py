"""Grid and protected-area context for farm screening, from OpenStreetMap via the Overpass API.  Licence: ODbL v1.0.

Two dated snapshots, each saved raw with a .sha256 file in data/raw/osm_power/:
  osm_power_odisha_<date>.json      power=substation (node/way/relation, centre point + tags) and power=line (ways, full geometry)
  osm_protected_odisha_<date>.json  boundary=protected_area and leisure=nature_reserve (full geometry)
  osm_water_odisha_<date>.json      natural=water and landuse=reservoir (full geometry): rivers mapped bank to bank, reservoirs
                                    at full level, lakes and ponds. Used to keep seasonal riverbeds (sand bars) and reservoir
                                    drawdown zones, which WorldCover shows as bare or grass in the dry season, out of the patches.
Both use the state area ["ISO3166-2"="IN-OD"]["admin_level"="4"], so features wholly outside Odisha are not included.

Flattened outputs (data/processed/farm/):
  osm_substations.csv     one row per substation: lat, lon, kv (highest tagged voltage in kV, empty if untagged), voltage, substation, name, operator
  osm_lines.geojson       power=line ways (LineString) with voltage
  osm_protected.geojson   protected-area polygons (ways and multipolygon/boundary relations) with their tags
  osm_water.geojson       water polygons with natural, water, landuse, intermittent and seasonal tags

IMPORTANT: OSM is volunteer-mapped and incomplete. A patch with no substation nearby in OSM may still be near one,
and a patch outside every OSM protected area may still be protected or legally designated forest.
Usage: python src/fetch_osm_power.py [--refresh]   (reuses the latest saved snapshot unless --refresh or none exists)
"""
from __future__ import annotations

import glob
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).parent))
from farm_common import PROC, RAW, UA, today, update_manifest, write_sha256  # noqa: E402

OUT = RAW / "osm_power"
AREA = 'area["ISO3166-2"="IN-OD"]["admin_level"="4"]->.a;'
QUERIES = {
    "osm_power_odisha": f"""[out:json][timeout:900];
{AREA}
nwr["power"="substation"](area.a)->.s;
way["power"="line"](area.a)->.l;
.s out center tags;
.l out geom tags;""",
    "osm_protected_odisha": f"""[out:json][timeout:900];
{AREA}
(
  nwr["boundary"="protected_area"](area.a);
  nwr["leisure"="nature_reserve"](area.a);
);
out geom;""",  # "out geom" (body verbosity): "out geom tags" would drop the member list of relations, i.e. their outline
    "osm_water_odisha": f"""[out:json][timeout:900];
{AREA}
(
  nwr["natural"="water"](area.a);
  nwr["landuse"="reservoir"](area.a);
);
out geom;""",
}
MAX_LAG_DAYS = 14  # refuse mirrors whose OSM database is older than this
SERVERS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]


def fetch(query: str, path: Path, rounds: int = 4) -> None:
    """Try each server; on failure wait with exponential backoff (Overpass is often overloaded) and go round again."""
    last = None
    for rnd in range(rounds):
        for url in SERVERS:
            try:
                r = requests.post(url, data={"data": query}, headers=UA, timeout=960)
                if r.status_code == 200 and r.text.lstrip().startswith("{"):
                    js = r.json()
                    remark = js.get("remark", "")
                    # an empty answer means the state area lookup failed on that server, not that Odisha has no features;
                    # some mirrors lag months behind, so a database older than MAX_LAG_DAYS is refused too
                    base = js.get("osm3s", {}).get("timestamp_osm_base", "")
                    lag = (date.today() - date.fromisoformat(base[:10])).days if base else 9999
                    if lag > MAX_LAG_DAYS:
                        last = f"{url}: database is {lag} days old ({base})"
                    elif js.get("elements") and "error" not in remark.lower():
                        path.write_text(r.text, encoding="utf-8")
                        print(f"saved {path} from {url}: {len(js['elements'])} elements", flush=True)
                        return
                    else:
                        last = f"{url}: remark {remark[:200]}"
                else:
                    last = f"{url} HTTP {r.status_code}: {r.text[:200]}"
            except requests.RequestException as e:
                last = f"{url}: {e}"
            print("  failed:", last, flush=True)
        wait = 30 * 2 ** rnd
        print(f"  all servers failed (round {rnd + 1}/{rounds}); waiting {wait}s", flush=True)
        time.sleep(wait)
    sys.exit(f"Overpass unavailable: {last}")


def snapshot(stem: str, refresh: bool) -> Path:
    saved = sorted(glob.glob(str(OUT / f"{stem}_????-??-??.json")))
    if refresh or not saved:
        path = OUT / f"{stem}_{today()}.json"
        fetch(QUERIES[stem], path)
        saved = [str(path)]
    path = Path(saved[-1])
    digest = write_sha256(path)
    js = json.loads(path.read_text(encoding="utf-8"))
    update_manifest(OUT, path.name, {"query": QUERIES[stem], "servers": SERVERS, "bytes": path.stat().st_size, "sha256": digest,
                                     "accessed": path.stem[-10:], "osm_base": js.get("osm3s", {}).get("timestamp_osm_base"),
                                     "copyright": js.get("osm3s", {}).get("copyright")})
    print(f"{path.name} sha256 {digest} osm_base {js.get('osm3s', {}).get('timestamp_osm_base')}", flush=True)
    return path


def parse_kv(voltage: str) -> float | None:
    """Highest voltage in kV from an OSM voltage tag. OSM records volts ("220000;132000;33000"); values under 1000 are
    read as kV because some mappers write "33" or "33 kV"."""
    best = None
    for part in re.split(r"[;,/]", voltage or ""):
        m = re.search(r"\d+(?:\.\d+)?", part)
        if not m:
            continue
        v = float(m.group())
        kv = v / 1000 if v >= 1000 and "kv" not in part.lower() else v
        best = kv if best is None else max(best, kv)
    return best


def ring_polygons(ways: list[list[tuple[float, float]]]):
    """Polygons from member ways (outer or inner) by merging line pieces into rings."""
    from shapely.geometry import LineString, MultiLineString
    from shapely.ops import linemerge, polygonize
    lines = [LineString(w) for w in ways if len(w) >= 2]
    if not lines:
        return []
    merged = linemerge(MultiLineString(lines))
    return list(polygonize(merged))


def flatten(power: Path, protected: Path, water_path: Path) -> None:
    import geopandas as gpd
    from shapely.geometry import LineString
    PROC.mkdir(parents=True, exist_ok=True)

    js = json.loads(power.read_text(encoding="utf-8"))
    subs, lines = [], []
    for e in js["elements"]:
        t = e.get("tags", {})
        if t.get("power") == "substation":
            lat = e.get("lat", e.get("center", {}).get("lat"))
            lon = e.get("lon", e.get("center", {}).get("lon"))
            if lat is None:
                continue
            subs.append({"osm_type": e["type"], "osm_id": e["id"], "lat": lat, "lon": lon, "kv": parse_kv(t.get("voltage", "")),
                         "voltage": t.get("voltage", ""), "substation": t.get("substation", ""),
                         "name": t.get("name", ""), "operator": t.get("operator", "")})
        elif t.get("power") == "line" and e["type"] == "way" and len(e.get("geometry", [])) >= 2:
            lines.append({"osm_id": e["id"], "kv": parse_kv(t.get("voltage", "")), "voltage": t.get("voltage", ""),
                          "geometry": LineString([(p["lon"], p["lat"]) for p in e["geometry"]])})
    pd.DataFrame(subs).to_csv(PROC / "osm_substations.csv", index=False)
    gpd.GeoDataFrame(lines, crs=4326).to_file(PROC / "osm_lines.geojson", driver="GeoJSON")
    print(f"substations {len(subs)} (kV tagged: {sum(s['kv'] is not None for s in subs)}), lines {len(lines)}", flush=True)

    prot = osm_polygons(protected, ["name", "boundary", "leisure", "protect_class", "protection_title", "protected_area",
                                     "designation", "operator"], "protected-area")
    prot.to_file(PROC / "osm_protected.geojson", driver="GeoJSON")
    water = osm_polygons(water_path, ["name", "natural", "water", "landuse", "intermittent", "seasonal"], "water")
    water.to_file(PROC / "osm_water.geojson", driver="GeoJSON")


def osm_polygons(path: Path, keep_tags: list[str], label: str):
    """Polygons from an Overpass 'out geom' answer: closed ways, and relations whose outer/inner member ways form rings."""
    import geopandas as gpd
    from shapely import union_all
    from shapely.geometry import Polygon
    js = json.loads(path.read_text(encoding="utf-8"))
    polys, skipped = [], {"node": 0, "open_way": 0, "relation_no_ring": 0}
    for e in js["elements"]:
        t = e.get("tags", {})
        rec = {"osm_type": e["type"], "osm_id": e["id"], **{k: t.get(k, "") for k in keep_tags}}
        if e["type"] == "node":
            skipped["node"] += 1
            continue
        if e["type"] == "way":
            pts = [(p["lon"], p["lat"]) for p in e.get("geometry", [])]
            if len(pts) >= 4 and pts[0] == pts[-1]:
                polys.append({**rec, "geometry": Polygon(pts)})
            else:
                skipped["open_way"] += 1
            continue
        members = [m for m in e.get("members", []) if m.get("type") == "way" and m.get("geometry")]
        outer = [[(p["lon"], p["lat"]) for p in m["geometry"]] for m in members if m.get("role") in ("outer", "")]
        inner = [[(p["lon"], p["lat"]) for p in m["geometry"]] for m in members if m.get("role") == "inner"]
        outers = ring_polygons(outer)
        if not outers:
            skipped["relation_no_ring"] += 1
            continue
        holes = ring_polygons(inner)
        geom = union_all(outers)
        if holes:
            geom = geom.difference(union_all(holes))
        polys.append({**rec, "geometry": geom})
    gdf = gpd.GeoDataFrame(polys, geometry="geometry", crs=4326)
    gdf["geometry"] = gdf.geometry.make_valid()
    print(f"{label} polygons {len(gdf)}; skipped {skipped}", flush=True)
    return gdf


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    refresh = "--refresh" in sys.argv
    power = snapshot("osm_power_odisha", refresh)
    protected = snapshot("osm_protected_odisha", refresh)
    water = snapshot("osm_water_odisha", refresh)
    flatten(power, protected, water)


if __name__ == "__main__":
    main()
