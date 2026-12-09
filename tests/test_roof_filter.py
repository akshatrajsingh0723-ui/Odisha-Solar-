"""The greenhouse / farm-shed rules of the large-roof list (app/model.py): the shape rule and the roofs hidden by hand."""
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))
import export_listed_roofs  # noqa: E402
import model  # noqa: E402

GOOD = {"district": "Ganjam", "lat": "19.5", "lon": "84.8", "area_in_meters": "1000.0", "reason": "greenhouse",
        "checker": "Tester", "imagery": "Esri World Imagery", "imagery_date": "unknown", "notes": ""}


@pytest.fixture(scope="module")
def data():
    return model.load_data()


def _box(length, width, angle_deg, lat=20.0):
    """A big_roofs-style row for an L x W rectangle turned by angle_deg."""
    t = np.radians(angle_deg)
    a, b = length * np.cos(t) + width * np.sin(t), length * np.sin(t) + width * np.cos(t)
    dx, dy = a / (model.M_PER_DEG_LAT * np.cos(np.radians(lat))), b / model.M_PER_DEG_LAT
    return {"lat": lat, "xmin": 85.0, "xmax": 85.0 + dx, "ymin": lat - dy / 2, "ymax": lat + dy / 2, "area_in_meters": length * width}


@pytest.mark.parametrize("length,width,angle", [(100, 12, 0), (100, 12, 30), (100, 12, 45), (100, 12, 80), (60, 40, 20),
                                                 (30, 30, 45), (200, 15, 63), (40, 40, 0)])
def test_roof_shape_recovers_rectangles(length, width, angle):
    got_l, got_w = model.roof_shape(pd.DataFrame([_box(length, width, angle)]))
    assert got_l[0] == pytest.approx(length, rel=1e-6) and got_w[0] == pytest.approx(width, rel=1e-6)


def test_roof_shape_is_sane_on_the_shipped_list(data):
    length, width = model.roof_shape(data["big_roofs"])
    assert np.isfinite(length).all() and np.isfinite(width).all()
    assert (length >= width - 1e-9).all()
    assert length * width == pytest.approx(data["big_roofs"]["area_in_meters"].to_numpy(), rel=1e-9)


def test_shed_rule(data):
    p = model.Params()
    off = model.big_roofs(data, replace(p, shed_min_length_ratio=0))
    on = model.big_roofs(data, p)
    assert len(on) < len(off)
    assert not model.long_shed(*model.roof_shape(on), p).any()   # (length_m / width_m are rounded for display)
    assert model.long_shed(*model.roof_shape(off), p).sum() == len(off) - len(on)
    removed = model.big_roof_removals(data, p)
    assert removed["before"] == len(off) and removed["long_shed"] == len(off) - len(on)
    # a stricter rule removes fewer: narrower or longer
    assert len(model.big_roofs(data, replace(p, shed_max_width_m=12))) >= len(on)
    assert len(model.big_roofs(data, replace(p, shed_min_length_ratio=8))) >= len(on)
    assert on.groupby("district")["rank_in_district"].min().eq(1).all()


def test_hand_hidden_roofs_leave_the_list(data):
    p = model.Params()
    listed = model.big_roofs(data, p)
    pick = listed.iloc[[0, 5]]
    excl = pd.DataFrame({"district": pick["district"], "lat": pick["lat"], "lon": pick["lon"],
                         "area_in_meters": pick["area_in_meters"]})
    excl["key"] = model.roof_key(excl["district"], excl["lat"], excl["lon"], excl["area_in_meters"]).to_numpy()
    d = {**data, "roof_exclusions": excl}
    after = model.big_roofs(d, p)
    assert len(after) == len(listed) - 2
    gone = set(model.roof_key(pick["district"], pick["lat"], pick["lon"], pick["area_in_meters"]))
    assert not set(model.roof_key(after["district"], after["lat"], after["lon"], after["area_in_meters"])) & gone
    assert len(model.big_roofs(d, p, hand_hidden=False)) == len(listed)
    assert model.big_roof_removals(d, p)["hidden_by_hand"] == 2


def _write(tmp_path, rows, cols=model.ROOF_EXCL_COLUMNS):
    path = tmp_path / "roof_exclusions.csv"
    pd.DataFrame(rows, columns=cols).to_csv(path, index=False)
    return path


def test_read_roof_exclusions(tmp_path):
    assert model.read_roof_exclusions(tmp_path / "missing.csv").empty
    df = model.read_roof_exclusions(_write(tmp_path, [GOOD]))
    assert df["key"].tolist() == ["Ganjam|19.500000|84.800000|1000.0"]


@pytest.mark.parametrize("change", [{"reason": "too small"}, {"checker": " "}, {"imagery": ""}, {"imagery_date": ""},
                                    {"lat": "25.1"}, {"lon": "abc"}, {"area_in_meters": "0"}, {"district": ""}])
def test_read_roof_exclusions_rejects_bad_rows(tmp_path, change):
    with pytest.raises(ValueError):
        model.read_roof_exclusions(_write(tmp_path, [{**GOOD, **change}]))


def test_read_roof_exclusions_rejects_duplicates_and_wrong_columns(tmp_path):
    with pytest.raises(ValueError):
        model.read_roof_exclusions(_write(tmp_path, [GOOD, GOOD]))
    with pytest.raises(ValueError):
        model.read_roof_exclusions(_write(tmp_path, [GOOD], cols=list(reversed(model.ROOF_EXCL_COLUMNS))))


def test_shipped_exclusions_match_listed_roofs(data):
    """Every hidden roof must be a roof of app/data/big_roofs.csv; a stale row would silently hide nothing."""
    b = data["big_roofs"]
    keys = set(model.roof_key(b["district"], b["lat"], b["lon"], b["area_in_meters"]))
    stale = [k for k in data["roof_exclusions"]["key"] if k not in keys]
    assert not stale, f"app/data/roof_exclusions.csv rows match no listed roof: {stale}"


def test_listed_roofs_file_is_fresh_and_keeps_the_format(data):
    """app/data/big_roofs_listed.csv = big_roofs.csv's header and listed lines, byte for byte (src/export_listed_roofs.py)."""
    built = export_listed_roofs.build(data)
    assert export_listed_roofs.OUT.read_bytes() == built, "run python src/export_listed_roofs.py"
    src = export_listed_roofs.SOURCE.read_bytes().splitlines()
    out = built.splitlines()
    assert out[0] == src[0]
    it = iter(src[1:])
    assert all(any(line == s for s in it) for line in out[1:]), "a line was changed or reordered"
    assert len(out) - 1 == len(model.big_roofs(data, model.Params()))
