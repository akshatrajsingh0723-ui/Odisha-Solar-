"""Rooftop sites tab: ~1 km grid of candidate roofs, largest single roofs, OSM 'known solar' flag. Owned by device A."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import model
from ui import SEQ, SERIES, fmt, get_data

ROOF_METRICS = {
    "potential_kwp": ("Rooftop potential (kWp)", ":,.0f"),
    "home_roofs": ("Home-size candidate roofs", ":,.0f"),
    "roofs_per_km2": ("Candidate roofs per km²", ":,.0f"),
}


@st.cache_data(max_entries=4)  # bounded: Render free tier has 512 MB
def roof_cells(params: dict, district: str) -> pd.DataFrame:
    return model.rooftop_cells(get_data(), model.Params(**params), district)


@st.cache_data(max_entries=16)  # bounded: Render free tier has 512 MB
def roof_list(params: dict, district: str) -> pd.DataFrame:
    return model.big_roofs(get_data(), model.Params(**params), district)


def render(data: dict, df: pd.DataFrame, params: dict) -> None:
    meta = data["meta"]
    home_max, big_min = params["home_max_m2"], params["big_roof_min_m2"]
    st.markdown(
        "**Where in a district could rooftop panels go?** Each square is a grid cell of about 1 km. It counts the candidate "
        "roofs (same size and confidence filters as the rest of the app) and the panels they could hold. Dots are the "
        "largest single roofs, which suit schools, offices, hospitals and sheds.")
    gm, osm_meta = meta["rooftop_grid"], meta["osm_solar"]
    rc = st.columns([2, 1])
    rank_of = df.set_index("district")["priority_rank"]
    dsel = rc[0].selectbox("District (in priority order)", df["district"].tolist(), key="roof_district",
                           format_func=lambda d: f"{d} (priority rank {int(rank_of[d])})")
    rmetric = rc[1].selectbox("Colour cells by", list(ROOF_METRICS), format_func=lambda k: ROOF_METRICS[k][0],
                              key="roof_metric")
    cells = roof_cells(params, dsel)
    roofs = roof_list(params, dsel)
    unknown = roofs[~roofs["known_solar_osm"]]
    osm_d = data["osm_solar"][data["osm_solar"]["district"] == dsel]

    k = st.columns(4)
    k[0].metric("Candidate rooftops", fmt(cells["candidates"].sum()),
                help=f"Home-size (under {home_max} m²): {cells['home_roofs'].sum():,.0f}; larger: {cells['larger_roofs'].sum():,.0f}")
    k[1].metric("Rooftop potential", f"{cells['potential_kwp'].sum()/1000:,.0f} MW",
                help=f"{cells['potential_mwh'].sum()/1000:,.0f} GWh/year. Upper bound: roof material and shading are not in the data.")
    k[2].metric(f"Large roofs listed (≥ {big_min:,} m²)", f"{len(roofs):,}",
                help=f"{len(unknown):,} have no solar mapped in OpenStreetMap; together {unknown['system_kwp'].sum()/1000:,.1f} MWp.")
    k[3].metric("Solar features mapped in OSM", f"{len(osm_d):,}",
                help=f"All of Odisha: {osm_meta['features']} features in OpenStreetMap ({osm_meta['as_on']}), "
                     f"against {meta['tracker']['installs']:,} PM Surya Ghar installations.")

    rlabel, rfmt = ROOF_METRICS[rmetric]
    hi = float(cells[rmetric].quantile(0.98)) if len(cells) else 1.0
    rm = px.choropleth_map(
        cells, geojson=model.cells_geojson(cells, gm), locations="cell_id", color=rmetric,
        color_continuous_scale=SEQ, range_color=(0, max(hi, 1.0)), map_style="carto-positron",
        center={"lat": float(cells["lat"].mean()), "lon": float(cells["lon"].mean())}, zoom=8, opacity=0.75,
        hover_data={"cell_id": False, "candidates": ":,", "home_roofs": ":,.0f", "larger_roofs": ":,.0f",
                    "potential_kwp": ":,.0f", "osm_solar_mapped": True},
        labels={"candidates": "Candidate roofs", "home_roofs": "Home-size roofs", "larger_roofs": "Larger roofs",
                "potential_kwp": "Potential kWp", "roofs_per_km2": "Roofs per km²", "osm_solar_mapped": "Solar mapped in OSM"},
    )
    rm.update_traces(marker_line_width=0)
    if len(unknown):
        rm.add_trace(go.Scattermap(
            lat=unknown["lat"], lon=unknown["lon"], mode="markers", name="Large roof, no solar mapped",
            marker=dict(size=(unknown["system_kwp"] ** 0.5).clip(5, 22), color=SERIES["applications"], opacity=0.9),
            customdata=unknown[["area_in_meters", "system_kwp", "rank_in_district"]],
            hovertemplate="Large roof #%{customdata[2]}<br>%{customdata[0]:,.0f} m² roof<br>"
                          "about %{customdata[1]:,.0f} kWp<extra></extra>"))
    if len(osm_d):
        rm.add_trace(go.Scattermap(
            lat=osm_d["lat"], lon=osm_d["lon"], mode="markers", name="Solar mapped in OpenStreetMap",
            marker=dict(size=7, color=SERIES["official"]), customdata=osm_d[["kind"]],
            hovertemplate="OSM solar (%{customdata[0]})<extra></extra>"))
    rm.update_layout(height=620, margin=dict(l=0, r=0, t=0, b=0), legend=dict(orientation="h", y=0.01, x=0.01),
                     coloraxis_colorbar=dict(title=rlabel, thickness=12))
    st.plotly_chart(rm, width="stretch", theme="streamlit")
    st.caption(f"Cells: {gm['grid_deg']}° grid (about 1.1 km). Footprints: Google-Microsoft Open Buildings by VIDA (ODbL). "
               "Solar: © OpenStreetMap contributors (ODbL). Basemap © OpenStreetMap contributors, © CARTO.")
    st.warning(
        f"**'No solar mapped' does not mean 'no panels'.** OpenStreetMap volunteers have mapped only {osm_meta['features']} "
        f"solar features in all of Odisha, while {meta['tracker']['installs']:,} PM Surya Ghar systems are installed "
        "(third-party tracker). Most roofs that already have panels are therefore unmarked. Use this as a lead list, "
        "and check a site on imagery or in person before any outreach (measured hit rates: Methods & data → Validation).", icon="⚠️")

    st.markdown("#### Densest clusters of home-size roofs")
    st.caption("Cells with the most home-size candidate roofs: places where one awareness camp or vendor visit reaches the most households.")
    top_cells = cells.nlargest(15, "home_roofs").copy()
    top_cells["map"] = [f"https://www.openstreetmap.org/?mlat={la:.5f}&mlon={lo:.5f}#map=15/{la:.5f}/{lo:.5f}"
                        for la, lo in zip(top_cells["lat"], top_cells["lon"])]
    st.dataframe(
        top_cells[["lat", "lon", "home_roofs", "larger_roofs", "potential_kwp", "osm_solar_mapped", "map"]],
        hide_index=True, width="stretch",
        column_config={
            "lat": st.column_config.NumberColumn("Cell centre lat", format="%.4f"),
            "lon": st.column_config.NumberColumn("Cell centre lon", format="%.4f"),
            "home_roofs": st.column_config.NumberColumn("Home-size roofs", format="localized"),
            "larger_roofs": st.column_config.NumberColumn("Larger roofs", format="localized"),
            "potential_kwp": st.column_config.NumberColumn("Potential kWp", format="%.0f"),
            "osm_solar_mapped": st.column_config.NumberColumn("Solar mapped (OSM)"),
            "map": st.column_config.LinkColumn("Map", display_text="open"),
        })

    st.markdown(f"#### Largest roofs (≥ {big_min:,} m²)")
    st.caption("Single large roofs, ranked by size. System size = roof area × usable share ÷ area per kWp (sidebar). "
               "Very large outlines can be factory sheds or several buildings detected as one, so check them on imagery.")
    roofs_out = roofs.assign(map=[f"https://www.openstreetmap.org/?mlat={la:.6f}&mlon={lo:.6f}#map=19/{la:.6f}/{lo:.6f}"
                                  for la, lo in zip(roofs["lat"], roofs["lon"])])
    st.dataframe(
        roofs_out[["rank_in_district", "area_in_meters", "system_kwp", "generation_mwh", "known_solar_osm",
                   "bf_source", "confidence", "lat", "lon", "map"]],
        hide_index=True, width="stretch", height=380,
        column_config={
            "rank_in_district": st.column_config.NumberColumn("Rank"),
            "area_in_meters": st.column_config.NumberColumn("Roof m²", format="%.0f"),
            "system_kwp": st.column_config.NumberColumn("System kWp", format="%.0f"),
            "generation_mwh": st.column_config.NumberColumn("MWh/year", format="%.0f"),
            "known_solar_osm": st.column_config.CheckboxColumn("Solar mapped (OSM)"),
            "bf_source": st.column_config.TextColumn("Footprint source"),
            "confidence": st.column_config.NumberColumn("Confidence", format="%.2f"),
            "lat": st.column_config.NumberColumn("Lat", format="%.5f"),
            "lon": st.column_config.NumberColumn("Lon", format="%.5f"),
            "map": st.column_config.LinkColumn("Map", display_text="open"),
        })
    dl = st.columns(2)
    dl[0].download_button("Download large roofs (CSV)", roofs_out.to_csv(index=False).encode(),
                          f"large_roofs_{dsel}.csv", "text/csv", key="dl_roofs")
    dl[1].download_button("Download grid cells (CSV)", cells.to_csv(index=False).encode(),
                          f"rooftop_cells_{dsel}.csv", "text/csv", key="dl_cells")
    st.caption("Downloads are derived from ODbL data: keep the ODbL licence and the attribution above when sharing them.")
