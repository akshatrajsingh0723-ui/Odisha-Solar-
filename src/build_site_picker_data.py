"""Static data for the Site analysis map picker (app/components/site_picker/).

    python src/build_site_picker_data.py

Writes, next to the picker page (served once per browser, never sent through Streamlit reruns):
  places.json   the 30 district names (first) and the OSM place names inside Odisha, as compact arrays:
                [name, alternative names joined by "|", lat, lon, type, district index]
  odisha.geojson  the state outline (union of the app's simplified district polygons)
Inputs: data/processed/osm_places_odisha.csv (src/fetch_osm_places.py, ODbL) and app/data/districts.geojson (DataMeet, CC BY 4.0).
"""
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import mapping

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "components" / "site_picker"
TYPE = {"city": "city", "town": "town", "suburb": "suburb", "village": "village", "hamlet": "hamlet",
        "neighbourhood": "neighbourhood"}
ORDER = {"city": 0, "town": 1, "suburb": 2, "village": 3, "neighbourhood": 4, "hamlet": 5}


def main() -> None:
    dist = gpd.read_file(ROOT / "app" / "data" / "districts.geojson")
    name_col = "district" if "district" in dist.columns else [c for c in dist.columns if c != "geometry"][0]
    dist = dist[[name_col, "geometry"]].rename(columns={name_col: "district"}).sort_values("district").reset_index(drop=True)
    districts = sorted(dist["district"])
    pts = dist.to_crs(32645).representative_point().to_crs(4326)

    raw = pd.read_csv(ROOT / "data" / "processed" / "osm_places_odisha.csv", dtype=str).fillna("")
    raw = raw[raw["place"].isin(TYPE)]
    g = gpd.GeoDataFrame(raw, geometry=gpd.points_from_xy(raw["lon"].astype(float), raw["lat"].astype(float)), crs=4326)
    g = gpd.sjoin(g, dist, how="inner", predicate="within").drop(columns="index_right")
    g["order"] = g["place"].map(ORDER)
    g = g.sort_values(["order", "name"])

    def alt(r) -> str:
        names = {n for n in (r["name_en"], r["name_or"]) if n and n != r["name"]}
        return "|".join(sorted(names))

    places = [[r["name"], alt(r), round(float(r["lat"]), 4), round(float(r["lon"]), 4), TYPE[r["place"]],
               districts.index(r["district"])] for _, r in g.iterrows()]
    # drop exact duplicates (same name, type and district within ~100 m)
    seen, uniq = set(), []
    for p in places:
        k = (p[0].lower(), p[4], p[5], round(p[2], 3), round(p[3], 3))
        if k not in seen:
            seen.add(k)
            uniq.append(p)
    snap = sorted((ROOT / "data" / "raw" / "osm").glob("osm_places_odisha_????-??-??.json"))[-1]
    meta = json.loads(snap.read_text(encoding="utf-8")).get("osm3s", {})
    out = {
        "districts": [[d, round(pt.y, 4), round(pt.x, 4)] for d, pt in zip(dist["district"], pts)],
        "district_names": districts,
        "places": uniq,
        "source": f"© OpenStreetMap contributors (ODbL 1.0), snapshot {snap.stem[-10:]}, OSM base {meta.get('timestamp_osm_base', '?')}",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "places.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    outline = dist.to_crs(32645).buffer(30).union_all().buffer(-30).simplify(300).buffer(0)
    outline = gpd.GeoSeries([outline], crs=32645).to_crs(4326).iloc[0]
    gj = {"type": "Feature", "properties": {"name": "Odisha"}, "geometry": mapping(outline)}
    txt = json.dumps(gj, separators=(",", ":"))
    import re
    txt = re.sub(r"(-?\d+\.\d{4})\d+", r"\1", txt)
    (OUT / "odisha.geojson").write_text(txt, encoding="utf-8")
    print(f"{len(uniq)} places in {len(districts)} districts -> {OUT / 'places.json'} "
          f"({(OUT / 'places.json').stat().st_size / 1e3:.0f} kB); outline {len(txt) / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
