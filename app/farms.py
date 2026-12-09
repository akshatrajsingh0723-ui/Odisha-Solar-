"""Ground-mounted solar farm screening model (device B). Reads app/data/farm_patches.csv and app/data/farm_meta.json.

A patch is a block of connected land that ESA WorldCover 2021 shows as shrubland, grassland or bare ground (basis `open`), or
those plus cropland (basis `open+crop`, which under PM-KUSUM is agrivoltaic, i.e. stilt-mounted, only). The pipeline that makes
the patches is src/process_farm_sites.py; every threshold it used is in farm_meta.json["pipeline_thresholds"].

Read before quoting any number from here:
- Farm MW is a SEPARATE metric. Never add it to rooftop potential (model.compute) or to installed rooftop capacity.
- Land cover cannot show ownership, current use (grazing commons, fallow), legally designated forest without trees, or
  Fifth Schedule status. Patches are screening candidates, not sites.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

DATA = Path(__file__).parent / "data"

# Contract: docs/TEAM_PLAN.md section 3 (required columns, in this order; extra columns may follow).
REQUIRED_COLUMNS = [
    "patch_id", "district", "lat", "lon", "xmin", "ymin", "xmax", "ymax", "area_ha", "land_basis",
    "share_shrub_pct", "share_grass_pct", "share_bare_pct", "share_crop_pct", "slope_mean_pct", "slope_p90_pct",
    "dist_substation_km", "substation_kv", "dist_line_km", "in_protected", "dist_solar_plant_km",
]
LAND_BASES = {
    "open": "Open land: shrubland, grassland, bare ground",
    "open+crop": "Open land + cropland: agrivoltaic (stilt) only",
}
CAVEAT = ("Land cover cannot show ownership, current use (grazing commons, fallow), legally designated forest without trees, "
          "or Fifth Schedule status. Patches are screening candidates, not sites.")


@dataclass
class FarmParams:
    # Smallest patch kept, in hectares of eligible land. Assumption, set by the data budget: patches under 20 ha
    # (farm_meta.json["pipeline_thresholds"]["min_patch_ha"]) are not shipped, because farm_patches.csv must stay <= 3 MB.
    min_area_ha: float = 20.0
    # Highest 90th-percentile slope of a patch, in percent. Source: NREL TP-6A20-87843 (2024), Table 4: slope above 5 % is
    # excluded in the "Limited" siting regime, above 10 % in the "Reference" regime. The Indian benchmark, NISE (2025)
    # "Solar PV Potential of India (Ground Mounted)", adopts slope <= 10 degrees (17.6 %) and calls < 5 degrees (8.7 %) ideal.
    max_slope_pct: float = 5.0
    # Furthest distance from a patch's nearest cell to an OSM substation, in km. Source: PM-KUSUM comprehensive guidelines
    # (MNRE, 17.01.2024) s.4.1(iii), same words as the 2019 text: plants "preferably installed within five km radius of the
    # sub-stations" (a preference, not a rule). NISE (2025) uses 10 km. OSM maps few 33/11 kV substations.
    max_substation_km: float = 5.0
    # "open" (shrub + grass + bare) or "open+crop" (adds cropland). The PM-KUSUM 2019 guidelines (p.4) allowed agricultural
    # land only "in stilt fashion"; the 2024 comprehensive guidelines describe Component A plants as "Ground/ Stilt Mounted"
    # on farmers' land. The app keeps the 2019 condition and labels open+crop "agrivoltaic (stilt) only".
    land_basis: str = "open"
    # Highest share of a patch's 10 m WorldCover pixels classed as cropland (class 40), in percent, for basis "open". Policy
    # choice (assumption, team decision 2026-12-04): candidate sites should not be farmland. Cropland pixels never add area
    # under "open", but a patch's cells can hold up to half other land, and 99 % of the screened patches held some cropland.
    # Ignored for "open+crop", which is about cropland (agrivoltaic) by definition. Land cover cannot rule out fallow
    # farmland: WorldCover's grassland class "may also contain uncultivated cropland areas" (PUM v2.0 p.15, Table 3).
    max_crop_share_pct: float = 10.0
    # Drop patches that touch an OpenStreetMap protected area or nature reserve. Policy choice (assumption); OSM coverage of
    # protected areas and reserved forests is incomplete, so "outside" does not prove a patch is unprotected.
    exclude_protected: bool = True
    # Keep patches at least this far (km) from an existing solar plant mapped in OSM, so built sites are not re-proposed.
    # Assumption. Distance is to the plant's mapped centre point, not its outline.
    min_dist_solar_plant_km: float = 0.5
    # Land needed per MW of ground-mounted PV, in hectares. Source: MNRE reply in Lok Sabha, PIB release 1941142 of 20 Jul 2023:
    # "an average of four acres of land is required to set up 1 MW capacity"; 4 acres x 0.4047 = 1.62 ha. PM-KUSUM 2024
    # s.6.4.2 says "around 4-5 acres" (1.62-2.02 ha); the 2014 solar park scheme asks parks for at least 5 acres per MW.
    ha_per_mw: float = 1.62

    def as_dict(self) -> dict:
        return asdict(self)


def load_farm_data(data_dir: Path = DATA) -> dict:
    """Patches (contract columns + extras) and the build metadata (sources, thresholds, OSM substations for the map)."""
    patches = pd.read_csv(data_dir / "farm_patches.csv", dtype={"district": str, "land_basis": str})
    if patches["share_crop_pct"].isna().any():  # the cropland cap would silently drop such rows
        raise ValueError("farm_patches.csv: share_crop_pct is missing for some patches")
    if patches["in_protected"].dtype != bool:  # never coerce: astype(bool) would turn any odd value into True
        flag = patches["in_protected"].astype(str).str.strip().str.lower().map({"true": True, "false": False})
        if flag.isna().any():
            raise ValueError("farm_patches.csv: in_protected must be True or False")
        patches["in_protected"] = flag.astype(bool)
    meta = json.loads((data_dir / "farm_meta.json").read_text(encoding="utf-8"))
    sub = meta.get("substations", {})
    subs = pd.DataFrame(sub.get("rows", []), columns=sub.get("columns", ["lat", "lon", "kv", "name"]))
    return {"patches": patches, "meta": meta, "substations": subs}


def screen(patches: pd.DataFrame, fp: FarmParams, solar: pd.DataFrame, performance_ratio: float) -> pd.DataFrame:
    """Patches that pass every sidebar filter, with capacity and generation.

    capacity_mw    = area_ha / ha_per_mw
    generation_gwh = capacity_mw x district GHI (kWh/m2/day) x 365 x performance ratio / 1000   (same formula as model.compute)
    Horizontal irradiance is used, so tilt gain is ignored (conservative), as for rooftops.
    """
    if fp.land_basis not in LAND_BASES:
        raise ValueError(f"unknown land basis {fp.land_basis!r}")
    p = patches[patches["land_basis"] == fp.land_basis]
    keep = ((p["area_ha"] >= fp.min_area_ha)
            & (p["slope_p90_pct"] <= fp.max_slope_pct)
            & (p["dist_substation_km"] <= fp.max_substation_km)
            & (p["dist_solar_plant_km"] >= fp.min_dist_solar_plant_km))
    if fp.land_basis == "open":
        keep &= p["share_crop_pct"] <= fp.max_crop_share_pct
    if fp.exclude_protected:
        keep &= ~p["in_protected"]
    out = p[keep].copy()
    out["capacity_mw"] = out["area_ha"] / fp.ha_per_mw
    ghi = solar.set_index("district")["ghi_kwh_m2_day"]
    # astype(float): with no rows left, the mapped column would keep the string dtype of `district`
    out["generation_gwh"] = out["capacity_mw"] * out["district"].map(ghi).astype(float) * 365 * performance_ratio / 1000
    return out.sort_values("area_ha", ascending=False).reset_index(drop=True)


def district_totals(screened: pd.DataFrame, districts: list[str]) -> pd.DataFrame:
    """Patches, hectares, MW and GWh per district (every district listed, zero where nothing passes), in the given order."""
    agg = screened.groupby("district").agg(patches=("patch_id", "count"), area_ha=("area_ha", "sum"),
                                           capacity_mw=("capacity_mw", "sum"), generation_gwh=("generation_gwh", "sum"))
    return agg.reindex(districts).fillna(0).rename_axis("district").reset_index()
