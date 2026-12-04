"""Solar positions: points inside OSM outlines, plant sites, and the hand-correction file (src/solar_positions.py),
plus the review page's checks that must match the Python ones (site/js/review.js)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
import shapely
from shapely.geometry import Point, Polygon, mapping, shape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import solar_positions as sp  # noqa: E402
import validation_report as vr  # noqa: E402

NODE = shutil.which("node")
# An L-shaped plant: the middle of its bounding box (85.005, 20.005) is outside the panels.
L_SHAPE = Polygon([(85.0, 20.0), (85.01, 20.0), (85.01, 20.002), (85.002, 20.002), (85.002, 20.01), (85.0, 20.01)])


def _osm(rows):
    return pd.DataFrame(rows, columns=["osm_type", "osm_id", "lat", "lon", "kind", "power", "location", "output_power", "name"])


def _outline(t, i, g):
    rp = g.representative_point()
    return {(t, i): {"type": "Feature", "geometry": mapping(g),
                     "properties": {"osm_type": t, "osm_id": i, "rep_lat": rp.y, "rep_lon": rp.x, "area_m2": 1.0}}}


def _corr(rows):
    df = pd.DataFrame(rows, columns=sp.CORR_COLUMNS).fillna("")
    return df.astype(str)


def _write(tmp_path, rows):
    p = tmp_path / "c.csv"
    _corr(rows).to_csv(p, index=False)
    return p


GOOD = {"osm_type": "way", "osm_id": "1", "action": "move", "kind": "", "name": "", "lat": "20.001", "lon": "85.001",
        "wkt": "", "checker": "AK", "imagery": "Esri World Imagery", "imagery_date": "unknown", "reason": "beside", "notes": ""}


def test_bbox_centre_of_l_shape_is_outside_and_the_new_point_is_inside():
    c = L_SHAPE.envelope.centroid
    assert not L_SHAPE.contains(c)
    osm = _osm([["way", 1, c.y, c.x, "plant", "plant", "", "", ""]])
    out, feats = sp.apply(osm, _outline("way", 1, L_SHAPE), _corr([]))
    assert out.loc[0, "pos_src"] == "osm_outline"
    assert L_SHAPE.contains(Point(out.loc[0, "lon"], out.loc[0, "lat"]))
    assert len(feats) == 1 and shape(feats[0]["geometry"]).equals(L_SHAPE)


def test_feature_without_outline_keeps_its_point():
    osm = _osm([["way", 2, 20.5, 85.5, "other", "generator", "", "", ""]])
    out, feats = sp.apply(osm, {}, _corr([]))
    assert out.loc[0, "pos_src"] == "osm_bbox_centre" and (out.loc[0, "lat"], out.loc[0, "lon"]) == (20.5, 85.5)
    assert feats == []


def test_corrections_move_hide_add_and_outline():
    sq = Polygon([(85.2, 20.2), (85.201, 20.2), (85.201, 20.201), (85.2, 20.201)])
    osm = _osm([["way", 1, 20.0, 85.0, "plant", "plant", "", "", ""],
                ["way", 2, 20.1, 85.1, "plant", "plant", "", "", ""],
                ["relation", 3, 20.3, 85.3, "plant", "plant", "", "", ""]])
    corr = _corr([GOOD,
                  {**GOOD, "osm_id": "2", "action": "hide", "lat": "", "lon": ""},
                  {**GOOD, "osm_type": "relation", "osm_id": "3", "action": "outline", "lat": "", "lon": "", "wkt": sq.wkt},
                  {**GOOD, "osm_type": "manual", "osm_id": "1", "action": "add", "kind": "plant", "name": "New", "lat": "21.0", "lon": "86.0"}])
    out, feats = sp.apply(osm, {}, corr)
    keys = list(zip(out["osm_type"], out["osm_id"]))
    assert ("way", 2) not in keys                                     # hidden
    moved = out[(out["osm_type"] == "way") & (out["osm_id"] == 1)].iloc[0]
    assert (moved["lat"], moved["lon"], moved["pos_src"]) == (20.001, 85.001, "hand")
    rel = out[out["osm_type"] == "relation"].iloc[0]
    assert sq.contains(Point(rel["lon"], rel["lat"])) and rel["area_m2"] > 0
    add = out[out["osm_type"] == "manual"].iloc[0]
    assert (add["name"], add["kind"], add["pos_src"]) == ("New", "plant", "hand")
    assert [(f["properties"]["osm_type"], f["properties"]["osm_id"]) for f in feats] == [("relation", 3)]


def test_plant_polygons_close_together_are_one_site():
    a = Polygon([(85.0, 20.0), (85.001, 20.0), (85.001, 20.001), (85.0, 20.001)])
    b = shapely.affinity.translate(a, xoff=0.0015)   # about 50 m east of a
    far = shapely.affinity.translate(a, xoff=0.05)   # about 5 km away
    osm = _osm([["way", 1, 0, 0, "plant", "plant", "", "", ""], ["way", 2, 0, 0, "plant", "plant", "", "", ""],
                ["way", 3, 0, 0, "plant", "plant", "", "", ""], ["way", 4, 20.0, 85.0, "rooftop", "generator", "", "", ""]])
    out, _ = sp.apply(osm, {**_outline("way", 1, a), **_outline("way", 2, b), **_outline("way", 3, far)}, _corr([]))
    site = dict(zip(out["osm_id"], out["site_id"]))
    assert site[1] == site[2] != site[3] and pd.isna(site[4])
    assert sorted(out["site_id"].dropna().unique()) == [1, 2]


@pytest.mark.parametrize("change, message", [
    ({"checker": ""}, "checker"), ({"reason": ""}, "reason"), ({"action": "delete"}, "action"),
    ({"lat": "85.001", "lon": "20.001"}, "outside Odisha"), ({"lat": ""}, "required numbers"),
    ({"action": "outline", "wkt": "POLYGON ((1 1, 2 2))"}, "wkt"), ({"osm_type": "manual"}, "only 'add'"),
    ({"action": "add", "kind": "plant"}, "osm_type 'manual'"), ({"osm_id": "x1"}, "whole number"),
])
def test_bad_correction_rows_are_refused(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        sp.read_corrections(_write(tmp_path, [{**GOOD, **change}]))


def test_one_row_per_feature(tmp_path):
    with pytest.raises(ValueError, match="one row per feature"):
        sp.read_corrections(_write(tmp_path, [GOOD, GOOD]))


def test_corrections_are_read_in_a_fixed_order(tmp_path):
    rows = [{**GOOD, "osm_id": "10"}, {**GOOD, "osm_id": "9"}, {**GOOD, "osm_type": "node", "osm_id": "5"}]
    df = sp.read_corrections(_write(tmp_path, rows))
    assert list(zip(df["osm_type"], df["osm_id"])) == [("node", "5"), ("way", "9"), ("way", "10")]


def test_committed_corrections_file_is_valid():
    df = sp.read_corrections()
    assert list(df.columns) == sp.CORR_COLUMNS


def test_shipped_points_lie_inside_their_outlines():
    """app/data/osm_solar.csv: every point that comes from an outline lies inside that outline."""
    osm = pd.read_csv(ROOT / "app" / "data" / "osm_solar.csv")
    geom = json.loads((ROOT / "app" / "data" / "osm_solar_geom.geojson").read_text(encoding="utf-8"))
    shapes = {(f["properties"]["osm_type"], f["properties"]["osm_id"]): shape(f["geometry"]) for f in geom["features"]}
    from_outline = osm[osm["pos_src"] == "osm_outline"]
    assert len(from_outline) > 0
    for r in from_outline.itertuples():
        g = shapes[(r.osm_type, int(r.osm_id))]
        assert g.buffer(1e-6).contains(Point(r.lon, r.lat)), f"{r.osm_type}/{r.osm_id}"
    assert osm["district"].notna().all()


@pytest.mark.skipif(NODE is None, reason="Node.js not installed")
def test_review_page_date_and_imagery_rules_match_python():
    cases = ["unknown", "2024", "2024-03", "2024-03-15", "2024-02-29", "2023-02-29", "2024-13", "2024-31-03", "24-03",
             "2999", "2026-12-04", "", "Mar-24", "2024-3"]
    imagery = ["Esri World Imagery", "Google Street View", "street-view", "Photo Sphere", "Mapillary", "Google Earth Pro"]
    script = (f"import {{ imageryDateOk, GROUND_LEVEL }} from {json.dumps((ROOT / 'site' / 'js' / 'review.js').as_uri())};"
              f"const t = new Date('2026-12-04T12:00:00Z');"
              f"console.log(JSON.stringify([{json.dumps(cases)}.map((s) => imageryDateOk(s, t)), "
              f"{json.dumps(imagery)}.map((s) => GROUND_LEVEL.test(s))]));")
    res = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    js_dates, js_img = json.loads(res.stdout)
    from datetime import date
    assert js_dates == [vr.imagery_date_ok(s, today=date(2026, 12, 4)) for s in cases]
    assert js_img == [bool(vr.GROUND_LEVEL_RE.search(s)) for s in imagery]
