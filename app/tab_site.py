"""Site analysis tab: choose any point in Odisha (tap the map, search a place, or type coordinates), press Analyse, and see
where solar could go within a radius: rooftops, the large-roof list, open land for ground-mounted plants, the grid and
the solar resource. All numbers come from the same data and sidebar settings as the other tabs (app/site_analysis.py)."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import model
import site_analysis as sa
from site_picker import site_picker
from ui import SEQ, SERIES, fmt, get_data

ICON = {"good": "✅", "info": "ℹ️", "warn": "⚠️"}


def _farm_inputs(farm_params: dict | None, performance_ratio: float):
    if farm_params is None:
        return None, None, None
    import tab_farms  # only when the farm layer is installed
    fd = tab_farms.farm_data()
    patches = fd["patches"]
    return (patches[patches["land_basis"] == farm_params["land_basis"]], tab_farms.screened(farm_params, performance_ratio),
            fd["substations"])


@st.cache_data(max_entries=24, show_spinner=False)  # bounded: Render free tier has 512 MB
def analysed(params: dict, farm_params: dict | None, lat: float, lon: float, r_km: float) -> dict:
    fa, fs, subs = _farm_inputs(farm_params, params["performance_ratio"])
    return sa.analyse_area(get_data(), model.Params(**params), lat, lon, r_km, fa, fs, subs)


def _zoom(r_km: float) -> float:
    return float(np.clip(12.6 - np.log2(max(r_km, 0.5)), 6, 15))


def _map(a: dict) -> go.Figure:
    gm = get_data()["meta"]["rooftop_grid"]
    cells = a["cells"]
    fig = go.Figure()
    if len(cells):
        hi = float(cells["candidates"].quantile(0.98)) or 1.0
        fig.add_trace(go.Choroplethmap(
            geojson=model.cells_geojson(cells, gm), locations=cells["cell_id"], z=cells["candidates"],
            colorscale=[[i / (len(SEQ) - 1), c] for i, c in enumerate(SEQ)], zmin=0, zmax=hi, marker_opacity=0.7,
            marker_line_width=0, name="Candidate roofs per cell", colorbar=dict(title="Roofs per cell", thickness=12),
            customdata=cells[["home_roofs", "larger_roofs", "potential_kwp"]],
            hovertemplate="%{z:,} candidate roofs<br>%{customdata[0]:,.0f} home-size, %{customdata[1]:,.0f} larger<br>"
                          "about %{customdata[2]:,.0f} kWp<extra></extra>"))
    clon, clat = sa.circle_lonlat(a["lat"], a["lon"], a["r_km"])
    fig.add_trace(go.Scattermap(lon=clon, lat=clat, mode="lines", line=dict(color=SERIES["applications"], width=3),
                                name=f"{a['r_km']:g} km radius", hoverinfo="skip"))
    farms = a.get("farms")
    if farms is not None and len(farms):
        fig.add_trace(go.Scattermap(
            lat=farms["lat"], lon=farms["lon"], mode="markers", name="Open-land patch (passes filters)",
            marker=dict(size=(farms["area_ha"] ** 0.5 * 1.6).clip(7, 30), color="#6aa65c", opacity=0.85),
            customdata=farms[["area_ha", "capacity_mw", "slope_p90_pct", "dist_substation_km"]],
            hovertemplate="Open land: %{customdata[0]:,.0f} ha, about %{customdata[1]:,.0f} MW<br>"
                          "slope p90 %{customdata[2]:.1f}%, substation %{customdata[3]:.1f} km<extra></extra>"))
    big = a["big"]
    if len(big):
        fig.add_trace(go.Scattermap(
            lat=big["lat"], lon=big["lon"], mode="markers", name="Large roof (listed)",
            marker=dict(size=(big["system_kwp"] ** 0.5).clip(6, 22), color=SERIES["applications"], opacity=0.9),
            customdata=big[["area_in_meters", "system_kwp"]],
            hovertemplate="Large roof: %{customdata[0]:,.0f} m², about %{customdata[1]:,.0f} kWp<extra></extra>"))
    if len(a["osm"]):
        fig.add_trace(go.Scattermap(lat=a["osm"]["lat"], lon=a["osm"]["lon"], mode="markers", name="Solar mapped in OSM",
                                    marker=dict(size=8, color=SERIES["official"]), hovertemplate="OSM solar<extra></extra>"))
    s = a.get("substation")
    if s:
        fig.add_trace(go.Scattermap(lat=[s["lat"]], lon=[s["lon"]], mode="markers", name="Nearest OSM substation",
                                    marker=dict(size=12, color="#7a8577"),
                                    hovertemplate=f"Substation {s['name'] or ''} ({s['dist_km']:.1f} km)<extra></extra>"))
    fig.add_trace(go.Scattermap(lat=[a["lat"]], lon=[a["lon"]], mode="markers", name="Chosen point",
                                marker=dict(size=14, color="#1d2b1f"), hovertemplate="Chosen point<extra></extra>"))
    fig.update_layout(map=dict(style="carto-positron", center=dict(lat=a["lat"], lon=a["lon"]), zoom=_zoom(a["r_km"])),
                      height=560, margin=dict(l=0, r=0, t=0, b=0), legend=dict(orientation="h", y=0.01, x=0.01,
                      bgcolor="rgba(255,255,255,0.85)"))
    return fig


def _link(lat: float, lon: float, z: int) -> str:
    return f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map={z}/{lat:.6f}/{lon:.6f}"


def _results(a: dict, pick: dict, farm_shown: bool) -> None:
    name = pick.get("name") or f"{a['lat']:.4f}, {a['lon']:.4f}"
    st.markdown(f"### Where solar could go: {name}")
    st.caption(f"{a['r_km']:g} km radius ({a['circle_km2']:,.0f} km²) around {a['lat']:.5f} °N, {a['lon']:.5f} °E · "
               f"{a['district']} district · same sidebar settings as the other tabs.")
    r, f = a["roofs"], a.get("farm")
    k = st.columns(5 if farm_shown else 4)
    k[0].metric("Candidate rooftops", fmt(r["candidates"]),
                help=f"{r['home']:,} home-size and {r['larger']:,} larger roofs in grid cells whose centre is in the circle.")
    k[1].metric("Rooftop potential", f"{r['potential_mw']:,.1f} MW",
                help=f"{r['potential_gwh']:,.1f} GWh a year. Upper bound: roof material, shading and strength are not in the data.")
    k[2].metric("Large roofs listed", f"{len(a['big']):,}",
                help="Only the 300 largest roofs per district are listed individually.")
    if farm_shown:
        k[3].metric("Solar farm land (separate)", f"{f['mw']:,.0f} MW",
                    help=f"{f['patches']:,} patches ({f['area_ha']:,.0f} ha) pass the farm filters; {f['patches_any']:,} open-land "
                         "patches of 20 ha or more lie in the circle. Separate from rooftops: never add the two.")
    k[-1].metric("Yield, kWh per kWp a year", f"{a['yield_kwh_per_kwp']:,.0f}",
                 help=f"A year, from the district's NASA POWER GHI ({a['ghi']:.2f} kWh/m²/day) × 365 × performance ratio.")

    st.markdown("\n".join(f"- {ICON[kind]} {text}" for kind, text in a["verdict"]))
    st.plotly_chart(_map(a), width="stretch", key="site_map")
    st.caption("Cells: about 1.1 km grid of candidate roofs (Google-Microsoft Open Buildings by VIDA, ODbL). Solar, substations: "
               "© OpenStreetMap contributors (ODbL). Open land: ESA WorldCover 2021 (CC BY 4.0) and Copernicus DEM. "
               "Basemap © OpenStreetMap contributors, © CARTO.")

    cols = st.columns(2) if farm_shown else [st.container()]
    with cols[0]:
        st.markdown("#### Large roofs in the circle")
        big = a["big"]
        if len(big):
            b = big.head(50).assign(map=[_link(la, lo, 19) for la, lo in zip(big.head(50)["lat"], big.head(50)["lon"])])
            st.dataframe(b[["area_in_meters", "system_kwp", "generation_mwh", "known_solar_osm", "dist_km", "map"]],
                         hide_index=True, width="stretch", height=320, column_config={
                             "area_in_meters": st.column_config.NumberColumn("Roof m²", format="%.0f"),
                             "system_kwp": st.column_config.NumberColumn("System kWp", format="%.0f"),
                             "generation_mwh": st.column_config.NumberColumn("MWh/year", format="%.0f"),
                             "known_solar_osm": st.column_config.CheckboxColumn("Solar mapped (OSM)"),
                             "dist_km": st.column_config.NumberColumn("km from point", format="%.1f"),
                             "map": st.column_config.LinkColumn("Map", display_text="open")})
        else:
            st.caption("None of the listed large roofs (the 300 largest per district) is inside this circle.")
    if farm_shown:
        with cols[1]:
            st.markdown("#### Open land for ground-mounted solar")
            fm = a["farms"]
            if len(fm):
                t = fm.head(50).assign(map=[_link(la, lo, 15) for la, lo in zip(fm.head(50)["lat"], fm.head(50)["lon"])])
                st.dataframe(t[["area_ha", "capacity_mw", "slope_p90_pct", "dist_substation_km", "in_protected", "dist_km", "map"]],
                             hide_index=True, width="stretch", height=320, column_config={
                                 "area_ha": st.column_config.NumberColumn("Area ha", format="%.0f"),
                                 "capacity_mw": st.column_config.NumberColumn("Indicative MW", format="%.0f"),
                                 "slope_p90_pct": st.column_config.NumberColumn("Slope p90 %", format="%.1f"),
                                 "dist_substation_km": st.column_config.NumberColumn("Substation km", format="%.1f"),
                                 "in_protected": st.column_config.CheckboxColumn("Touches protected area"),
                                 "dist_km": st.column_config.NumberColumn("km from point", format="%.1f"),
                                 "map": st.column_config.LinkColumn("Map", display_text="open")})
            else:
                st.caption("No open-land patch here passes the farm filters in the sidebar. Loosen slope or substation "
                           "distance there to see more.")
            st.warning("Land cover cannot show ownership, current use (grazing commons, fallow), legally designated forest "
                       "without trees, or Fifth Schedule status. Patches are screening candidates, not sites.", icon="⚠️")

    rows = [a["big"].assign(site_type="large_roof")[["site_type", "lat", "lon", "area_in_meters", "system_kwp", "dist_km"]]
            .rename(columns={"area_in_meters": "area_m2", "system_kwp": "capacity_kw"})]
    if farm_shown and len(a["farms"]):
        fm = a["farms"]
        rows.append(pd.DataFrame({"site_type": "open_land_patch", "lat": fm["lat"], "lon": fm["lon"],
                                  "area_m2": fm["area_ha"] * 10_000, "capacity_kw": fm["capacity_mw"] * 1000,
                                  "dist_km": fm["dist_km"]}))
    sites = pd.concat(rows, ignore_index=True)
    header = (f"# Site analysis around {a['lat']:.5f}, {a['lon']:.5f}, radius {a['r_km']:g} km. Licence: ODbL v1.0 "
              "(derived from Open Buildings by VIDA and OpenStreetMap; open land also uses ESA WorldCover CC BY 4.0 and "
              "Copernicus DEM). Screening candidates, not verified sites. Read with pandas.read_csv(path, comment='#').\n")
    st.download_button("Download the sites in this circle (CSV)", (header + sites.to_csv(index=False)).encode("utf-8"),
                       f"solar_sites_{a['lat']:.3f}_{a['lon']:.3f}_{a['r_km']:g}km.csv", "text/csv", key="site_dl")


def render(data: dict, df: pd.DataFrame, params: dict, farm_params: dict | None) -> None:
    st.markdown("**Analyse any place in Odisha.** Choose a point by tapping the map, searching a place name or typing "
                "coordinates, set a radius, and press **Analyse this area**. The app then shows where solar could go there: "
                "rooftops, the largest single roofs" + (", open land for a ground-mounted plant" if farm_params is not None else "")
                + ", the nearest mapped substation and the solar resource.")

    # A new pick from the map component (it sends a value only when Analyse is pressed).
    comp = st.session_state.get("site_picker")
    if isinstance(comp, dict) and comp.get("ts") and comp.get("ts") != st.session_state.get("_site_comp_ts"):
        st.session_state["_site_comp_ts"] = comp["ts"]
        st.session_state["site_pick"] = dict(comp)

    pick = st.session_state.get("site_pick")
    a = None
    if pick:
        a = analysed(params, farm_params, float(pick["lat"]), float(pick["lon"]), float(pick["radius_km"]))
    done_msg = None
    if pick and a is not None:
        done_msg = (f"Results for {pick.get('name', 'this point')} are below the map." if a["ok"] else a["reason"])
    site_picker(key="site_picker", done_ts=pick.get("ts") if pick else None, done_msg=done_msg,
                done_ok=bool(a and a["ok"]))

    with st.expander("Map not loading? Enter coordinates here instead"):
        c = st.columns([1, 1, 1, 1])
        lat = c[0].number_input("Latitude (°N)", 17.5, 23.0, 20.2961, 0.0001, format="%.4f", key="site_lat")
        lon = c[1].number_input("Longitude (°E)", 81.0, 88.0, 85.8245, 0.0001, format="%.4f", key="site_lon")
        rad = c[2].slider("Radius (km)", 1.0, 25.0, 5.0, 0.5, key="site_radius")
        c[3].write("")
        if c[3].button("Analyse this area", key="site_go", type="primary"):
            st.session_state["site_pick"] = {"lat": lat, "lon": lon, "radius_km": rad, "name": f"Point {lat:.4f}, {lon:.4f}",
                                             "method": "form", "ts": int(time.time() * 1000)}
            st.rerun()

    if not pick:
        st.info("No area analysed yet. Choose a point above and press **Analyse this area**.", icon="🗺️")
        return
    if not a["ok"]:
        st.warning(a["reason"], icon="⚠️")
        return
    _results(a, pick, farm_params is not None)
