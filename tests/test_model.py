import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import model  # noqa: E402


@pytest.fixture(scope="module")
def data():
    return model.load_data()


@pytest.fixture(scope="module")
def base(data):
    return model.compute(data, model.Params())


def test_thirty_districts_all_sources_join(base):
    df, _ = base
    assert len(df) == 30 and df["district"].is_unique
    assert df[["installs", "ghi_kwh_m2_day", "candidates"]].notna().all().all()


def test_totals_match_sources(data, base):
    df, s = base
    assert s["installs"] == data["meta"]["tracker"]["installs"]
    assert s["applications"] == data["meta"]["tracker"]["applications"]
    assert s["all_footprints"] == data["meta"]["buildings"]["buildings_in_odisha"]


def test_official_basis_scales_to_official_total(data):
    _, s = model.compute(data, model.Params(adoption_basis="official"))
    assert s["installs"] == pytest.approx(data["meta"]["official_state"]["installs"])


def test_potential_monotonic_in_assumptions(data, base):
    _, s0 = base
    _, more_usable = model.compute(data, replace(model.Params(), usable_fraction=0.5))
    _, stricter = model.compute(data, replace(model.Params(), min_area_m2=100))
    _, denser = model.compute(data, replace(model.Params(), m2_per_kwp=8.0))
    assert more_usable["potential_mw"] > s0["potential_mw"]
    assert stricter["potential_mw"] < s0["potential_mw"]
    assert denser["potential_mw"] > s0["potential_mw"]


def test_filters(data):
    loose = model.candidate_buildings(data["bins"], model.Params(min_area_m2=0, min_confidence=0.65))
    assert loose["candidates"].sum() == loose["all_footprints"].sum()
    strict = model.candidate_buildings(data["bins"], model.Params(min_area_m2=100, min_confidence=0.9))
    assert (strict["candidates"] <= strict["all_footprints"]).all()


def test_scores_and_tiers(base):
    df, _ = base
    assert df["priority_score"].between(0, 100).all()
    assert df["priority_tier"].value_counts().to_dict() == {"High": 10, "Medium": 10, "Low": 10}
    assert df["recommendations"].map(len).min() >= 1


def test_zero_weights_do_not_crash(data):
    df, _ = model.compute(data, model.Params(w_gap=0, w_low_penetration=0, w_low_conversion=0, w_untapped=0))
    assert df["priority_score"].notna().all()


def test_priority_is_not_just_district_size(base):
    _, s = base
    assert s["top10_overlap_with_naive"] <= 6
    assert abs(s["spearman_score_vs_buildings"]) < 0.5


def test_reconciliation_rates_are_plausible(data):
    r = model.reconciliation(data)
    assert 0.5 < r["rate_ratio"] < 2.0


# ---------------- Rooftop site finder ----------------
@pytest.mark.parametrize("min_area,min_conf", [(40, 0.70), (100, 0.90), (20, 0.65)])
def test_grid_matches_district_bins(data, min_area, min_conf):
    """The ~1 km grid and the district bins come from the same footprints and the same point-in-district rule,
    so per-district candidate counts must agree exactly for any filter."""
    p = model.Params(min_area_m2=min_area, min_confidence=min_conf)
    cells = model.rooftop_cells(data, p)
    by_d = cells.groupby("district")[["candidates", "roof_area_m2"]].sum()
    ref = model.candidate_buildings(data["bins"], p).set_index("district")
    assert (by_d["candidates"] == ref.loc[by_d.index, "candidates"]).all()
    assert set(by_d.index) == set(ref.index)
    assert by_d["roof_area_m2"].to_numpy() == pytest.approx(ref.loc[by_d.index, "roof_area_m2"].to_numpy(), rel=1e-4)


def test_home_split_and_potential(data):
    cells = model.rooftop_cells(data, model.Params(), "Khordha")
    assert (cells["home_roofs"] + cells["larger_roofs"] == cells["candidates"]).all()
    smaller = model.rooftop_cells(data, model.Params(home_max_m2=100), "Khordha")
    assert smaller["home_roofs"].sum() < cells["home_roofs"].sum()
    p = model.Params()
    assert cells["potential_kwp"].sum() == pytest.approx(cells["roof_area_m2"].sum() * p.usable_fraction / p.m2_per_kwp)
    # District rooftop potential equals the district model's potential (same filters, same formula).
    df, _ = model.compute(data, p)
    mw = df.set_index("district").loc["Khordha", "potential_mw"]
    assert cells["potential_kwp"].sum() / 1000 == pytest.approx(mw, rel=1e-4)


def test_cells_geojson_one_square_per_cell(data):
    cells = model.rooftop_cells(data, model.Params(), "Puri")
    gj = model.cells_geojson(cells, data["meta"]["rooftop_grid"])
    ids = [f["id"] for f in gj["features"]]
    assert len(ids) == len(set(ids)) == len(cells)
    ring = gj["features"][0]["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1] and len(ring) == 5
    # cell centres fall inside their squares
    x0, y0 = model.cell_bounds(cells["cell_id"], data["meta"]["rooftop_grid"])
    assert ((cells["lon"] > x0) & (cells["lat"] > y0)).all()


def test_known_solar_matches_inside_buffer_only():
    import pandas as pd
    roofs = pd.DataFrame({"lat": [20.0, 20.0], "xmin": [85.0, 85.1], "xmax": [85.0005, 85.1005],
                          "ymin": [20.0, 20.0], "ymax": [20.0005, 20.0005]})
    osm = pd.DataFrame({"lon": [85.0002], "lat": [20.0002]})            # inside roof 0
    assert model.known_solar(roofs, osm, 0).tolist() == [True, False]
    near = pd.DataFrame({"lon": [85.1005 + 10 / 111320], "lat": [20.0002]})  # about 10 m east of roof 1
    assert model.known_solar(roofs, near, 5).tolist() == [False, False]
    assert model.known_solar(roofs, near, 15).tolist() == [False, True]
    assert model.known_solar(roofs, osm.iloc[:0], 15).tolist() == [False, False]


def test_big_roofs_respect_filters(data):
    p = model.Params(big_roof_min_m2=1000, min_confidence=0.8)
    b = model.big_roofs(data, p)
    assert (b["area_in_meters"] >= 1000).all()
    assert (b["confidence"].isna() | (b["confidence"] >= 0.8)).all()
    assert b.groupby("district")["rank_in_district"].min().eq(1).all()
    assert b["system_kwp"].to_numpy() == pytest.approx((b["area_in_meters"] * p.usable_fraction / p.m2_per_kwp).to_numpy())
    assert b.groupby("district").size().max() <= data["meta"]["rooftop_grid"]["top_n"]
