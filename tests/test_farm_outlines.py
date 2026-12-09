"""Exact site outlines (src/farm_outlines.py) and OSM ownership evidence (src/farm_ownership.py) for the map website.

Offline checks of the committed files: they cover exactly the sites the default screening passes, every outline is the
patch's own cells (area = its cell count in hectares, inside its bounding box), and the website ships them unchanged.
"""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest
import shapely
from pyproj import Transformer
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))
import farms  # noqa: E402
import model  # noqa: E402
from farm_common import CRS_AEA  # noqa: E402

DATA = ROOT / "app" / "data"


@pytest.fixture(scope="module")
def outl():
    return json.loads((DATA / "farm_outlines.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def own():
    return pd.read_csv(DATA / "farm_ownership.csv", keep_default_na=False)


@pytest.fixture(scope="module")
def passing():
    fd = farms.load_farm_data()
    s = farms.screen(fd["patches"], farms.FarmParams(), model.load_data()["solar"], model.Params().performance_ratio)
    return fd["patches"].set_index("patch_id").loc[s["patch_id"]]


def test_outlines_cover_exactly_the_default_candidates(outl, passing):
    """Stale after a change to the default FarmParams: run python src/farm_outlines.py and src/farm_ownership.py."""
    done = {int(k) for k in outl["outlines"]} | {int(k) for k in outl["without_outline"]}
    assert not set(outl["outlines"]) & set(outl["without_outline"])
    assert done == set(passing.index)
    assert outl["farm_params"] == farms.FarmParams().as_dict()
    c = outl["checks"]
    assert c["targets"] == len(passing) and c["outlined"] == len(outl["outlines"])
    assert c["without_outline"] == len(outl["without_outline"])
    assert c["outlined"] >= 0.75 * c["targets"]  # 221 of 269 on 2026-12-04


def test_each_outline_is_the_patch_own_cells(outl, passing):
    fwd = Transformer.from_crs("EPSG:4326", CRS_AEA, always_xy=True)
    for pid, polys in outl["outlines"].items():
        r = passing.loc[int(pid)]
        shapes = []
        for rings in polys:
            assert all(len(ring) >= 4 and ring[0] == ring[-1] for ring in rings), pid
            shapes.append(Polygon([fwd.transform(lo, la) for la, lo in rings[0]],
                                  [[fwd.transform(lo, la) for la, lo in h] for h in rings[1:]]))
            lat = [p[0] for p in rings[0]]
            lon = [p[1] for p in rings[0]]
            tol = 2e-5
            assert min(lon) >= r.xmin - tol and max(lon) <= r.xmax + tol, pid
            assert min(lat) >= r.ymin - tol and max(lat) <= r.ymax + tol, pid
        geom = shapely.union_all(shapes)
        assert geom.is_valid, pid
        # 100 m cells in an equal-area projection: area = number of cells in hectares (5-decimal rounding ~ 1 m)
        assert geom.area / 1e4 == pytest.approx(r.footprint_ha, rel=0.01, abs=0.3), pid
        assert geom.area / 1e4 >= r.area_ha - 0.3, pid  # eligible area never exceeds the cells it lies in


def test_ownership_is_evidence_only(own, outl):
    ids = {int(k) for k in outl["outlines"]} | {int(k) for k in outl["without_outline"]}
    assert set(own["patch_id"]) == ids and own["patch_id"].is_unique
    assert own["basis"].isin(["outline", "centre"]).all()
    assert (own["basis"] == "outline").sum() == len(outl["outlines"])
    for col in ("private_pct", "public_pct"):
        assert own[col].between(0, 100).all()
    tagged = (own["private_pct"] > 0) | (own["public_pct"] > 0)
    assert ((own["evidence"] != "") == tagged).all(), "evidence text iff an OSM area marks the site"
    assert own.loc[tagged, "evidence"].str.contains(r"(?:way|relation)/\d+ (?:ownership=|access=private)").all()
    meta = json.loads((DATA / "farm_ownership_meta.json").read_text(encoding="utf-8"))
    raw = ROOT / "data" / "raw" / "osm" / meta["snapshot"]
    if raw.exists():  # small dated snapshot kept in git as evidence
        import hashlib
        assert hashlib.sha256(raw.read_bytes()).hexdigest() == meta["sha256"]


def test_ownership_classes():
    import farm_ownership as fo
    assert fo.classify({"ownership": "private"}) == "private"
    assert fo.classify({"ownership": "state"}) == "public"
    assert fo.classify({"access": "private", "landuse": "industrial"}) == "private"
    assert fo.classify({"ownership": "national", "access": "private"}) == "public"  # ownership tag wins
    assert fo.classify({"landuse": "farmland"}) is None and fo.classify({"ownership": "community"}) is None


def test_website_ships_outlines_and_ownership_for_candidates_only(outl, own):
    site = json.loads((ROOT / "site" / "data" / "farms.json").read_text(encoding="utf-8"))
    ix = {k: i for i, k in enumerate(site["cols"])}
    o = own.set_index("patch_id")
    for r in site["rows"]:
        pid = r[ix["id"]]
        if not r[ix["ok"]]:
            assert r[ix["shape"]] is None and r[ix["priv"]] is None and r[ix["own_ev"]] == "", pid
            continue
        assert r[ix["shape"]] == outl["outlines"].get(str(pid)), pid
        assert r[ix["priv"]] == o.loc[pid, "private_pct"] and r[ix["pub"]] == o.loc[pid, "public_pct"], pid
        assert r[ix["crop"]] <= farms.FarmParams().max_crop_share_pct, pid
