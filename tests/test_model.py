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
