"""Site analysis: where could solar go around one point in Odisha? Pure functions (no Streamlit), so they can be tested.

Given a point and a radius, it gathers what the app's data say about that circle:
  rooftops   grid cells (about 1 km) whose centre lies in the circle: candidate roofs, home-size vs larger, potential
  large roofs  listed large roofs (the 300 largest >= the size cut per district) inside the circle
  OSM solar  solar features mapped in OpenStreetMap inside the circle (a tiny share of real installations)
  farms      solar farm screening patches (if the farm layer is present) whose centre lies in the circle,
             before and after the sidebar filters, plus the nearest OSM substation
Rooftop MW and farm MW are reported separately and never added together.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import model

EARTH_R_KM = 6371.0088
MAX_RADIUS_KM = 25.0


def haversine_km(lat0: float, lon0: float, lat, lon) -> np.ndarray:
    """Great-circle distance (km) from one point to many."""
    la0, lo0 = np.radians(lat0), np.radians(lon0)
    la, lo = np.radians(np.asarray(lat, dtype=float)), np.radians(np.asarray(lon, dtype=float))
    a = np.sin((la - la0) / 2) ** 2 + np.cos(la0) * np.cos(la) * np.sin((lo - lo0) / 2) ** 2
    return 2 * EARTH_R_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def _ring_contains(ring, x: float, y: float) -> bool:
    """Even-odd ray casting for one linear ring [[lon, lat], ...]."""
    r = np.asarray(ring, dtype=float)
    xs, ys = r[:, 0], r[:, 1]
    xj, yj = np.roll(xs, 1), np.roll(ys, 1)
    cross = (ys > y) != (yj > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xint = (xj - xs) * (y - ys) / (yj - ys) + xs
    return bool(np.count_nonzero(cross & (x < xint)) % 2)


def _polygon_contains(poly, x: float, y: float) -> bool:
    return _ring_contains(poly[0], x, y) and not any(_ring_contains(h, x, y) for h in poly[1:])


def locate_district(geojson: dict, lat: float, lon: float) -> str | None:
    """Census-2011 district containing the point, or None outside Odisha (app's simplified boundaries)."""
    for f in geojson["features"]:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for poly in polys:
            ring = np.asarray(poly[0], dtype=float)
            if not (ring[:, 0].min() <= lon <= ring[:, 0].max() and ring[:, 1].min() <= lat <= ring[:, 1].max()):
                continue
            if _polygon_contains(poly, lon, lat):
                return f["properties"]["district"]
    return None


def cells_in_circle(gm: dict, lat: float, lon: float, r_km: float) -> np.ndarray:
    """Grid cell ids (iy * 1000 + ix) whose centre lies within r_km of the point."""
    d = gm["grid_deg"]
    dlat = r_km / 111.32 + d
    dlon = r_km / (111.32 * max(np.cos(np.radians(lat)), 0.1)) + d
    ix = np.arange(int(np.floor((lon - dlon - gm["lon0"]) / d)), int(np.floor((lon + dlon - gm["lon0"]) / d)) + 1)
    iy = np.arange(int(np.floor((lat - dlat - gm["lat0"]) / d)), int(np.floor((lat + dlat - gm["lat0"]) / d)) + 1)
    ix, iy = ix[(ix >= 0) & (ix < 1000)], iy[iy >= 0]
    gx, gy = np.meshgrid(ix, iy)
    clon, clat = gm["lon0"] + (gx.ravel() + 0.5) * d, gm["lat0"] + (gy.ravel() + 0.5) * d
    keep = haversine_km(lat, lon, clat, clon) <= r_km
    return (gy.ravel() * 1000 + gx.ravel())[keep].astype("int64")


def circle_lonlat(lat: float, lon: float, r_km: float, n: int = 96) -> tuple[list, list]:
    """Outline of the circle (for a map line)."""
    t = np.linspace(0, 2 * np.pi, n)
    dlat = (r_km / EARTH_R_KM) * np.degrees(1) * np.sin(t)
    dlon = (r_km / EARTH_R_KM) * np.degrees(1) * np.cos(t) / max(np.cos(np.radians(lat)), 0.1)
    return list(lon + dlon), list(lat + dlat)


def analyse_area(data: dict, p: model.Params, lat: float, lon: float, r_km: float,
                 farm_all: pd.DataFrame | None = None, farm_screened: pd.DataFrame | None = None,
                 substations: pd.DataFrame | None = None) -> dict:
    """Everything the app's data say about the circle. Returns {"ok": False, "reason": ...} outside Odisha.

    farm_all: every shipped farm patch for the selected land basis (no sidebar filter); farm_screened: the same after
    farms.screen() with the sidebar settings (has capacity_mw, generation_gwh). Both optional (farm layer absent)."""
    lat, lon, r_km = float(lat), float(lon), float(r_km)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or not np.isfinite([lat, lon, r_km]).all():
        return {"ok": False, "reason": "Those coordinates are not valid latitude and longitude."}
    if not 0.5 <= r_km <= MAX_RADIUS_KM:
        return {"ok": False, "reason": f"The radius must be between 0.5 and {MAX_RADIUS_KM:.0f} km."}
    district = locate_district(data["geojson"], lat, lon)
    if district is None:
        return {"ok": False, "reason": "This point is outside Odisha. The data in this app cover Odisha's 30 districts only."}

    gm = data["meta"]["rooftop_grid"]
    ids = cells_in_circle(gm, lat, lon, r_km)
    cells = model.rooftop_cells(data, p, cell_ids=ids)
    cells["dist_km"] = haversine_km(lat, lon, cells["lat"], cells["lon"])
    ghi = float(data["solar"].set_index("district")["ghi_kwh_m2_day"][district])

    big = model.big_roofs(data, p)
    big = big.assign(dist_km=haversine_km(lat, lon, big["lat"], big["lon"]))
    big = big[big["dist_km"] <= r_km].sort_values("area_in_meters", ascending=False).reset_index(drop=True)

    osm = data["osm_solar"]
    osm = osm.assign(dist_km=haversine_km(lat, lon, osm["lat"], osm["lon"]))
    osm = osm[osm["dist_km"] <= r_km].reset_index(drop=True)

    out = {
        "ok": True, "lat": lat, "lon": lon, "r_km": r_km, "district": district,
        "districts_in_circle": sorted(cells["district"].unique().tolist()),
        "circle_km2": float(np.pi * r_km ** 2),
        "ghi": ghi, "yield_kwh_per_kwp": ghi * 365 * p.performance_ratio,
        "cells": cells, "big": big, "osm": osm,
        "roofs": {
            "candidates": int(cells["candidates"].sum()),
            "home": int(cells["home_roofs"].sum()),
            "larger": int(cells["larger_roofs"].sum()),
            "roof_area_m2": float(cells["roof_area_m2"].sum()),
            "potential_mw": float(cells["potential_kwp"].sum() / 1000),
            "potential_gwh": float(cells["potential_mwh"].sum() / 1000),
        },
        "farm_layer": farm_all is not None,
    }
    if farm_all is not None:
        fa = farm_all.assign(dist_km=haversine_km(lat, lon, farm_all["lat"], farm_all["lon"]))
        fa = fa[fa["dist_km"] <= r_km]
        fs = pd.DataFrame(columns=list(fa.columns) + ["capacity_mw", "generation_gwh"])
        if farm_screened is not None and len(farm_screened):
            fs = farm_screened.assign(dist_km=haversine_km(lat, lon, farm_screened["lat"], farm_screened["lon"]))
            fs = fs[fs["dist_km"] <= r_km].sort_values("area_ha", ascending=False).reset_index(drop=True)
        out["farms_all"], out["farms"] = fa.reset_index(drop=True), fs
        out["farm"] = {"patches_any": int(len(fa)), "area_any_ha": float(fa["area_ha"].sum()),
                       "patches": int(len(fs)), "area_ha": float(fs["area_ha"].sum()),
                       "mw": float(fs["capacity_mw"].sum()) if len(fs) else 0.0,
                       "gwh": float(fs["generation_gwh"].sum()) if len(fs) else 0.0}
    if substations is not None and len(substations):
        d = haversine_km(lat, lon, substations["lat"], substations["lon"])
        i = int(np.argmin(d))
        row = substations.iloc[i]
        out["substation"] = {"dist_km": float(d[i]), "name": str(row.get("name", "") or ""), "kv": row.get("kv"),
                             "lat": float(row["lat"]), "lon": float(row["lon"])}
    out["verdict"] = verdict(out)
    return out


def _n(k: int, one: str, many: str) -> str:
    return f"{k:,} {one if k == 1 else many}"


def verdict(a: dict) -> list[tuple[str, str]]:
    """Plain-language findings as (kind, text); kind is 'good', 'info' or 'warn'. Rooftop and farm numbers stay separate."""
    v: list[tuple[str, str]] = []
    r = a["roofs"]
    if r["candidates"]:
        v.append(("good", f"**Rooftops:** {r['candidates']:,} candidate roofs ({r['home']:,} home-size, {r['larger']:,} larger) "
                          f"could hold up to about **{r['potential_mw']:,.1f} MW** ({r['potential_gwh']:,.1f} GWh a year). "
                          "This is an upper bound: roof material, shading and strength are not in the data."))
    else:
        v.append(("info", "**Rooftops:** no candidate roofs in the data for this circle (or it is too small to hold a grid cell centre)."))
    n_big = len(a["big"])
    if n_big:
        free = int((~a["big"]["known_solar_osm"]).sum())
        v.append(("good", f"**Large roofs:** {_n(n_big, 'listed large roof is', 'listed large roofs are')} in the circle "
                          f"({free:,} with no solar mapped in OpenStreetMap). Good first calls: schools, offices, sheds."))
    else:
        v.append(("info", "**Large roofs:** none of the listed large roofs is in this circle. The list keeps only the 300 "
                          "largest per district, so smaller large roofs here are not shown individually."))
    if a.get("farm_layer"):
        f = a["farm"]
        if f["patches"]:
            v.append(("good", f"**Ground-mounted (separate from rooftops):** {_n(f['patches'], 'open-land patch passes', 'open-land patches pass')} the "
                              f"sidebar filters, {f['area_ha']:,.0f} ha, indicative **{f['mw']:,.0f} MW**. Screening "
                              "candidates only: ownership and current use are unknown."))
        elif f["patches_any"]:
            v.append(("info", f"**Ground-mounted:** {_n(f['patches_any'], 'open-land patch lies', 'open-land patches lie')} in the circle, but none passes "
                              "the current sidebar filters (slope, substation distance, protected areas, size)."))
        else:
            v.append(("info", "**Ground-mounted:** no open-land patch of 20 ha or more has its centre in this circle."))
    s = a.get("substation")
    if s:
        kv = f", {s['kv']} kV" if s.get("kv") not in (None, "", "nan") and pd.notna(s.get("kv")) else ""
        v.append(("info", f"**Grid:** nearest substation mapped in OpenStreetMap is {s['dist_km']:,.1f} km away{kv}. "
                          "OSM maps few 33/11 kV substations, so a closer one may exist."))
    if len(a["districts_in_circle"]) > 1:
        v.append(("info", "The circle crosses a district boundary: " + ", ".join(a["districts_in_circle"]) + "."))
    v.append(("warn", f"**Mapped solar:** {_n(len(a['osm']), 'solar feature is', 'solar features are')} mapped in OpenStreetMap here. "
                      "'No solar mapped' does not mean 'no panels': most installations are not mapped."))
    return v
