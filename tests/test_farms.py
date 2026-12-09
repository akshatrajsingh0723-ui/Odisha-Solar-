"""Solar farm screening (device B): data contract, filter logic, capacity formula and a headless run of the farm tab."""
import re
import sys
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import farms  # noqa: E402

APP = str(ROOT / "app" / "streamlit_app.py")


@pytest.fixture(scope="module")
def fd():
    return farms.load_farm_data()


@pytest.fixture(scope="module")
def solar():
    return pd.read_csv(ROOT / "app" / "data" / "solar_resource.csv")


def ids(patches, fp, solar):
    return set(farms.screen(patches, fp, solar, 0.75)["patch_id"])


# ---------------- contract (docs/TEAM_PLAN.md section 3) ----------------
def test_required_columns_in_order(fd):
    cols = list(fd["patches"].columns)
    assert cols[:len(farms.REQUIRED_COLUMNS)] == farms.REQUIRED_COLUMNS


def test_patch_ids_unique_and_districts_valid(fd):
    p = fd["patches"]
    assert len(p) > 0 and p["patch_id"].is_unique
    names = set(pd.read_csv(ROOT / "app" / "data" / "district_areas.csv")["district"])
    assert set(p["district"]) <= names
    assert set(p["land_basis"]) == {"open", "open+crop"}


def test_values_in_range(fd):
    p, meta = fd["patches"], fd["meta"]
    assert p["lat"].between(17.5, 23).all() and p["lon"].between(81, 88).all()
    assert ((p["xmin"] <= p["lon"]) & (p["lon"] <= p["xmax"]) & (p["ymin"] <= p["lat"]) & (p["lat"] <= p["ymax"])).all()
    assert (p["area_ha"] >= meta["pipeline_thresholds"]["min_patch_ha"]).all()
    assert (p["area_ha"] <= p["footprint_ha"] + 0.01).all()  # eligible area never exceeds the cells it sits in
    shares = p[["share_shrub_pct", "share_grass_pct", "share_bare_pct", "share_crop_pct", "share_excluded_pct"]]
    assert shares.ge(0).all().all() and shares.le(100).all().all()
    assert (shares.sum(axis=1) <= 100.5).all()
    # excluded classes (tree, built-up, water, wetland, mangrove) are under the pipeline's cell threshold on average too
    assert (p["share_excluded_pct"] < meta["pipeline_thresholds"]["excluded_max_share_pct"]).all()
    cap = meta["pipeline_thresholds"]["cell_max_slope_pct"]
    assert p["slope_mean_pct"].between(0, cap).all() and p["slope_p90_pct"].between(0, cap).all()
    for c in ["dist_substation_km", "dist_line_km", "dist_solar_plant_km"]:
        assert (p[c] >= 0).all() and (p[c] < 200).all()
    kv = p["substation_kv"].dropna()
    assert kv.between(1, 1200).all()


def test_in_protected_is_stored_as_true_false_and_bad_values_fail(tmp_path):
    raw = pd.read_csv(ROOT / "app" / "data" / "farm_patches.csv")
    assert raw["in_protected"].dtype == bool  # the file itself holds True/False, not something coerced on load
    assert raw["in_protected"].any() and not raw["in_protected"].all()
    bad = raw.head(5).astype({"in_protected": object})
    bad.loc[0, "in_protected"] = "yes"
    bad.to_csv(tmp_path / "farm_patches.csv", index=False)
    (tmp_path / "farm_meta.json").write_text((ROOT / "app" / "data" / "farm_meta.json").read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ValueError):
        farms.load_farm_data(tmp_path)


def test_size_budget_and_counts(fd):
    assert (ROOT / "app" / "data" / "farm_patches.csv").stat().st_size <= 3_000_000
    p, meta = fd["patches"], fd["meta"]
    assert meta["n_patches"] == {b: int((p["land_basis"] == b).sum()) for b in ["open", "open+crop"]}


def test_meta_records_sources_and_hashes(fd):
    meta = fd["meta"]
    for key in ["built", "projection", "cell_m", "pipeline_thresholds", "n_patches", "sources"]:
        assert key in meta
    hexd = re.compile(r"^[0-9a-f]{64}$")
    src = meta["sources"]
    assert src["worldcover"]["tiles"] and all(hexd.match(h) for h in src["worldcover"]["tiles"].values())
    assert src["dem"]["tiles"] and all(hexd.match(h) for h in src["dem"]["tiles"].values())
    for k in ["osm_power", "osm_protected", "osm_water"]:  # every OSM snapshot that shapes or flags patches
        assert hexd.match(src[k]["sha256"]) and "ODbL" in src[k]["licence"] and src[k]["osm_base"].startswith("20")
    assert src["boundaries"]["files"] and all(hexd.match(h) for h in src["boundaries"]["files"].values())
    d = meta["dropped_by_size_budget"]["open"]
    assert d["all_patches"] == d["patches"] + meta["n_patches"]["open"]
    assert "CC BY 4.0" in src["worldcover"]["licence"]
    assert src["dem"]["notice"] and src["dem"]["disclaimer"]
    for e in meta["evidence"]:
        assert e["url"].startswith("http") and hexd.match(e["sha256"]) and e["quotes"]


# ---------------- filters ----------------
@pytest.mark.parametrize("field,loose,tight", [
    ("min_area_ha", 20.0, 100.0),
    ("max_slope_pct", 20.0, 3.0),
    ("max_substation_km", 50.0, 2.0),
    ("exclude_protected", False, True),
    ("min_dist_solar_plant_km", 0.0, 5.0),
])
@pytest.mark.parametrize("basis", ["open", "open+crop"])
def test_every_filter_is_monotonic(fd, solar, field, loose, tight, basis):
    base = replace(farms.FarmParams(), land_basis=basis, min_area_ha=20.0, max_slope_pct=20.0, max_substation_km=50.0,
                   exclude_protected=False, min_dist_solar_plant_km=0.0)
    a = ids(fd["patches"], replace(base, **{field: loose}), solar)
    b = ids(fd["patches"], replace(base, **{field: tight}), solar)
    assert b <= a and len(b) < len(a)


def test_cropland_cap_is_monotonic_and_respected(fd, solar):
    base = replace(farms.FarmParams(), max_slope_pct=20.0, max_substation_km=50.0, exclude_protected=False,
                   min_dist_solar_plant_km=0.0)
    prev = None
    for cap in [50.0, 20.0, 10.0, 5.0, 0.0]:
        s = farms.screen(fd["patches"], replace(base, max_crop_share_pct=cap), solar, 0.75)
        assert (s["share_crop_pct"] <= cap).all()
        cur = set(s["patch_id"])
        assert prev is None or cur <= prev
        prev = cur
    assert len(ids(fd["patches"], replace(base, max_crop_share_pct=5.0), solar)) < len(
        ids(fd["patches"], replace(base, max_crop_share_pct=20.0), solar))


def test_cropland_cap_does_not_apply_to_agrivoltaic_basis(fd, solar):
    base = replace(farms.FarmParams(), land_basis="open+crop")
    assert ids(fd["patches"], replace(base, max_crop_share_pct=0.0), solar) == ids(
        fd["patches"], replace(base, max_crop_share_pct=50.0), solar)


def test_default_candidates_are_not_mostly_farmland(fd, solar):
    s = farms.screen(fd["patches"], farms.FarmParams(), solar, 0.75)
    assert len(s) > 0 and (s["share_crop_pct"] <= farms.FarmParams().max_crop_share_pct).all()


def test_filter_sweeps_never_grow(fd, solar):
    p = fd["patches"]
    prev = None
    for m in [20, 30, 50, 100, 200]:
        cur = ids(p, farms.FarmParams(min_area_ha=m, max_substation_km=50), solar)
        assert prev is None or cur <= prev
        prev = cur
    prev = None
    for s in [20, 10, 5, 3, 1]:
        cur = ids(p, farms.FarmParams(max_slope_pct=s, max_substation_km=50), solar)
        assert prev is None or cur <= prev
        prev = cur


def test_screen_respects_each_rule(fd, solar):
    fp = farms.FarmParams(min_area_ha=30, max_slope_pct=6, max_substation_km=8, exclude_protected=True,
                          min_dist_solar_plant_km=1.0, land_basis="open+crop")
    s = farms.screen(fd["patches"], fp, solar, 0.75)
    assert len(s) > 0
    assert (s["land_basis"] == "open+crop").all() and (s["area_ha"] >= 30).all() and (s["slope_p90_pct"] <= 6).all()
    assert (s["dist_substation_km"] <= 8).all() and (~s["in_protected"]).all() and (s["dist_solar_plant_km"] >= 1).all()


# ---------------- capacity and generation ----------------
@pytest.mark.parametrize("ha_per_mw", [1.0, 1.62, 2.5])
def test_capacity_is_area_over_ha_per_mw(fd, solar, ha_per_mw):
    s = farms.screen(fd["patches"], farms.FarmParams(ha_per_mw=ha_per_mw), solar, 0.75)
    assert len(s) > 0
    assert (s["capacity_mw"] - s["area_ha"] / ha_per_mw).abs().max() < 1e-9


def test_generation_uses_model_formula(fd, solar):
    pr = 0.8
    s = farms.screen(fd["patches"], farms.FarmParams(), solar, pr)
    ghi = s["district"].map(solar.set_index("district")["ghi_kwh_m2_day"])
    assert ghi.notna().all()
    assert (s["generation_gwh"] - s["capacity_mw"] * ghi * 365 * pr / 1000).abs().max() < 1e-9


def test_ha_per_mw_changes_mw_not_patches(fd, solar):
    a = farms.screen(fd["patches"], farms.FarmParams(ha_per_mw=1.62), solar, 0.75)
    b = farms.screen(fd["patches"], farms.FarmParams(ha_per_mw=3.24), solar, 0.75)
    assert set(a["patch_id"]) == set(b["patch_id"])
    assert b["capacity_mw"].sum() == pytest.approx(a["capacity_mw"].sum() / 2)


def test_screen_with_no_survivors_returns_empty_numeric_frame(fd, solar):
    s = farms.screen(fd["patches"], farms.FarmParams(min_area_ha=1e9), solar, 0.75)
    assert len(s) == 0
    assert s["capacity_mw"].dtype == float and s["generation_gwh"].dtype == float
    assert farms.district_totals(s, solar["district"].tolist())["capacity_mw"].sum() == 0


def test_screen_does_not_mutate_input_and_rejects_unknown_basis(fd, solar):
    before = fd["patches"].copy()
    farms.screen(fd["patches"], farms.FarmParams(), solar, 0.75)
    pd.testing.assert_frame_equal(before, fd["patches"])
    with pytest.raises(ValueError):
        farms.screen(fd["patches"], farms.FarmParams(land_basis="forest"), solar, 0.75)


def test_farm_params_fields_and_district_totals(fd, solar):
    assert set(farms.FarmParams().as_dict()) == {"min_area_ha", "max_slope_pct", "max_substation_km", "land_basis",
                                                 "max_crop_share_pct", "exclude_protected", "min_dist_solar_plant_km",
                                                 "ha_per_mw"}
    s = farms.screen(fd["patches"], farms.FarmParams(max_substation_km=50), solar, 0.75)
    order = solar["district"].tolist()
    t = farms.district_totals(s, order)
    assert t["district"].tolist() == order
    assert t["capacity_mw"].sum() == pytest.approx(s["capacity_mw"].sum())


def test_download_carries_licence_notices_and_stilt_label(fd, solar):
    import tab_farms
    s = farms.screen(fd["patches"], farms.FarmParams(land_basis="open+crop"), solar, 0.75)
    raw = tab_farms._csv_with_notice(s, fd["meta"], "open+crop").decode()
    head = "".join(line for line in raw.splitlines(keepends=True) if line.startswith("#"))
    for needed in ["agrivoltaic (stilt", "Open Database License", "© OpenStreetMap contributors", "ESA WorldCover",
                   "Copernicus WorldDEM", "do not incur any liability", "Fifth Schedule", "never add it to rooftop"]:
        assert needed in head, needed
    import io
    back = pd.read_csv(io.StringIO(raw), comment="#")
    assert len(back) == len(s) and list(back.columns[:len(farms.REQUIRED_COLUMNS)]) == farms.REQUIRED_COLUMNS
    plain = tab_farms._csv_with_notice(s.head(3), fd["meta"], "open").decode()
    assert "stilt" not in plain.split("Land basis:")[1].splitlines()[0]


# ---------------- headless app ----------------
def _metric(at, label):
    return next(m.value for m in at.metric if m.label == label)


ROOFTOP_METRICS = ["Upper-bound technical potential", "Rooftop potential", "Technical potential"]


def test_app_farm_tab_and_controls():
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception, at.exception
    assert any(t.label == "Solar farm screening" for t in at.tabs)
    rooftop0 = {k: _metric(at, k) for k in ROOFTOP_METRICS}
    mw0 = _metric(at, "Indicative capacity")
    assert mw0 != "0 MW"  # the default filters leave candidates, so the next check is meaningful
    at.slider(key="farm_ha_per_mw").set_value(3.0).run()
    assert not at.exception, at.exception
    assert _metric(at, "Indicative capacity") != mw0
    mw1 = _metric(at, "Indicative capacity")
    at.slider(key="farm_max_crop").set_value(30.0).run()  # looser cropland cap: more patches pass
    assert not at.exception, at.exception
    assert _metric(at, "Indicative capacity") != mw1
    # hard rule: farm MW is a separate metric, so no farm control may move a rooftop number
    at.radio(key="farm_basis").set_value("open+crop").run()
    at.slider(key="farm_max_sub").set_value(50.0).run()
    assert {k: _metric(at, k) for k in ROOFTOP_METRICS} == rooftop0
    assert any("agrivoltaic (stilt) only" in i.value.lower() for i in at.info)
    at.radio(key="farm_basis").set_value("open+crop").run()
    assert not at.exception, at.exception
    at.slider(key="farm_max_sub").set_value(30.0).run()
    at.slider(key="farm_max_slope").set_value(10.0).run()
    at.slider(key="farm_min_area").set_value(50.0).run()
    at.slider(key="farm_min_plant").set_value(2.0).run()
    at.checkbox(key="farm_excl_protected").uncheck().run()
    assert not at.exception, at.exception
    at.selectbox(key="farm_district").set_value("Koraput").run()
    assert not at.exception, at.exception
    at.selectbox(key="farm_district").set_value("Khordha").run()
    at.slider(key="farm_max_sub").set_value(1.0).run()  # very strict: may leave no patch; the tab must still render
    at.slider(key="farm_max_slope").set_value(1.0).run()
    assert not at.exception, at.exception
