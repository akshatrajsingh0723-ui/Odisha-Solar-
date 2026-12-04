"""Transparent district model: technical potential, adoption gap, priority score, recommendations.

Every number here is either read from a sourced file in app/data/ or is a named, user-adjustable
assumption in `Params`. Nothing is trained on hidden data. Heuristic rules are labelled as such.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parent / "data"

# Lower edge of each bin written by src/process_vida.py
AREA_BIN_LOW = {"<20": 0, "20-40": 20, "40-60": 40, "60-100": 60, "100-200": 100, "200-500": 200, ">=500": 500}
CONF_BIN_LOW = {"na": None, "<0.65": 0.0, "0.65-0.7": 0.65, "0.7-0.75": 0.70, "0.75-0.8": 0.75, "0.8-0.9": 0.80, ">=0.9": 0.90}


@dataclass
class Params:
    # Which buildings count as candidate rooftops
    min_area_m2: int = 40            # footprints below this are excluded (sheds, kiosks, ML noise)
    min_confidence: float = 0.70     # Google V3 model confidence threshold (Microsoft rows have none and are kept)
    # Physical assumptions (rules of thumb, adjustable; see Methods tab)
    usable_fraction: float = 0.40    # share of footprint usable for panels (shading, obstructions, access)
    m2_per_kwp: float = 10.0         # shadow-free roof area needed per kWp
    performance_ratio: float = 0.75  # system losses (temperature, inverter, soiling, wiring)
    # Adoption basis
    adoption_basis: str = "tracker"  # "tracker" (latest, third-party) or "official" (shares scaled to official state total)
    # Priority weights (normalised internally). Defaults favour size-adjusted adoption signals so the ranking
    # is not just "biggest district first"; untapped MW keeps a smaller, deliberate scale term.
    w_gap: float = 0.35              # fewer installs than expected from building stock
    w_low_penetration: float = 0.30  # small share of potential installed
    w_low_conversion: float = 0.15   # applications not turning into installs (pipeline problem)
    w_untapped: float = 0.20         # absolute untapped MW (scale)
    # Rooftop site finder
    home_max_m2: int = 200           # candidate roofs below this size count as home-size (one household, a few kW)
    big_roof_min_m2: int = 500       # roofs at least this big go to the large-roof list (institutions, offices, sheds)
    osm_match_m: float = 15.0        # an OSM solar feature within this distance of a roof's bounding box marks it "known solar"

    def as_dict(self) -> dict:
        return asdict(self)


def load_data(data_dir: Path = DATA) -> dict:
    return {
        "bins": pd.read_csv(data_dir / "building_bins.csv"),
        "adoption": pd.read_csv(data_dir / "adoption.csv"),
        "solar": pd.read_csv(data_dir / "solar_resource.csv"),
        "areas": pd.read_csv(data_dir / "district_areas.csv"),
        "daily": pd.read_csv(data_dir / "tracker_daily.csv", parse_dates=["date"]),
        "geojson": json.loads((data_dir / "districts.geojson").read_text(encoding="utf-8")),
        "meta": json.loads((data_dir / "meta.json").read_text(encoding="utf-8")),
        # Rooftop site finder (see src/process_rooftop_grid.py and src/fetch_osm_solar.py)
        "grid": pd.read_parquet(data_dir / "rooftop_grid.parquet").astype(
            {"count": "int64", "area_m2": "float64", "district": str, "area_cls": str, "conf_cls": str}),
        "big_roofs": pd.read_csv(data_dir / "big_roofs.csv"),
        "osm_solar": pd.read_csv(data_dir / "osm_solar.csv"),
    }


def candidate_buildings(bins: pd.DataFrame, p: Params) -> pd.DataFrame:
    """Count and roof area of footprints passing the size and confidence filters, per district."""
    area_ok = bins["area_bin"].map(AREA_BIN_LOW) >= p.min_area_m2
    conf_low = bins["conf_bin"].map(CONF_BIN_LOW)
    conf_ok = conf_low.isna() | (conf_low >= p.min_confidence - 1e-9)
    kept = bins[area_ok & conf_ok]
    out = kept.groupby("district").agg(candidates=("count", "sum"), roof_area_m2=("area_m2", "sum"))
    allb = bins.groupby("district").agg(all_footprints=("count", "sum"))
    return allb.join(out).fillna(0).reset_index()


def _pct_rank(s: pd.Series, ascending: bool = True) -> pd.Series:
    return s.rank(pct=True, ascending=ascending)


def fit_expected_installs(df: pd.DataFrame) -> tuple[pd.Series, dict]:
    """Baseline: log(installs) = a + b*log(candidates). Returns expected installs and fit stats incl. leave-one-out."""
    x = np.log(df["candidates"].clip(lower=1).to_numpy())
    y = np.log(df["installs"].clip(lower=1).to_numpy())
    A = np.c_[np.ones_like(x), x]
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    pred = A @ coef
    ss_res = float(((y - pred) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    loo = []
    for i in range(len(x)):
        m = np.arange(len(x)) != i
        c, *_ = np.linalg.lstsq(A[m], y[m], rcond=None)
        loo.append(abs(float(A[i] @ c - y[i])))
    stats = {
        "intercept": float(coef[0]), "slope": float(coef[1]),
        "r2": 1 - ss_res / ss_tot if ss_tot else float("nan"),
        "loo_median_abs_pct_error": float(np.median(np.expm1(np.array(loo))) * 100),
        "n": int(len(x)),
    }
    return pd.Series(np.exp(pred), index=df.index), stats


def recommend(r: pd.Series, med: dict) -> list[str]:
    """Rule-based (heuristic, not validated) suggestions. Thresholds are shown in the Methods tab."""
    recs = []
    if r["coverage_flag"]:
        recs.append("Data check: building-footprint density is unusually low here; verify coverage before acting.")
    if r["conversion_pct"] < 55:
        recs.append(f"Clear the pipeline: {int(r['pending']):,} applications not yet installed "
                    f"({r['conversion_pct']:.0f}% converted). Fast-track DISCOM inspection and net-metering.")
    if r["penetration_pct"] < med["penetration_pct"] and r["untapped_mw"] > med["untapped_mw"]:
        recs.append("Generate demand: large untapped rooftop potential with below-median uptake. "
                    "Awareness camps, loan and subsidy facilitation.")
    if r["adoption_gap_pct"] < -30:
        recs.append(f"Under-adopting: {abs(r['adoption_gap_pct']):.0f}% fewer installs than districts with a similar "
                    "building stock. Investigate local barriers (vendor availability, awareness, affordability).")
    if r["avg_system_kw"] < 1.9:
        recs.append(f"Small systems dominate (average {r['avg_system_kw']:.2f} kW): 1-2 kW packages or the "
                    "utility-led aggregation model may fit better.")
    if not recs:
        recs.append("On track: keep installer capacity and quality inspections in step with demand.")
    return recs


def compute(data: dict, p: Params) -> tuple[pd.DataFrame, dict]:
    cand = candidate_buildings(data["bins"], p)
    df = (cand.merge(data["adoption"], on="district", how="left")
              .merge(data["solar"], on="district", how="left")
              .merge(data["areas"][["district", "area_km2"]], on="district", how="left"))
    if df[["installs", "ghi_kwh_m2_day", "area_km2"]].isna().any().any():
        raise ValueError("District join failed: a source is missing a district")

    meta = data["meta"]
    scale = 1.0
    if p.adoption_basis == "official":
        scale = meta["official_state"]["installs"] / meta["tracker"]["installs"]
    for c in ["installs", "applications", "capacity_mw", "subsidy_cr", "added_7d"]:
        df[c] = df[c] * scale

    # Technical potential
    df["usable_area_m2"] = df["roof_area_m2"] * p.usable_fraction
    df["potential_mw"] = df["usable_area_m2"] / p.m2_per_kwp / 1000
    df["yield_kwh_per_kwp"] = df["ghi_kwh_m2_day"] * 365 * p.performance_ratio
    df["potential_gwh"] = df["potential_mw"] * df["yield_kwh_per_kwp"] / 1000

    # Adoption
    df["pending"] = (df["applications"] - df["installs"]).clip(lower=0)
    df["conversion_pct"] = df["installs"] / df["applications"] * 100
    df["untapped_mw"] = (df["potential_mw"] - df["capacity_mw"]).clip(lower=0)
    df["penetration_pct"] = df["capacity_mw"] / df["potential_mw"] * 100
    df["installs_per_1k_candidates"] = df["installs"] / df["candidates"].clip(lower=1) * 1000
    df["footprints_per_km2"] = df["all_footprints"] / df["area_km2"]
    df["coverage_flag"] = df["footprints_per_km2"] < 0.25 * df["footprints_per_km2"].median()

    # Baseline: how many installs would we expect from the building stock alone?
    ok = ~df["coverage_flag"]
    expected, fit = fit_expected_installs(df[ok])
    df["expected_installs"] = np.nan
    df.loc[ok, "expected_installs"] = expected
    if (~ok).any():
        df.loc[~ok, "expected_installs"] = np.exp(fit["intercept"] + fit["slope"] * np.log(df.loc[~ok, "candidates"].clip(lower=1)))
    df["adoption_gap_pct"] = (df["installs"] / df["expected_installs"] - 1) * 100

    # Priority score: weighted percentile ranks (0-100). Three size-adjusted terms + one scale term.
    w = np.array([p.w_gap, p.w_low_penetration, p.w_low_conversion, p.w_untapped], dtype=float)
    w = w / w.sum() if w.sum() > 0 else np.full(4, 0.25)
    df["priority_score"] = 100 * (
        w[0] * _pct_rank(df["adoption_gap_pct"], ascending=False)
        + w[1] * _pct_rank(df["penetration_pct"], ascending=False)
        + w[2] * _pct_rank(df["conversion_pct"], ascending=False)
        + w[3] * _pct_rank(df["untapped_mw"])
    )
    df["priority_rank"] = df["priority_score"].rank(ascending=False, method="first").astype(int)
    df["priority_tier"] = pd.cut(df["priority_rank"], [0, 10, 20, 10_000], labels=["High", "Medium", "Low"]).astype(str)

    med = {"penetration_pct": df["penetration_pct"].median(), "untapped_mw": df["untapped_mw"].median()}
    df["recommendations"] = df.apply(lambda r: recommend(r, med), axis=1)

    # Baseline comparison: does the priority list differ from naive "rank by building count"?
    naive_top10 = set(df.nlargest(10, "candidates")["district"])
    ours_top10 = set(df.nsmallest(10, "priority_rank")["district"])
    spearman = df["candidates"].rank().corr(df["installs"].rank())
    score_vs_size = df["candidates"].rank().corr(df["priority_score"].rank())
    summary = {
        "candidates": int(df["candidates"].sum()),
        "all_footprints": int(df["all_footprints"].sum()),
        "potential_mw": float(df["potential_mw"].sum()),
        "potential_gwh": float(df["potential_gwh"].sum()),
        "installed_mw": float(df["capacity_mw"].sum()),
        "installs": float(df["installs"].sum()),
        "applications": float(df["applications"].sum()),
        "pending": float(df["pending"].sum()),
        "penetration_pct": float(df["capacity_mw"].sum() / df["potential_mw"].sum() * 100),
        "fit": fit,
        "spearman_buildings_vs_installs": float(spearman),
        "top10_overlap_with_naive": len(naive_top10 & ours_top10),
        "spearman_score_vs_buildings": float(score_vs_size),
        "coverage_flagged": df.loc[df["coverage_flag"], "district"].tolist(),
        "scale": scale,
    }
    return df.sort_values("priority_rank").reset_index(drop=True), summary


def reconciliation(data: dict) -> dict:
    """Is the third-party tracker consistent with the official parliamentary figure?
    Compare the official July count, rolled forward at the tracker's own observed daily rate, with the tracker's first reading."""
    o = data["meta"]["official_state"]
    daily = data["daily"].sort_values("date")
    first, last = daily.iloc[0], daily.iloc[-1]
    tracker_rate = (last["installs"] - first["installs"]) / max((last["date"] - first["date"]).days, 1)
    gap_days = (first["date"] - pd.Timestamp(o["as_on"])).days
    implied_rate = (first["installs"] - o["installs"]) / gap_days
    return {
        "official_installs": o["installs"], "official_date": o["as_on"],
        "tracker_first_date": first["date"].date().isoformat(), "tracker_first_installs": int(first["installs"]),
        "implied_rate_per_day": float(implied_rate), "tracker_rate_per_day": float(tracker_rate),
        "rate_ratio": float(implied_rate / tracker_rate),
    }


# ---------------- Rooftop site finder ----------------
# Lower edge of each grid area class written by src/process_rooftop_grid.py (footprints under 20 m2 are not in the grid).
GRID_AREA_LOW = {"20-40": 20, "40-60": 40, "60-100": 60, "100-200": 100, ">=200": 200}
M_PER_DEG_LAT = 111_320.0


def _grid_filter(grid: pd.DataFrame, p: Params) -> pd.DataFrame:
    """Same size and confidence rule as candidate_buildings(), applied to the grid."""
    low = grid["area_cls"].map(GRID_AREA_LOW)
    conf_low = grid["conf_cls"].map(CONF_BIN_LOW)
    conf_ok = conf_low.isna() | (conf_low >= p.min_confidence - 1e-9)
    return grid[(low >= p.min_area_m2) & conf_ok].assign(home=low < p.home_max_m2)


def cell_bounds(cell_id: pd.Series | np.ndarray, gm: dict) -> tuple[np.ndarray, np.ndarray]:
    """Lower-left (lon, lat) of grid cells. cell_id = iy * 1000 + ix."""
    cid = np.asarray(cell_id)
    return gm["lon0"] + (cid % 1000) * gm["grid_deg"], gm["lat0"] + (cid // 1000) * gm["grid_deg"]


def rooftop_cells(data: dict, p: Params, district: str | None = None, cell_ids=None) -> pd.DataFrame:
    """Candidate roofs per grid cell (about 1 km), with home-size vs larger split, potential kWp, generation and
    the number of solar features mapped in OpenStreetMap in the cell. cell_ids (optional) limits it to those cells."""
    gm = data["meta"]["rooftop_grid"]
    g = data["grid"] if district is None else data["grid"][data["grid"]["district"] == district]
    if cell_ids is not None:
        g = g[g["cell_id"].isin(np.asarray(list(cell_ids), dtype="int64"))]
    g = _grid_filter(g, p)
    keys = ["cell_id", "district"]
    out = g.groupby(keys).agg(candidates=("count", "sum"), roof_area_m2=("area_m2", "sum")).reset_index()
    home = g[g["home"]].groupby(keys)["count"].sum().rename("home_roofs")
    out = out.merge(home, on=keys, how="left").fillna({"home_roofs": 0})
    out["larger_roofs"] = out["candidates"] - out["home_roofs"]
    out["lon"], out["lat"] = cell_bounds(out["cell_id"], gm)
    out["lon"] += gm["grid_deg"] / 2
    out["lat"] += gm["grid_deg"] / 2
    out["cell_km2"] = (gm["grid_deg"] * M_PER_DEG_LAT / 1000) ** 2 * np.cos(np.radians(out["lat"]))
    out["roofs_per_km2"] = out["candidates"] / out["cell_km2"]
    out["potential_kwp"] = out["roof_area_m2"] * p.usable_fraction / p.m2_per_kwp
    ghi = data["solar"].set_index("district")["ghi_kwh_m2_day"]
    # astype(float): with no rows (an empty circle), the mapped column would keep the string dtype of `district`
    out["potential_mwh"] = out["potential_kwp"] * out["district"].map(ghi).astype(float) * 365 * p.performance_ratio / 1000
    osm = data["osm_solar"]
    ox = np.floor((osm["lon"] - gm["lon0"]) / gm["grid_deg"]).astype(int)
    oy = np.floor((osm["lat"] - gm["lat0"]) / gm["grid_deg"]).astype(int)
    # count per (cell, district): a cell cut by a district boundary has one row per district
    osm_n = pd.DataFrame({"cell_id": oy * 1000 + ox, "district": osm["district"]}).value_counts().rename("osm_solar_mapped")
    out = out.merge(osm_n, left_on=keys, right_index=True, how="left")
    out["osm_solar_mapped"] = out["osm_solar_mapped"].fillna(0).astype(int)
    return out.sort_values("potential_kwp", ascending=False).reset_index(drop=True)


def known_solar(roofs: pd.DataFrame, osm: pd.DataFrame, buffer_m: float) -> np.ndarray:
    """True where an OSM solar feature lies inside a roof's bounding box grown by buffer_m metres.
    False does NOT mean the roof has no panels: OSM maps only a tiny share of installations."""
    if roofs.empty or osm.empty:
        return np.zeros(len(roofs), bool)
    dlat = buffer_m / M_PER_DEG_LAT
    dlon = buffer_m / (M_PER_DEG_LAT * np.cos(np.radians(roofs["lat"].to_numpy())))
    ox, oy = osm["lon"].to_numpy()[None, :], osm["lat"].to_numpy()[None, :]
    inside = ((ox >= (roofs["xmin"].to_numpy() - dlon)[:, None]) & (ox <= (roofs["xmax"].to_numpy() + dlon)[:, None])
              & (oy >= (roofs["ymin"].to_numpy() - dlat)[:, None]) & (oy <= (roofs["ymax"].to_numpy() + dlat)[:, None]))
    return inside.any(axis=1)


def big_roofs(data: dict, p: Params, district: str | None = None) -> pd.DataFrame:
    """The largest roofs per district (pipeline keeps the top N >= 500 m2), filtered by the sidebar rules,
    with estimated system size, generation and an OSM 'known solar' flag."""
    b = data["big_roofs"] if district is None else data["big_roofs"][data["big_roofs"]["district"] == district]
    conf_ok = b["confidence"].isna() | (b["confidence"] >= p.min_confidence - 1e-9)
    b = b[conf_ok & (b["area_in_meters"] >= p.big_roof_min_m2)].copy()
    b["system_kwp"] = b["area_in_meters"] * p.usable_fraction / p.m2_per_kwp
    ghi = data["solar"].set_index("district")["ghi_kwh_m2_day"]
    b["generation_mwh"] = b["system_kwp"] * b["district"].map(ghi).astype(float) * 365 * p.performance_ratio / 1000
    b["known_solar_osm"] = known_solar(b, data["osm_solar"], p.osm_match_m)
    b = b.sort_values("area_in_meters", ascending=False)
    b["rank_in_district"] = b.groupby("district").cumcount() + 1
    return b.reset_index(drop=True)


def cells_geojson(cells: pd.DataFrame, gm: dict) -> dict:
    """Square polygons for grid cells (feature id = cell_id) for a choropleth map."""
    x0, y0 = cell_bounds(cells["cell_id"], gm)
    d = gm["grid_deg"]
    feats = [{"type": "Feature", "id": int(c),
              "geometry": {"type": "Polygon", "coordinates": [[[round(x, 4), round(y, 4)], [round(x + d, 4), round(y, 4)],
                                                                [round(x + d, 4), round(y + d, 4)], [round(x, 4), round(y + d, 4)],
                                                                [round(x, 4), round(y, 4)]]]}}
             for c, x, y in zip(cells["cell_id"], x0, y0)]
    return {"type": "FeatureCollection", "features": feats}
