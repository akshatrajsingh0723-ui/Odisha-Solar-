"""Validation contract (device C, docs/TEAM_PLAN.md section 4):
the samples reproduce from seed 2026, the label files follow the template, and app/data/validation_summary.json
matches the labelled CSVs. Also checks the Wilson interval and that the Methods tab renders with and without the
optional files."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))
import model  # noqa: E402
import sample_validation as sv  # noqa: E402
import validation_report as vr  # noqa: E402
from validation_common import (FARM_COLUMNS, FARM_CSV, FARM_ID_COLUMNS, FARM_LABELS, FARM_SOURCE, FARM_TARGET,  # noqa: E402
                               N_PATCHES, N_ROOFS, ROOF_COLUMNS, ROOF_CSV, ROOF_ID_COLUMNS, ROOF_LABELS, ROOF_TARGET,
                               SUMMARY_JSON, read_sample)


# numpy.random.RandomState(2026).choice(1000, size=5, replace=False), recorded with NumPy 2.5.5 on 2026-12-04.
PINNED_FIRST_FIVE_OF_1000 = [246, 132, 597, 134, 237]


@pytest.fixture(scope="module")
def data():
    return model.load_data()


# ---------------- Samples ----------------
def test_draw_is_seeded_frozen_and_without_replacement():
    a = sv.draw_indices(1000, 50)
    assert (a == sv.draw_indices(1000, 50)).all()
    assert len(set(a.tolist())) == 50 and a.min() >= 0 and a.max() < 1000
    assert not (sv.draw_indices(1000, 50, seed=2027) == a).all()
    # RandomState's stream is frozen across NumPy versions; pinning a few values makes any break loud.
    assert sv.draw_indices(1000, 5).tolist() == PINNED_FIRST_FIVE_OF_1000
    with pytest.raises(ValueError):
        sv.draw_indices(10, 11)


def test_roof_template_layout():
    df = read_sample(ROOF_CSV)
    assert list(df.columns) == ROOF_COLUMNS
    assert len(df) == N_ROOFS
    assert df["sample_id"].tolist() == [f"R{i:02d}" for i in range(1, N_ROOFS + 1)]


def test_roof_sample_reproduces_from_seed(data):
    assert sv.matches_on_disk(sv.roof_template(data), ROOF_CSV, ROOF_ID_COLUMNS), (
        "docs/validation/roof_sample.csv is not the seed-2026 draw from the current app/data/big_roofs.csv; "
        "run python src/sample_validation.py check")


def test_sampled_roofs_are_on_the_default_large_roof_list(data):
    pop = sv.roof_population(data)
    s = read_sample(ROOF_CSV)
    s[["lat", "lon", "area_in_meters"]] = s[["lat", "lon", "area_in_meters"]].astype(float)
    m = s.merge(pop, on=["district", "lat", "lon", "area_in_meters"], how="left", indicator=True)
    assert (m["_merge"] == "both").all()
    assert len(m) == N_ROOFS and s[["district", "lat", "lon"]].drop_duplicates().shape[0] == N_ROOFS
    assert (m["area_in_meters"] >= model.Params().big_roof_min_m2).all()


def test_farm_sample_layout_and_reproduction():
    if not FARM_CSV.exists():
        pytest.skip("no farm sample yet (device B's interim farm_patches.csv not received)")
    df = read_sample(FARM_CSV)
    assert list(df.columns) == FARM_COLUMNS
    assert len(df) == N_PATCHES and df["patch_id"].is_unique
    assert df["sample_id"].tolist() == [f"F{i:02d}" for i in range(1, N_PATCHES + 1)]
    if not FARM_SOURCE.exists():
        pytest.skip("data/processed/farm_patches_for_sampling.csv never travels, so the draw is re-checked on device C only")
    assert sv.matches_on_disk(sv.farm_template(), FARM_CSV, FARM_ID_COLUMNS)


def test_template_never_overwrites_labels(tmp_path, monkeypatch):
    t = pd.DataFrame({c: [""] for c in ROOF_COLUMNS}).assign(sample_id="R01", district="Puri", lat="1", lon="2",
                                                              area_in_meters="600")
    path = tmp_path / "roof_sample.csv"
    monkeypatch.setattr(sv, "ROOT", tmp_path)
    assert sv.write_template(t, path, ROOF_ID_COLUMNS, sv.ROOF_FILLED) is True
    assert sv.write_template(t, path, ROOF_ID_COLUMNS, sv.ROOF_FILLED) is False      # same draw: untouched
    labelled = t.assign(label_is_building="yes")
    path.write_text(labelled.to_csv(index=False), encoding="utf-8")
    other = t.assign(district="Khordha")
    with pytest.raises(SystemExit):
        sv.write_template(other, path, ROOF_ID_COLUMNS, sv.ROOF_FILLED)
    assert read_sample(path)["label_is_building"].tolist() == ["yes"]


# ---------------- Labels and summary ----------------
def test_labels_use_allowed_values():
    problems = vr.check_rows(read_sample(ROOF_CSV), ROOF_LABELS, ROOF_TARGET, "roof_sample.csv")
    if FARM_CSV.exists():
        problems += vr.check_rows(read_sample(FARM_CSV), FARM_LABELS, FARM_TARGET, "farm_sample.csv")
    assert not problems, "\n".join(problems)


def test_summary_matches_labelled_csvs():
    assert SUMMARY_JSON.exists(), "run python src/validation_report.py"
    on_disk = json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))
    fresh = json.loads(json.dumps(vr.build_summary(previous=on_disk)))
    assert fresh == on_disk, ("app/data/validation_summary.json does not match the labels, big_roofs.csv or the OSM data. "
                              "Device C regenerates it (python src/validation_report.py); device A: ask device C.")
    for layer in ("roofs", "farms"):
        if layer in on_disk:
            s = on_disk[layer]
            for key in ("n", "n_yes", "precision", "wilson_95", "label_counts", "checked_on"):
                assert key in s
            assert 0 <= s["n_yes"] <= s["n"] <= s["n_drawn"]


def _row(**kw):
    base = {c: "" for c in ROOF_COLUMNS}
    base.update(sample_id="R01", imagery="Esri World Imagery", imagery_date="2024-03", checker="AB")
    base.update(kw)
    return base


def test_check_rows_flags_problems():
    ok = pd.DataFrame([_row(label_is_building="yes", label_roof_type="rcc_flat", label_panels_visible="no")])
    assert vr.check_rows(ok, ROOF_LABELS, ROOF_TARGET, "t") == []
    bad = pd.DataFrame([
        _row(sample_id="R02", label_is_building="maybe", label_roof_type="rcc_flat", label_panels_visible="no"),
        _row(sample_id="R03", label_is_building="yes", label_roof_type="", label_panels_visible="no"),
        _row(sample_id="R04", label_is_building="yes", label_roof_type="tile", label_panels_visible="no", imagery=""),
        _row(sample_id="R05", label_is_building="no", label_roof_type="unclear", label_panels_visible="no",
             imagery_date="March 2024"),
        _row(sample_id="R06", label_roof_type="tile"),
    ])
    found = vr.check_rows(bad, ROOF_LABELS, ROOF_TARGET, "t")
    for sid in ("R02", "R03", "R04", "R05", "R06"):
        assert any(f" {sid}:" in p for p in found), (sid, found)


def _labelled(sid, **kw):
    return _row(sample_id=sid, label_is_building="yes", label_roof_type="rcc_flat", label_panels_visible="no", **kw)


def test_rows_must_be_labelled_in_draw_order():
    gap = pd.DataFrame([_labelled("R01"), _row(sample_id="R02"), _labelled("R03")])
    found = vr.check_rows(gap, ROOF_LABELS, ROOF_TARGET, "t")
    assert len(found) == 1 and " R03:" in found[0] and "R02" in found[0]
    prefix = pd.DataFrame([_labelled("R01"), _labelled("R02"), _row(sample_id="R03")])
    assert vr.check_rows(prefix, ROOF_LABELS, ROOF_TARGET, "t") == []


@pytest.mark.parametrize("value,ok", [("2024", True), ("2024-03", True), ("2024-02-29", True), ("unknown", True),
                                      ("2024-13", False), ("2024-02-31", False), ("2024-31-03", False), ("2023-02-29", False),
                                      ("2999-01", False), ("Mar-24", False), ("15-03-2024", False), ("", False)])
def test_imagery_dates_must_exist_and_be_past(value, ok):
    assert vr.imagery_date_ok(value) is ok


def test_sorted_file_is_rejected():
    df = pd.DataFrame([_labelled("R02"), _row(sample_id="R01")])
    found = vr.check_rows(df, ROOF_LABELS, ROOF_TARGET, "t")
    assert len(found) == 1 and "sample_id order" in found[0]


@pytest.mark.parametrize("imagery,bad", [("Google Street View", True), ("Google StreetView", True), ("Mapillary", True),
                                         ("Google Maps Photo Sphere", True), ("Esri World Imagery (OpenStreetMap iD)", False),
                                         ("Mapbox Satellite Streets", False), ("Google Earth Pro", False)])
def test_ground_level_imagery_is_rejected(imagery, bad):
    df = pd.DataFrame([_labelled("R01", imagery=imagery)])
    assert bool(vr.check_rows(df, ROOF_LABELS, ROOF_TARGET, "t")) is bad


def test_non_utf8_csv_gives_a_clear_error(tmp_path):
    t = pd.DataFrame([_labelled("R01", notes="flat roof 600 m²")])
    path = tmp_path / "roof_sample.csv"
    path.write_bytes(t.to_csv(index=False).encode("cp1252"))
    with pytest.raises(ValueError, match="UTF-8"):
        read_sample(path)


def _label_first(df: pd.DataFrame, k: int) -> pd.DataFrame:
    df = df.copy()
    for i in range(k):
        df.loc[i, ["label_is_building", "label_roof_type", "label_panels_visible", "imagery", "imagery_date", "checker"]] = [
            "yes" if i % 3 else "no", "rcc_flat" if i % 3 else "unclear", "yes" if i == 1 else "no",
            "Esri World Imagery", "2024-03", "AB"]
    return df


def test_checked_on_is_kept_until_the_labels_change(tmp_path, monkeypatch):
    """Re-running the report (for example after an OSM refresh) must not re-date labels made earlier."""
    roofs = tmp_path / "roof_sample.csv"
    base = read_sample(ROOF_CSV).assign(**{c: "" for c in sv.ROOF_FILLED})   # independent of any real labels
    _label_first(base, 3).to_csv(roofs, index=False)
    monkeypatch.setattr(vr, "ROOF_CSV", roofs)
    monkeypatch.setattr(vr, "FARM_CSV", tmp_path / "no_farm_sample.csv")
    s1 = vr.build_summary(checked_on="2026-12-05")
    r = s1["roofs"]
    assert (r["status"], r["n"], r["n_yes"], r["checked_on"]) == ("in_progress", 3, 2, "2026-12-05")
    assert r["panels_on_unmapped_roofs"]["n"] + r["panels_on_unmapped_roofs"]["mapped_buildings_in_sample"] == 2
    assert vr.build_summary(checked_on="2026-12-09", previous=s1)["roofs"]["checked_on"] == "2026-12-05"
    _label_first(base, 4).to_csv(roofs, index=False)
    assert vr.build_summary(checked_on="2026-12-09", previous=s1)["roofs"]["checked_on"] == "2026-12-09"
    assert "farms" not in s1


def test_pitch_marks_interim_results(tmp_path, monkeypatch):
    import validation_common
    sys.path.insert(0, str(ROOT / "pitch"))
    import pitch_numbers as pn
    s = {"roofs": {"status": "in_progress", "n_drawn": 50, "n": 10, "n_yes": 9, "precision": 0.9, "wilson_95": [0.6, 0.98],
                   "checked_on": "2026-12-05", "population_size": 8727,
                   "panels_on_unmapped_roofs": {"n": 9, "n_yes": 2, "share": 2 / 9, "wilson_95": [0.06, 0.55]}}}
    path = tmp_path / "validation_summary.json"
    path.write_text(json.dumps(s), encoding="utf-8")
    monkeypatch.setattr(validation_common, "SUMMARY_JSON", path)
    R = pn.Registry()
    pn._validation(R)
    assert "interim: 10 of 50" in R.items["val_roofs"]["shown"] and "interim" in R.items["val_osm"]["shown"]
    assert "so far" in R.items["val_samples"]["shown"]
    assert R.items["halfwidth_txt"]["value"] == pytest.approx((0.55 - 0.06) / 2)


def test_pitch_says_not_started(tmp_path, monkeypatch):
    import validation_common
    sys.path.insert(0, str(ROOT / "pitch"))
    import pitch_numbers as pn
    path = tmp_path / "validation_summary.json"
    path.write_text(json.dumps({"roofs": {"status": "not_started", "n_drawn": 50, "n": 0, "population_size": 8727}}),
                    encoding="utf-8")
    monkeypatch.setattr(validation_common, "SUMMARY_JSON", path)
    R = pn.Registry()
    pn._validation(R)
    for k in ("val_samples", "val_roofs"):
        assert "not started" in R.items[k]["shown"] and "in progress" not in R.items[k]["shown"]
    assert "interim build of the farm layer" in R.items["val_samples"]["shown"]


def test_farm_sample_is_in_the_shipped_farm_layer():
    """The farm sample comes from an interim build; on the integrated app every sampled patch must still be in the layer."""
    layer = ROOT / "app" / "data" / "farm_patches.csv"
    if not (FARM_CSV.exists() and layer.exists()):
        pytest.skip("needs both docs/validation/farm_sample.csv and app/data/farm_patches.csv (integrated app)")
    missing = sv.patches_in_layer(read_sample(FARM_CSV), pd.read_csv(layer))
    assert not missing, (f"sampled patches {missing} are not in app/data/farm_patches.csv: the farm layer changed since the "
                         "interim build the sample was drawn from. Device C must re-draw and re-label, or report the "
                         "farm result as interim-build only.")


def test_patches_in_layer_matching():
    sample = pd.DataFrame({"sample_id": ["F01", "F02", "F03"], "district": ["Puri", "Puri", "Ganjam"],
                           "lat": ["19.80001", "19.9", "19.3"], "lon": ["85.80001", "85.9", "84.8"], "area_ha": ["12.5", "8", "5"]})
    layer = pd.DataFrame({"district": ["Puri", "Puri", "Ganjam"], "lat": [19.800012, 19.9, 19.3], "lon": [85.800008, 85.9, 84.8],
                          "area_ha": [12.505, 9.0, 5.0], "land_basis": ["open", "open", "open+crop"]})
    assert sv.patches_in_layer(sample, layer) == ["F02", "F03"]


def test_pitch_template_has_no_typed_numbers():
    """Every figure on the slides must come from a placeholder filled from the app (see pitch/NUMBERS.md)."""
    sys.path.insert(0, str(ROOT / "pitch"))
    import pitch_numbers as pn
    slides = pn.render(pn.build())          # exits on an unknown/malformed placeholder or a typed digit
    assert "{{" not in slides and "}}" not in slides


def test_summarise_counts_unsure_as_not_correct():
    df = pd.DataFrame([
        _row(sample_id="R01", label_is_building="yes", label_roof_type="rcc_flat", label_panels_visible="yes"),
        _row(sample_id="R02", label_is_building="no", label_roof_type="unclear", label_panels_visible="no"),
        _row(sample_id="R03", label_is_building="unsure", label_roof_type="unclear", label_panels_visible="unclear",
             imagery_date="unknown"),
        _row(sample_id="R04"),
    ])
    s = vr.summarise_layer(df, ROOF_LABELS, ROOF_TARGET)
    assert (s["n_drawn"], s["n"], s["n_yes"], s["status"]) == (4, 3, 1, "in_progress")
    assert s["precision"] == pytest.approx(1 / 3)
    assert s["wilson_95"] == pytest.approx(list(vr.wilson(1, 3)))
    assert s["label_counts"]["label_is_building"] == {"yes": 1, "no": 1, "unsure": 1}
    assert s["imagery_dates"] == ["2024-03", "2024-03"] and s["imagery_date_unknown"] == 1
    empty = vr.summarise_layer(df.assign(label_is_building=""), ROOF_LABELS, ROOF_TARGET)
    assert empty["status"] == "not_started" and empty["precision"] is None and empty["wilson_95"] == [None, None]


@pytest.mark.parametrize("k,n", [(0, 10), (1, 30), (17, 30), (25, 50), (45, 50), (50, 50)])
def test_wilson_bounds_solve_the_score_equation(k, n):
    """The Wilson bounds are the roots of (p - k/n)^2 = z^2 p (1 - p) / n; check against numpy's polynomial solver."""
    z2, ph = vr.Z95 ** 2, k / n
    roots = np.sort(np.roots([1 + z2 / n, -(2 * ph + z2 / n), ph * ph]).real)
    lo, hi = vr.wilson(k, n)
    assert [lo, hi] == pytest.approx(roots.tolist(), abs=1e-12)
    rlo, rhi = vr.wilson(n - k, n)
    assert lo == pytest.approx(1 - rhi) and hi == pytest.approx(1 - rlo)


def test_wilson_edge_cases():
    assert vr.wilson(0, 0) == (None, None)
    lo, hi = vr.wilson(0, 10)
    assert lo == 0 and hi == pytest.approx(vr.Z95 ** 2 / (10 + vr.Z95 ** 2))


# ---------------- Methods tab ----------------
def _methods_script(app_dir, summary_path, farm_meta_path, farm_params):
    import sys
    from pathlib import Path

    sys.path.insert(0, app_dir)
    import model
    import tab_methods

    tab_methods.VALIDATION_SUMMARY = Path(summary_path)
    tab_methods.FARM_META = Path(farm_meta_path)
    data = model.load_data()
    p = model.Params()
    df, summary = model.compute(data, p)
    tab_methods.render(data, df, summary, model.reconciliation(data), p.as_dict(), farm_params)


def _run_methods(summary_path, farm_meta_path, farm_params=None):
    at = AppTest.from_function(_methods_script, default_timeout=60,
                               args=(str(ROOT / "app"), str(summary_path), str(farm_meta_path), farm_params)).run()
    assert not at.exception, at.exception
    parts = list(at.markdown) + list(at.info) + list(at.warning) + list(at.caption)
    return " ".join(str(getattr(e, "value", "")) for e in parts)


FAKE_SUMMARY = {
    "roofs": {"n_drawn": 50, "n": 50, "n_yes": 46, "precision": 0.92, "wilson_95": [0.81, 0.97], "checked_on": "2026-12-07",
              "checkers": 2, "imagery_sources": {"Esri World Imagery": 50}, "imagery_dates": ["2023-01", "2025-02"],
              "population_size": 8000,
              "label_counts": {"label_is_building": {"yes": 46, "no": 3, "unsure": 1},
                               "label_roof_type": {"rcc_flat": 30, "metal_sheet": 16, "tile": 0, "thatch": 0, "unclear": 4},
                               "label_panels_visible": {"yes": 5, "no": 44, "unclear": 1}},
              "panels_on_unmapped_roofs": {"n": 46, "n_yes": 5, "share": 5 / 46, "wilson_95": [0.05, 0.23]}},
    "farms": {"n_drawn": 30, "n": 30, "n_yes": 21, "precision": 0.7, "wilson_95": [0.52, 0.83], "checked_on": "2026-12-09",
              "checkers": 1, "imagery_sources": {"Esri World Imagery": 30}, "imagery_dates": ["2024-01", "2024-12"],
              "label_counts": {}},
}
FAKE_FARM_META = {"built": "2026-12-07", "projection": "EPSG:32645", "cell_m": 100,
                  "pipeline_thresholds": {"min_open_share": 0.5}, "n_patches": {"open": 1200, "open+crop": 5000},
                  "sources": {"worldcover": {"url": "https://example.org/worldcover", "licence": "CC BY 4.0"}}}


def test_methods_tab_with_real_files_and_no_farm_tab():
    text = _run_methods(SUMMARY_JSON, ROOT / "app" / "data" / "does_not_exist.json")
    assert "Rooftop site finder" in text and "Validation" in text
    assert "Solar farm screening (Solar farm screening tab)" not in text


def test_methods_tab_without_optional_files(tmp_path):
    text = _run_methods(tmp_path / "missing.json", tmp_path / "missing_farm.json", {"ha_per_mw": 1.62})
    assert "not available yet" in text
    assert "Solar farm screening" in text and "screening candidates, not sites" in text


def test_methods_tab_with_results_and_farm_layer(tmp_path):
    s, f = tmp_path / "validation_summary.json", tmp_path / "farm_meta.json"
    s.write_text(json.dumps(FAKE_SUMMARY), encoding="utf-8")
    f.write_text(json.dumps(FAKE_FARM_META), encoding="utf-8")
    text = _run_methods(s, f, {"min_area_ha": 5, "ha_per_mw": 1.62, "land_basis": "open"})
    assert "46 of 50" in text and "81-97%" in text and "5 of 46" in text
    assert "21 of 30" in text and "EPSG:32645" in text and "ha_per_mw = 1.62" in text
    no_farm = _run_methods(s, f, None)
    assert "21 of 30" not in no_farm


@pytest.mark.parametrize("content", [json.dumps({"roofs": {"n": 3}}), json.dumps({"roofs": None}), json.dumps({"roofs": []}),
                                     json.dumps({"roofs": {**FAKE_SUMMARY["roofs"], "precision": "0.92"}}),
                                     json.dumps({"roofs": {**FAKE_SUMMARY["roofs"], "label_counts": None}}),
                                     json.dumps({"seed": 2026}), "{not json", "[1, 2]"])
def test_methods_tab_survives_a_malformed_summary(tmp_path, content):
    s = tmp_path / "validation_summary.json"
    s.write_text(content, encoding="utf-8")
    text = _run_methods(s, tmp_path / "missing.json")
    # The rest of the tab, including the licence attribution, must still render.
    assert "Known limitations" in text and "Sources" in text and "VIDA (ODbL)" in text
    if content in ("{not json", "[1, 2]", json.dumps({"seed": 2026}), json.dumps({"roofs": None}), json.dumps({"roofs": []})):
        assert "could not be read" in text and "is missing" not in text


def test_methods_tab_not_started_says_so(tmp_path):
    s = tmp_path / "validation_summary.json"
    s.write_text(json.dumps({"roofs": {"status": "not_started", "n_drawn": 50, "n": 0, "population_size": 8727}}), encoding="utf-8")
    text = _run_methods(s, tmp_path / "missing.json")
    assert "has not started" in text and "validation of the large-roof list is not done yet" in text
    assert "Labels were made" not in text and "| Validation labels |" not in text


def test_methods_tab_marks_interim_results(tmp_path):
    summ = json.loads(json.dumps(FAKE_SUMMARY))
    summ["roofs"].update(status="in_progress", n=20, n_yes=18)
    s = tmp_path / "validation_summary.json"
    s.write_text(json.dumps(summ), encoding="utf-8")
    text = _run_methods(s, tmp_path / "missing.json", {"ha_per_mw": 1.62})
    assert "Interim result (20 of 50" in text
    assert "large-roof list only" not in text and "'open' solar farm patches" in text
    assert "device " not in text.lower(), "team vocabulary ('device B') must not reach the public app"


def test_methods_tab_farm_sample_not_started(tmp_path):
    summ = json.loads(json.dumps(FAKE_SUMMARY))
    summ["farms"].update(status="not_started", n=0, n_yes=0, precision=None, wilson_95=[None, None])
    s = tmp_path / "validation_summary.json"
    s.write_text(json.dumps(summ), encoding="utf-8")
    text = _run_methods(s, tmp_path / "missing.json", {"ha_per_mw": 1.62})
    assert "large-roof list only" in text and "'open' solar farm patches (not" not in text
    assert "Labelling has not started" in text and "will be judged from imagery" in text and "was judged" not in text


@pytest.mark.parametrize("extra,farm", [({"label_counts": "x"}, None), ({"panels_on_unmapped_roofs": {"n": 3}}, None),
                                        ({}, {"n": 5})])
def test_methods_tab_renders_nothing_half_done(tmp_path, extra, farm):
    summ = {"roofs": {**FAKE_SUMMARY["roofs"], **extra}}
    if farm is not None:
        summ["farms"] = farm
    s = tmp_path / "validation_summary.json"
    s.write_text(json.dumps(summ), encoding="utf-8")
    text = _run_methods(s, tmp_path / "missing.json", {"ha_per_mw": 1.62} if farm else None)
    assert "unexpected layout" in text and "46 of 50" not in text
    assert "Known limitations" in text and "VIDA (ODbL)" in text


def test_methods_tab_notes_undated_imagery(tmp_path):
    s = tmp_path / "validation_summary.json"
    summ = json.loads(json.dumps(FAKE_SUMMARY))
    summ["roofs"]["imagery_date_unknown"] = 12
    s.write_text(json.dumps(summ), encoding="utf-8")
    assert "12 of 50 rows have no recorded imagery date" in _run_methods(s, tmp_path / "missing.json")
    summ["roofs"].update(imagery_dates=None, imagery_date_unknown=50)
    s.write_text(json.dumps(summ), encoding="utf-8")
    assert "no imagery date recorded for 50 of 50" in _run_methods(s, tmp_path / "missing.json")


def test_methods_tab_escapes_farm_source_cells(tmp_path):
    s, f = tmp_path / "validation_summary.json", tmp_path / "farm_meta.json"
    s.write_text(json.dumps(FAKE_SUMMARY), encoding="utf-8")
    meta = json.loads(json.dumps(FAKE_FARM_META))
    meta["sources"].update(dem={"snapshot": "dem_tiles.json", "licence": "EULA | Art. 6"}, x={"url": 5, "licence": None})
    f.write_text(json.dumps(meta), encoding="utf-8")
    text = _run_methods(s, f, {"ha_per_mw": 1.62})
    assert "EULA \\| Art. 6" in text and "| None |" not in text and "[5](5)" not in text
