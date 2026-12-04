"""Site analysis (app/site_analysis.py) and the map picker's static data (app/components/site_picker/)."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import model  # noqa: E402
import site_analysis as sa  # noqa: E402

PICKER = ROOT / "app" / "components" / "site_picker"
HAS_FARMS = (ROOT / "app" / "farms.py").exists()


@pytest.fixture(scope="module")
def data():
    return model.load_data()


@pytest.fixture(scope="module")
def farm():
    if not HAS_FARMS:
        pytest.skip("farm layer not installed")
    import farms
    fd = farms.load_farm_data()
    fp = farms.FarmParams()
    return fd, fp


@pytest.mark.parametrize("lat,lon,district", [(20.2961, 85.8245, "Khordha"), (20.4625, 85.8830, "Cuttack"),
                                              (18.8135, 82.7123, "Koraput"), (21.4934, 86.9135, "Baleshwar")])
def test_locate_district(data, lat, lon, district):
    assert sa.locate_district(data["geojson"], lat, lon) == district


@pytest.mark.parametrize("lat,lon", [(19.5, 86.5), (22.57, 88.36), (17.0, 80.0), (0.0, 0.0)])
def test_points_outside_odisha_are_refused(data, lat, lon):
    a = sa.analyse_area(data, model.Params(), lat, lon, 5)
    assert not a["ok"] and "outside Odisha" in a["reason"]


@pytest.mark.parametrize("r", [0.1, 30, float("nan")])
def test_bad_radius_or_coordinates_are_refused(data, r):
    assert not sa.analyse_area(data, model.Params(), 20.3, 85.8, r)["ok"]
    assert not sa.analyse_area(data, model.Params(), 95, 85.8, 5)["ok"]


def test_cells_in_circle_are_the_cells_whose_centre_is_inside():
    gm = {"grid_deg": 0.01, "lon0": 81.0, "lat0": 17.5}
    lat, lon, r = 20.3, 85.8, 3.0
    ids = sa.cells_in_circle(gm, lat, lon, r)
    clon, clat = model.cell_bounds(ids, gm)
    assert (sa.haversine_km(lat, lon, clat + 0.005, clon + 0.005) <= r + 1e-9).all()
    # brute force over a wider box finds no other cell
    ix, iy = np.meshgrid(np.arange(450, 510), np.arange(260, 310))
    allid = (iy * 1000 + ix).ravel()
    alon, alat = model.cell_bounds(allid, gm)
    inside = allid[sa.haversine_km(lat, lon, alat + 0.005, alon + 0.005) <= r]
    assert set(inside) == set(ids)
    assert abs(len(ids) * (0.01 * 111.32) ** 2 * np.cos(np.radians(lat)) - np.pi * r * r) / (np.pi * r * r) < 0.1


def test_circle_with_no_roofs_does_not_crash(data):
    """Regression: an empty circle once crashed in model.rooftop_cells (string dtype times a float)."""
    gm, p = data["meta"]["rooftop_grid"], model.Params()
    kept = set(model.rooftop_cells(data, p)["cell_id"])
    for lat in np.arange(18.0, 22.5, 0.037):
        for lon in np.arange(81.5, 87.4, 0.041):
            ids = sa.cells_in_circle(gm, lat, lon, 0.5)
            if not kept.intersection(ids.tolist()) and sa.locate_district(data["geojson"], lat, lon):
                a = sa.analyse_area(data, p, lat, lon, 0.5)
                assert a["ok"] and a["roofs"]["candidates"] == 0 and a["roofs"]["potential_mw"] == 0
                return
    pytest.fail("no empty circle found to test")


def test_roof_totals_equal_grid_sums(data):
    p = model.Params()
    lat, lon, r = 20.2961, 85.8245, 4.0
    a = sa.analyse_area(data, p, lat, lon, r)
    ids = sa.cells_in_circle(data["meta"]["rooftop_grid"], lat, lon, r)
    g = model._grid_filter(data["grid"][data["grid"]["cell_id"].isin(ids)], p)
    assert a["roofs"]["candidates"] == int(g["count"].sum())
    assert a["roofs"]["home"] == int(g.loc[g["home"], "count"].sum())
    assert a["roofs"]["home"] + a["roofs"]["larger"] == a["roofs"]["candidates"]
    assert a["roofs"]["potential_mw"] == pytest.approx(g["area_m2"].sum() * p.usable_fraction / p.m2_per_kwp / 1000)


def test_results_never_shrink_as_the_radius_grows(data):
    p = model.Params()
    prev = None
    for r in (1, 2.5, 5, 10, 20):
        a = sa.analyse_area(data, p, 20.95, 85.23, r)
        cur = (a["roofs"]["candidates"], len(a["big"]), len(a["osm"]))
        if prev:
            assert all(c >= q for c, q in zip(cur, prev))
        prev = cur


def test_big_roofs_and_osm_are_inside_the_circle(data):
    a = sa.analyse_area(data, model.Params(), 20.2961, 85.8245, 6)
    assert (a["big"]["dist_km"] <= 6).all() and (a["osm"]["dist_km"] <= 6).all()
    assert len(a["big"]) > 0


def test_farm_numbers_match_the_screen_and_stay_separate(data, farm):
    import farms
    fd, fp = farm
    p = model.Params()
    fall = fd["patches"][fd["patches"]["land_basis"] == fp.land_basis]
    fs = farms.screen(fd["patches"], fp, data["solar"], p.performance_ratio)
    lat, lon, r = 20.95, 85.23, 10
    a = sa.analyse_area(data, p, lat, lon, r, fall, fs, fd["substations"])
    near = fs[sa.haversine_km(lat, lon, fs["lat"], fs["lon"]) <= r]
    assert a["farm"]["patches"] == len(near) and a["farm"]["mw"] == pytest.approx(near["capacity_mw"].sum())
    assert a["farm"]["patches"] <= a["farm"]["patches_any"]
    assert 0 <= a["substation"]["dist_km"] < 50
    # rooftop and farm MW are never summed into one figure
    rooftop_mw, farm_mw = a["roofs"]["potential_mw"], a["farm"]["mw"]
    total = f"{rooftop_mw + farm_mw:,.0f} MW"
    assert not any(total in text for _, text in a["verdict"])


def test_picker_static_files():
    pj = json.loads((PICKER / "places.json").read_text(encoding="utf-8"))
    assert len(pj["districts"]) == 30 and len(pj["district_names"]) == 30
    assert len(pj["places"]) > 10_000
    lat = np.array([p[2] for p in pj["places"]]); lon = np.array([p[3] for p in pj["places"]])
    assert lat.min() > 17.5 and lat.max() < 22.8 and lon.min() > 81.2 and lon.max() < 87.6
    assert all(0 <= p[5] < 30 for p in pj["places"])
    assert "OpenStreetMap" in pj["source"] and "ODbL" in pj["source"]
    gj = json.loads((PICKER / "odisha.geojson").read_text(encoding="utf-8"))
    assert gj["geometry"]["type"] in ("Polygon", "MultiPolygon")
    for name in ("index.html", "vendor/leaflet.js", "vendor/leaflet.css", "vendor/LEAFLET-LICENSE.txt"):
        assert (PICKER / name).exists(), name


def test_district_points_in_place_list_are_in_their_district(data):
    pj = json.loads((PICKER / "places.json").read_text(encoding="utf-8"))
    for name, lat, lon in pj["districts"]:
        assert sa.locate_district(data["geojson"], lat, lon) == name
