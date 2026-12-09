"""The map website (site/) against the app's tested Python.

1. site/data/ is up to date: rebuilding it with src/build_site.py gives byte-identical files.
2. The browser analysis (site/js/analysis.js, run in Node) gives the same numbers as app/site_analysis.analyse_area
   for many random points and radii, with the default assumptions.
3. The extra aggregates written only for the website (home-size roof area per cell, solar near cities) are consistent.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))
import build_site  # noqa: E402
import farms  # noqa: E402
import model  # noqa: E402
import site_analysis as sa  # noqa: E402

SITE_DATA = ROOT / "site" / "data"
NODE = shutil.which("node")


@pytest.fixture(scope="module")
def data():
    return model.load_data()


def test_site_data_is_fresh(tmp_path):
    build_site.build(tmp_path)
    built = sorted(f.name for f in tmp_path.iterdir())
    assert built == sorted(f.name for f in SITE_DATA.iterdir()), "site/data has extra or missing files"
    stale = [n for n in built if (tmp_path / n).read_bytes() != (SITE_DATA / n).read_bytes()]
    assert not stale, f"site/data is stale, run python src/build_site.py: {stale}"


def test_home_area_is_part_of_roof_area(data):
    p = model.Params()
    cells = model.rooftop_cells(data, p).merge(build_site.home_area_per_cell(data, p), on=["cell_id", "district"], how="left")
    cells["home_area_m2"] = cells["home_area_m2"].fillna(0)
    assert (cells["home_area_m2"] <= cells["roof_area_m2"] + 1e-6).all()
    assert ((cells["home_roofs"] > 0) == (cells["home_area_m2"] > 0)).all()
    # every home-size roof is under home_max_m2, so the average home roof must be too
    # (grid areas are stored rounded to whole m2, so a 199.6 m2 roof is kept as 200)
    h = cells[cells["home_roofs"] > 0]
    assert (h["home_area_m2"] / h["home_roofs"] <= p.home_max_m2 + 0.5).all()
    assert (h["home_area_m2"] / h["home_roofs"] >= p.min_area_m2 - 0.5).all()


def test_city_solar_counts(data):
    places = json.loads((SITE_DATA / "places.json").read_text(encoding="utf-8"))
    rows = build_site.cities(places, data["osm_solar"])
    assert rows and all(r[4] in build_site.CITY_KINDS for r in rows)
    osm = data["osm_solar"]
    for name, _alt, lat, lon, _k, _d, n_gen, n_plant in rows[:40]:
        d = sa.haversine_km(lat, lon, osm["lat"], osm["lon"])
        near = osm[d <= build_site.CITY_RADIUS_KM]
        assert n_gen == int((near["kind"] != "plant").sum()) and n_plant == int((near["kind"] == "plant").sum()), name


def _points(data, n=24, seed=7):
    rng = np.random.default_rng(seed)
    pts = [(20.2961, 85.8245, 5.0), (20.4625, 85.8830, 10.0), (19.3149, 84.7941, 3.0), (21.4934, 86.9335, 25.0),
           (19.18, 83.40, 12.0), (22.10, 84.05, 0.5), (18.20, 82.10, 7.5), (20.0, 80.0, 5.0)]  # last one is outside Odisha
    while len(pts) < n:
        lat, lon = rng.uniform(17.8, 22.6), rng.uniform(81.4, 87.5)
        if sa.locate_district(data["geojson"], lat, lon):
            pts.append((round(float(lat), 5), round(float(lon), 5), round(float(rng.uniform(0.5, 25)), 1)))
    return pts


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_browser_analysis_matches_python(data, tmp_path):
    p, fp = model.Params(), farms.FarmParams()
    fd = farms.load_farm_data()
    fa = fd["patches"][fd["patches"]["land_basis"] == fp.land_basis]
    fs = farms.screen(fd["patches"], fp, data["solar"], p.performance_ratio)
    pts = _points(data)
    f = tmp_path / "pts.json"
    f.write_text(json.dumps(pts))
    js = json.loads(subprocess.run([NODE, str(ROOT / "tests" / "site_parity.mjs"), str(f)], check=True,
                                   capture_output=True, text=True, timeout=120).stdout)
    assert len(js) == len(pts)
    close = lambda a, b: abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))  # noqa: E731
    for (lat, lon, r), j in zip(pts, js):
        py = sa.analyse_area(data, p, lat, lon, r, fa, fs, fd["substations"])
        where = f"({lat}, {lon}, r={r})"
        assert j["ok"] == py["ok"], where
        if not py["ok"]:
            continue
        assert j["district"] == py["district"], where
        assert j["districts_in_circle"] == py["districts_in_circle"], where
        assert j["n_cells"] == len(py["cells"]), where
        for k in ("candidates", "home", "larger"):
            assert j["roofs"][k] == py["roofs"][k], (where, k)
        for k in ("roof_area_m2", "potential_mw", "potential_gwh"):
            assert close(j["roofs"][k], py["roofs"][k]), (where, k, j["roofs"][k], py["roofs"][k])
        assert close(j["yield"], py["yield_kwh_per_kwp"]), where
        assert j["big"] == len(py["big"]) and j["big_free"] == int((~py["big"]["known_solar_osm"]).sum()), where
        assert close(j["big_kwp"], float(py["big"]["system_kwp"].sum())), where
        assert j["osm"] == len(py["osm"]), where
        for k in ("patches_any", "patches"):
            assert j["farm"][k] == py["farm"][k], (where, k)
        for k in ("area_any_ha", "area_ha", "mw", "gwh"):
            assert abs(j["farm"][k] - py["farm"][k]) <= 1e-6 * max(1.0, py["farm"][k]), (where, k, j["farm"][k], py["farm"][k])
        assert abs(j["substation_km"] - py["substation"]["dist_km"]) < 1e-3, where
        # the typical home system shown on the website, from the same cells
        cells = py["cells"].merge(build_site.home_area_per_cell(data, p), on=["cell_id", "district"], how="left")
        home_m2, home_n = float(cells["home_area_m2"].fillna(0).sum()), int(cells["home_roofs"].sum())
        if home_n:
            kw = home_m2 / home_n * p.usable_fraction / p.m2_per_kwp
            assert close(j["home"]["system_kw"], kw), where
            assert close(j["home"]["kwh_year"], kw * py["yield_kwh_per_kwp"]), where
        else:
            assert j["home"]["system_kw"] is None, where


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_browser_district_view_matches_districts_json():
    """Double-clicking a district shows all its rooftop and farm potential (site/js/analysis.js analyseDistrict). Its totals
    must equal the district's row in site/data/districts.json, which Python wrote (counts exactly; MW, GWh and ha up to the
    rounding of districts.json)."""
    js = json.loads(subprocess.run([NODE, str(ROOT / "tests" / "site_district.mjs")], check=True,
                                   capture_output=True, text=True, timeout=120).stdout)
    assert js.pop("__bad")["ok"] is False
    dd = json.loads((ROOT / "site" / "data" / "districts.json").read_text(encoding="utf-8"))
    assert set(js) == set(dd) and len(js) == 30
    listed = model.big_roofs(model.load_data(), model.Params())
    for name, d in dd.items():
        j = js[name]
        for k in ("candidates", "farm_patches", "farm_patches_all", "osm_panels", "osm_plants"):
            assert j[k] == d[k], (name, k, j[k], d[k])
        for k in ("potential_mw", "potential_gwh", "farm_mw", "farm_gwh"):
            assert abs(j[k] - d[k]) <= 0.05 + 1e-9, (name, k, j[k], d[k])
        assert abs(j["farm_ha"] - d["farm_ha"]) <= 0.5 + 1e-9, (name, j["farm_ha"], d["farm_ha"])
        b = listed[listed["district"] == name]
        assert j["big"] == len(b) and j["big_free"] == int((~b["known_solar_osm"]).sum()), name


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_browser_custom_solar_area(tmp_path):
    """The custom solar area tool: areas of drawn shapes (spherical) agree with pyproj's WGS84 geodesic area to 0.5 %,
    crossing and overlapping shapes are caught, and land -> MW -> kWh uses the farm screening's own assumptions."""
    from pyproj import Geod
    rect = [[20.30, 85.80], [20.30, 85.81], [20.31, 85.81], [20.31, 85.80]]            # ~1.04 km x 1.11 km, Khordha
    small = [[21.5000, 84.0000], [21.5000, 84.0005], [21.5004, 84.0005], [21.5004, 84.0000]]  # ~52 m x 44 m
    free = [[19.80, 83.90], [19.80, 83.93], [19.82, 83.95], [19.84, 83.92], [19.83, 83.89]]   # pentagon
    bowtie = [[20.0, 85.0], [20.01, 85.01], [20.0, 85.01], [20.01, 85.0]]               # edges cross
    beside = [[20.30, 85.811], [20.30, 85.82], [20.31, 85.82], [20.31, 85.811]]         # next to rect, no shared land
    across = [[20.305, 85.805], [20.305, 85.815], [20.315, 85.815], [20.315, 85.805]]   # overlaps rect
    inside = [[20.302, 85.802], [20.302, 85.803], [20.303, 85.803], [20.303, 85.802]]   # fully inside rect
    rings = [rect, small, free, bowtie, beside, across, inside]
    f = tmp_path / "cases.json"
    f.write_text(json.dumps({"rings": rings, "pairs": [[0, 4], [0, 5], [0, 6], [6, 0], [1, 2]], "district": "Khordha"}))
    js = json.loads(subprocess.run([NODE, str(ROOT / "tests" / "site_custom_area.mjs"), str(f)], check=True,
                                   capture_output=True, text=True, timeout=120).stdout)
    geod = Geod(ellps="WGS84")
    for r, a in zip([rect, small, free], js["areas"][:3]):
        exact = abs(geod.polygon_area_perimeter([p[1] for p in r], [p[0] for p in r])[0])
        assert abs(a - exact) / exact < 0.005, (r[0], a, exact)
    assert js["selfx"] == [False, False, False, True, False, False, False]
    assert js["overlaps"] == [False, True, True, True, False]
    s, P = js["solar"], model.Params()
    fp = farms.FarmParams()
    ghi = float(model.load_data()["solar"].set_index("district").loc["Khordha", "ghi_kwh_m2_day"])
    assert s["ok"] and abs(s["mw"] - 10 / fp.ha_per_mw) < 1e-12                         # 100,000 m2 = 10 ha
    assert abs(s["kwh_year"] - s["kwp"] * ghi * 365 * P.performance_ratio) < 1e-6
    m = js["module"]
    assert s["modules"] == int(s["kwp"] * 1000 // m["wp"]) and abs(s["panel_m2"] - s["modules"] * m["length_m"] * m["width_m"]) < 1e-6
    assert js["outside"]["ok"] is False
