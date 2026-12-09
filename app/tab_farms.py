"""Solar farm screening tab: candidate land patches for ground-mounted PV (device B). Plugged in by app/streamlit_app.py.

sidebar() -> dict   called inside `with st.sidebar:`; returns farms.FarmParams as a dict (widget keys start with farm_)
render(data, df, params, farm_params)
Farm MW is a separate metric: it is never added to rooftop potential anywhere in the app.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import farms
from ui import SEQ, SERIES, fmt, get_data

ALL = "All Odisha"


@st.cache_resource
def farm_data() -> dict:
    """Loaded once per server process and shared read-only."""
    return farms.load_farm_data()


@st.cache_data(max_entries=16)  # bounded: Render free tier has 512 MB
def screened(farm_params: dict, performance_ratio: float) -> pd.DataFrame:
    return farms.screen(farm_data()["patches"], farms.FarmParams(**farm_params), get_data()["solar"], performance_ratio)


def sidebar() -> dict:
    meta = farm_data()["meta"]
    th = meta["pipeline_thresholds"]
    floor, slope_cap = float(th["min_patch_ha"]), float(th["cell_max_slope_pct"])
    d = farms.FarmParams()
    st.subheader("Solar farm screening")
    st.caption("Ground-mounted plants on open land. A separate metric: never added to rooftop potential.")
    basis = st.radio(
        "Land basis", list(farms.LAND_BASES), key="farm_basis", format_func=farms.LAND_BASES.get,
        help="ESA WorldCover 2021 classes. 'Open' = shrubland, grassland, bare/sparse vegetation. 'Open + cropland' adds "
             "cropland: the PM-KUSUM 2019 guidelines allowed agricultural land only 'in stilt fashion' (raised panels, "
             "farming continues); the 2024 guidelines speak of 'Ground/ Stilt Mounted' plants on farmers' land. The app "
             "keeps the 2019 condition for cropland.")
    max_crop = st.slider(
        "Maximum cropland in a patch (%) · assumption", 0.0, 50.0, float(d.max_crop_share_pct), 1.0, key="farm_max_crop",
        disabled=basis == "open+crop",
        help="Share of the patch's 10 m WorldCover pixels classed as cropland. Default 10 %, a team policy choice so that "
             "candidate sites are not farmland: a 1-ha cell counts as open land when half of it is, so 99 % of open patches "
             "hold some cropland. Not used for 'Open land + cropland' (agrivoltaic). Fallow fields can still show as "
             "grassland (WorldCover Product User Manual v2.0, Table 3), so check every site on imagery.")
    min_area = st.slider(
        "Minimum patch area (ha) · assumption", floor, 500.0, max(float(d.min_area_ha), floor), 5.0, key="farm_min_area",
        help=f"Hectares of eligible land in one connected patch. Patches under {floor:g} ha are not in the app's data "
             "(3 MB file budget), so the slider starts there.")
    max_slope = st.slider(
        "Maximum slope (%, 90th percentile of the patch)", 1.0, slope_cap, float(d.max_slope_pct), 0.5, key="farm_max_slope",
        help="Default 5 %: NREL TP-6A20-87843 (2024), Table 4, excludes slope above 5 % in its 'Limited' regime and above "
             "10 % in its 'Reference' regime (US study). India: NISE (2025) adopts ≤ 10° (17.6 %) and calls < 5° (8.7 %) "
             "ideal. 90 % of the patch's 1-ha cells must be at or below this slope. Slope is from a surface model, so tree "
             "lines and villages make it look steeper.")
    max_sub = st.slider(
        "Maximum distance to a substation (km)", 1.0, 50.0, float(d.max_substation_km), 1.0, key="farm_max_sub",
        help="Default 5 km: PM-KUSUM guidelines (MNRE 2024, s.4.1(iii); same words in 2019): plants 'preferably' within a "
             "five km radius of the sub-station, a preference, not a rule. NISE (2025) uses 10 km. Substations come from "
             "OpenStreetMap, which maps few 33/11 kV substations, so the real distance is often shorter.")
    excl = st.checkbox(
        "Exclude OSM protected areas", d.exclude_protected, key="farm_excl_protected",
        help="Drops patches that touch a protected area or nature reserve mapped in OpenStreetMap. Policy choice. "
             "OSM coverage is incomplete, and reserved forests are mostly not mapped.")
    min_plant = st.slider(
        "Keep away from existing solar plants (km) · assumption", 0.0, 10.0, float(d.min_dist_solar_plant_km), 0.5,
        key="farm_min_plant",
        help="Distance from the patch to the centre point of a solar plant mapped in OpenStreetMap, so built sites are not re-proposed.")
    ha_mw = st.slider(
        "Land per MW (ha)", 1.0, 3.0, float(d.ha_per_mw), 0.01, key="farm_ha_per_mw",
        help="Default 1.62 ha = 4 acres: MNRE reply in Lok Sabha (PIB, 20 Jul 2023), 'an average of four acres of land is "
             "required to set up 1 MW capacity'. PM-KUSUM 2024 says 'around 4-5 acres' (up to 2.02 ha); the 2014 solar park "
             "scheme asks for at least 5 acres per MW.")
    return farms.FarmParams(min_area_ha=float(min_area), max_slope_pct=float(max_slope), max_substation_km=float(max_sub),
                            land_basis=basis, max_crop_share_pct=float(max_crop), exclude_protected=bool(excl),
                            min_dist_solar_plant_km=float(min_plant), ha_per_mw=float(ha_mw)).as_dict()


OSM = "[OpenStreetMap](https://www.openstreetmap.org/copyright)"


def _attribution(meta: dict) -> None:
    src = meta["sources"]
    wc, dem = src["worldcover"], src["dem"]
    st.caption(f"Land cover: {wc['attribution']} ([{wc['licence']}]({wc['licence_url']}); [dataset]({wc['url']})), "
               f"aggregated to 1-ha cells. Slope: {dem['notice']}. "
               f"Substations, power lines, water, protected areas and existing plants: © {OSM} contributors "
               "([ODbL](https://opendatacommons.org/licenses/odbl/1-0/)); spotted an error? "
               "[Fix the map](https://www.openstreetmap.org/fixthemap). District boundaries: DataMeet Census 2011 (CC BY 4.0). "
               f"Basemap © {OSM} contributors, © CARTO. Neither ESA nor the Copernicus programme endorses this tool.")
    st.caption(f"Copernicus DEM: {dem['disclaimer']}")


def _csv_with_notice(scr: pd.DataFrame, meta: dict, basis: str) -> bytes:
    """The download carries its licence and notices inside the file (ODbL 4.2(b); Copernicus DEM licence Art. 6(c)).
    Lines start with '#': read with pandas.read_csv(path, comment='#')."""
    lic, src = meta["licence"], meta["sources"]
    head = [
        "Odisha solar farm screening candidates (land-cover screening only, NOT sites). " + farms.CAVEAT,
        f"Land basis: {farms.LAND_BASES[basis]}."
        + (" capacity_mw on cropland is agrivoltaic (stilt-mounted, farming continues underneath) only: it is not ordinary "
           "ground-mounted capacity and must not be summed as if all this farmland could be covered." if basis == "open+crop" else "")
        + " Farm MW is a separate metric: never add it to rooftop potential.",
        f"Licence: {lic['licence']}: https://opendatacommons.org/licenses/odbl/1-0/ . {lic['contains']}",
        f"Contains information from OpenStreetMap ({src['osm_power']['osm_base'][:10]}), © OpenStreetMap contributors, "
        "made available under the Open Database License: https://www.openstreetmap.org/copyright",
        f"{src['worldcover']['attribution']}. Dataset: {src['worldcover']['citation']} Licence CC BY 4.0. Modified: "
        f"{src['worldcover']['modification']}",
        f"Slope: {src['dem']['notice']}. {src['dem']['disclaimer']}",
        f"Built {meta['built']}. Columns and method: app/data/farm_meta.json in the project. Not legal advice: {lic['caveat']}",
    ]
    return ("".join(f"# {h}\n" for h in head) + scr.to_csv(index=False)).encode()


def render(data: dict, df: pd.DataFrame, params: dict, farm_params: dict) -> None:
    fp = farms.FarmParams(**farm_params)
    fd = farm_data()
    meta, subs = fd["meta"], fd["substations"]
    th = meta["pipeline_thresholds"]
    allscr = screened(farm_params, params["performance_ratio"])
    st.markdown(
        "**Where could a ground-mounted solar plant go?** Each dot is a patch of connected land that satellite land cover "
        "(ESA WorldCover 2021, 10 m) shows as open: shrubland, grassland or bare ground"
        + (" — or cropland" if fp.land_basis == "open+crop" else "")
        + ". The sidebar filters it by cropland share, size, slope, distance to the grid and protected areas. "
          "This is a separate layer: farm MW is **never added** to rooftop potential.")
    if fp.land_basis == "open+crop":
        st.info("**Agrivoltaic (stilt) only.** This basis includes cropland. The PM-KUSUM 2019 guidelines allowed agricultural "
                "land only in stilt fashion (raised panels, farming continues underneath). Do not read these MW as ordinary "
                "ground-mounted capacity, and do not add them up as if all this farmland could be covered. Farmland is "
                f"mostly one continuous area, so most rows here are {meta['pipeline_thresholds']['split_block_km']:.0f} km grid "
                "squares cut out of it, not separate fields.", icon="🌾")
    st.warning(f"**Screening candidates, not sites.** {farms.CAVEAT} Check every patch on imagery, in land records "
               "(Bhulekh) and with the Revenue and Forest departments before any outreach.", icon="⚠️")

    rank_of = df.set_index("district")["priority_rank"]
    dsel = st.selectbox("District (in rooftop priority order)", [ALL] + df["district"].tolist(), key="farm_district",
                        format_func=lambda x: x if x == ALL else f"{x} (rooftop priority rank {int(rank_of[x])})")
    scr = allscr if dsel == ALL else allscr[allscr["district"] == dsel]

    k = st.columns(4)
    k[0].metric("Candidate patches", f"{len(scr):,}", help=farms.CAVEAT)
    k[1].metric("Eligible land", fmt(scr["area_ha"].sum(), " ha"),
                help="Hectares of WorldCover pixels of the chosen classes inside the patches (tree, water and built-up pixels "
                     "never count). " + farms.CAVEAT)
    k[2].metric("Indicative capacity", f"{scr['capacity_mw'].sum():,.0f} MW",
                help=f"Area ÷ {fp.ha_per_mw:.2f} ha per MW. Separate from rooftop potential: never add the two. " + farms.CAVEAT)
    k[3].metric("Indicative generation", f"{scr['generation_gwh'].sum():,.0f} GWh/yr",
                help=f"MW × district GHI × 365 × performance ratio ({params['performance_ratio']:.2f}, rooftop sidebar). "
                     "Horizontal irradiance, so tilt gain is ignored. " + farms.CAVEAT)
    st.caption("⚠️ Every number on this tab is land-cover screening only. " + farms.CAVEAT
               + (" Basis: agrivoltaic (stilt) only." if fp.land_basis == "open+crop" else ""))

    # ---------------- map ----------------
    if dsel == ALL:
        center, zoom = {"lat": 20.5, "lon": 84.4}, 5.6
        box = None
    else:
        sol = data["solar"].set_index("district").loc[dsel]
        pts = scr if len(scr) else pd.DataFrame({"lat": [sol["lat"]], "lon": [sol["lon"]]})
        center, zoom = {"lat": float(pts["lat"].mean()), "lon": float(pts["lon"].mean())}, 8
        box = (pts["lon"].min() - 0.6, pts["lon"].max() + 0.6, pts["lat"].min() - 0.6, pts["lat"].max() + 0.6)
    fig = go.Figure()
    if len(scr):
        fig.add_trace(go.Scattermap(
            lat=scr["lat"], lon=scr["lon"], mode="markers", name="Candidate patch (dot size = area)",
            marker=dict(size=np.clip(np.sqrt(scr["area_ha"]) * 1.2, 5, 30), color=SEQ[6], opacity=0.75),
            customdata=scr[["area_ha", "capacity_mw", "slope_p90_pct", "dist_substation_km", "dist_line_km", "district"]],
            hovertemplate="%{customdata[5]}<br>%{customdata[0]:,.0f} ha eligible · about %{customdata[1]:,.1f} MW<br>"
                          "slope (p90) %{customdata[2]:.1f} %<br>substation %{customdata[3]:.1f} km · line %{customdata[4]:.1f} km"
                          "<br>Screening candidate only<extra></extra>"))
    s = subs if box is None else subs[subs["lon"].between(box[0], box[1]) & subs["lat"].between(box[2], box[3])]
    if len(s):
        fig.add_trace(go.Scattermap(
            lat=s["lat"], lon=s["lon"], mode="markers", name="Substation (OSM)",
            marker=dict(size=8, color=SERIES["official"]),
            customdata=np.c_[s["kv"].map(lambda v: f"{v:,.0f} kV" if pd.notna(v) else "voltage not tagged"), s["name"].fillna("")],
            hovertemplate="Substation %{customdata[1]}<br>%{customdata[0]}<extra></extra>"))
    plants = data["osm_solar"][data["osm_solar"]["kind"] == "plant"]
    pl = plants if box is None else plants[plants["lon"].between(box[0], box[1]) & plants["lat"].between(box[2], box[3])]
    if len(pl):
        fig.add_trace(go.Scattermap(
            lat=pl["lat"], lon=pl["lon"], mode="markers", name="Existing solar plant (OSM)",
            marker=dict(size=10, color=SERIES["applications"]), customdata=pl[["output_power"]].fillna(""),
            hovertemplate="Existing solar plant (OSM) %{customdata[0]}<extra></extra>"))
    fig.update_layout(map=dict(style="carto-positron", center=center, zoom=zoom), height=620,
                      margin=dict(l=0, r=0, t=0, b=0), legend=dict(orientation="h", y=0.01, x=0.01))
    st.plotly_chart(fig, width="stretch", theme="streamlit")
    _attribution(meta)
    n_sub, n_kv = meta["substations"]["n_used"], meta["substations"]["n_kv_tagged"]
    st.caption(f"Grid coverage: OpenStreetMap has {n_sub} usable substations in Odisha; {n_kv} carry a voltage tag and only "
               f"{meta['substations']['n_kv_33_or_less']} of those are 33 kV or less. Most distribution (33/11 kV) substations, "
               "where PM-KUSUM-size plants connect, are not mapped, so distances to the grid are upper bounds. Substations and "
               "lines in neighbouring states are not included, so near the state border a closer one may exist.")

    # ---------------- district totals ----------------
    if dsel == ALL:
        tot = farms.district_totals(allscr, df["district"].tolist())
        st.markdown("#### Indicative farm capacity by district")
        stilt = " Basis: agrivoltaic (stilt) only." if fp.land_basis == "open+crop" else ""
        st.caption("Districts in rooftop priority order. Screening candidates only: " + farms.CAVEAT + stilt)
        bar = px.bar(tot, x="capacity_mw", y="district", orientation="h", color_discrete_sequence=[SEQ[5]],
                     hover_data={"patches": ":,", "area_ha": ":,.0f", "generation_gwh": ":,.0f"},
                     labels={"capacity_mw": "Indicative MW (farm, separate from rooftop"
                                            + ("; agrivoltaic, stilt only)" if stilt else ")"), "district": "",
                             "patches": "Patches", "area_ha": "Eligible ha", "generation_gwh": "GWh/yr"})
        bar.update_yaxes(categoryorder="array", categoryarray=tot["district"].tolist()[::-1])
        bar.update_layout(height=720, bargap=0.25, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(bar, width="stretch", theme="streamlit")

    # ---------------- ranked table ----------------
    st.markdown("#### Largest candidate patches")
    st.caption("Ranked by eligible area. Distances are from the patch's nearest 1-ha cell. "
               "The 'Protected (OSM)' column appears when the protected-area filter is off. " + farms.CAVEAT
               + (" Basis: agrivoltaic (stilt) only." if fp.land_basis == "open+crop" else ""))
    top = scr.head(500).copy()
    top.insert(0, "rank", np.arange(1, len(top) + 1))
    top["map"] = [f"https://www.openstreetmap.org/?mlat={la:.5f}&mlon={lo:.5f}#map=15/{la:.5f}/{lo:.5f}"
                  for la, lo in zip(top["lat"], top["lon"])]
    top["substation_kv"] = top["substation_kv"].map(lambda v: f"{v:,.0f}" if pd.notna(v) else "not tagged")
    cols = ["rank", "district", "area_ha", "capacity_mw", "generation_gwh", "slope_p90_pct", "dist_substation_km",
            "substation_kv", "dist_line_km", "dist_solar_plant_km", "in_protected", "share_grass_pct", "share_shrub_pct",
            "share_bare_pct", "share_crop_pct", "lat", "lon", "map"]
    if fp.exclude_protected:
        cols.remove("in_protected")
    st.dataframe(
        top[cols],
        hide_index=True, width="stretch", height=420,
        column_config={
            "rank": st.column_config.NumberColumn("Rank"),
            "district": st.column_config.TextColumn("District"),
            "area_ha": st.column_config.NumberColumn("Eligible ha", format="%.1f"),
            "capacity_mw": st.column_config.NumberColumn("Indicative MW", format="%.1f"),
            "generation_gwh": st.column_config.NumberColumn("GWh/yr", format="%.1f"),
            "slope_p90_pct": st.column_config.NumberColumn("Slope p90 %", format="%.1f"),
            "dist_substation_km": st.column_config.NumberColumn("Substation km", format="%.1f"),
            "substation_kv": st.column_config.TextColumn("Substation kV"),
            "dist_line_km": st.column_config.NumberColumn("Power line km", format="%.1f"),
            "dist_solar_plant_km": st.column_config.NumberColumn("Solar plant km", format="%.1f"),
            "in_protected": st.column_config.CheckboxColumn("Protected (OSM)"),
            "share_grass_pct": st.column_config.NumberColumn("Grass %", format="%.0f"),
            "share_shrub_pct": st.column_config.NumberColumn("Shrub %", format="%.0f"),
            "share_bare_pct": st.column_config.NumberColumn("Bare %", format="%.0f"),
            "share_crop_pct": st.column_config.NumberColumn("Crop %", format="%.0f"),
            "lat": st.column_config.NumberColumn("Lat", format="%.5f"),
            "lon": st.column_config.NumberColumn("Lon", format="%.5f"),
            "map": st.column_config.LinkColumn("Map", display_text="open"),
        })
    name = "odisha" if dsel == ALL else dsel.lower().replace(" ", "_")
    st.download_button("Download screened patches (CSV)", _csv_with_notice(scr, meta, fp.land_basis),
                       f"farm_screening_candidates_{name}_{fp.land_basis.replace('+', '_')}.csv", "text/csv", key="farm_dl")
    st.caption("The download holds every patch that passes the sidebar filters, under the Open Database License (ODbL 1.0), "
               "with the licence, attributions and the Copernicus disclaimer in its first lines (marked '#'). "
               + farms.CAVEAT)

    with st.expander("How the patches are made, and what they cannot tell you"):
        dropped = meta.get("dropped_by_size_budget", {}).get(fp.land_basis, {})
        open_all = allscr if fp.land_basis == "open" else None
        bench = ""
        if open_all is not None:
            bench = (f"\n- **Benchmark.** With these filters the open basis holds {open_all['area_ha'].sum() / 100:,.0f} km² of eligible "
                     "land in Odisha. NISE (2025, *Solar PV Potential of India (Ground Mounted)*, Table 5) finds 1,108.22 km² of "
                     "feasible wasteland in Odisha with a different method (NRSC wasteland map, slope ≤ 10°, aspect, roads, "
                     "substations within 10 km). Compare areas, not MW: NISE converts area to capacity with shadow-free row "
                     "spacing, which works out at about 0.8 ha per MWp for Odisha (1,108.22 km² for 139.47 GWp), much denser "
                     "than the 1.62 ha per MW used here.")
        st.markdown(f"""
- **Grid.** {meta['projection']}, {meta['cell_m']:.0f} m cells (1 ha). A cell counts when its centre is inside an Odisha district.
- **Open cell.** Shrub + grass + bare (plus crop for the agrivoltaic basis) ≥ {th['open_min_share_pct']:.0f} % of the cell's
  10 m WorldCover pixels, and tree + built-up + water + wetland + mangrove < {th['excluded_max_share_pct']:.0f} %. Cells whose centre
  is inside an OSM water polygon (rivers bank to bank, reservoirs at full level) are dropped, because WorldCover shows dry river
  beds and reservoir margins as bare ground or grass. Cells steeper than {th['cell_max_slope_pct']:.0f} % are dropped too. These
  thresholds are loose on purpose; the sidebar filters further.
- **Patch.** Open cells joined 8-connected. Components over {th['split_component_ha']:,.0f} ha are cut along a {th['split_block_km']:.0f} km grid.
  Area = eligible pixels only. Slope from Copernicus DEM GLO-90, a surface model: tree lines and buildings raise it.
- **Cropland cap (open basis).** A patch's cells may still hold cropland pixels (up to half of each cell), so patches with more
  than the sidebar's cropland share are dropped (default {farms.FarmParams().max_crop_share_pct:g} %, a policy choice).
- **Kept in the app.** Patches of at least {th['min_patch_ha']:g} ha (3 MB file budget). Left out for this basis:
  {dropped.get('patches', 0):,} smaller patches holding {dropped.get('share_of_area_pct', 0):.0f} % of its eligible land,
  including most PM-KUSUM-size (0.5-2 MW, about 1-3 ha) parcels.
- **Grid context.** OpenStreetMap snapshot {meta['sources']['osm_power']['osm_base'][:10]}; railway traction and industrial
  substations are left out. Protected areas: OSM `boundary=protected_area` and `leisure=nature_reserve` only (WDPA is not used
  because its licence forbids this use).
- **PM-KUSUM.** Its 0.5-2 MW size and 5 km substation preference are used as benchmarks only. MNRE's OM of 25 Nov 2026 says
  no PM-KUSUM project will get time beyond 31.03.2027, and its OM of 28 Mar 2026 says the scheme is to be subsumed under
  PM KUSUM 2.0, still a proposal. New sites cannot enter the current scheme.{bench}

**Not in the data:** land ownership and title, current use (grazing commons, seasonal fallow, village land), legally designated
forest without tree cover, Fifth Schedule and tribal land status, flood zones, soil and access roads. WorldCover's grassland class
"may also contain uncultivated cropland", and it counts mines and waste dumps as bare ground (Product User Manual v2.0, Table 3):
large patches in the Talcher and Ib Valley coalfields and near ports or sand-mining leases need a check of lease maps.
Its accuracy is 82.1 ± 1.0 % for Asia as a whole; there is no Odisha figure.
""")
