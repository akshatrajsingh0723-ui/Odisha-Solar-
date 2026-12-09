"""Odisha Rooftop Solar Opportunity Explorer (Streamlit).

Run locally:  streamlit run app/streamlit_app.py
All inputs come from app/data/ (sourced, see Methods tab). Assumptions are sidebar controls.
"""
from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
import model  # noqa: E402
import tab_methods  # noqa: E402  (device C)
import tab_rooftop  # noqa: E402  (device A)
import tab_site  # noqa: E402  (site analysis: tap / place / coordinates)
from ui import GAP_SCALE, REF_LINE, RING, SEQ, SERIES, TIER, TIER_ORDER, background_css, fmt, get_data, run  # noqa: E402

# Solar farm screening (device B) plugs in by adding app/tab_farms.py with sidebar() and render(); no edit here needed.
HAS_FARMS = importlib.util.find_spec("tab_farms") is not None
if HAS_FARMS:
    import tab_farms  # noqa: E402

st.set_page_config(page_title="Odisha Rooftop Solar Explorer", page_icon="☀️", layout="wide")

st.markdown(background_css(), unsafe_allow_html=True)

data = get_data()
meta = data["meta"]

# ---------------- Sidebar: assumptions ----------------
with st.sidebar:
    st.header("Assumptions")
    st.caption("Every assumption is adjustable. Defaults are rules of thumb, not measurements.")
    basis = st.radio(
        "Adoption figures",
        ["tracker", "official"], key="basis",
        format_func=lambda x: {"tracker": "Latest district data (3 Dec 2026, third-party tracker)",
                               "official": "Scaled to official state total (27 Jul 2026, Lok Sabha)"}[x],
        help="District numbers exist only in a third-party tracker that reads the national portal. "
             "'Official' keeps each district's share but scales totals to the parliamentary figure.",
    )
    st.subheader("Candidate rooftops")
    min_area = st.select_slider("Minimum footprint (m²)", [20, 40, 60, 100], value=40,
                                help="Smaller footprints are mostly sheds, kiosks or detection noise.")
    min_conf = st.select_slider("Minimum detection confidence (Google V3)", [0.65, 0.70, 0.75, 0.80, 0.90], value=0.70,
                                help="Google footprints below this model confidence are dropped. Microsoft footprints carry no score and are kept.")
    st.subheader("Physical assumptions")
    usable = st.slider("Usable share of roof", 0.20, 0.60, 0.40, 0.05,
                       help="Share of footprint free of shade, obstructions and access space. Roof type (concrete vs thatch) is NOT yet in the data, so this is an upper bound.")
    m2kwp = st.slider("Roof area per kWp (m²)", 6.0, 14.0, 10.0, 0.5,
                      help="Shadow-free area needed per kW of panels, including spacing.")
    pr = st.slider("Performance ratio", 0.65, 0.85, 0.75, 0.01, help="Losses from heat, inverter, dust and wiring.")
    st.subheader("Priority weights")
    st.caption("The first three are size-adjusted, so big districts do not win by size alone.")
    w1 = st.slider("Below expected adoption (gap)", 0.0, 1.0, 0.35, 0.05,
                   help="Fewer installs than districts with a similar building stock.")
    w2 = st.slider("Low penetration (% of potential installed)", 0.0, 1.0, 0.30, 0.05)
    w3 = st.slider("Low conversion (applications not installed)", 0.0, 1.0, 0.15, 0.05,
                   help="Signals a pipeline problem: inspection, net-metering, vendor delays.")
    w4 = st.slider("Untapped potential (MW, scale)", 0.0, 1.0, 0.20, 0.05,
                   help="Absolute size of the opportunity. Raising this pushes large districts up.")
    st.subheader("Rooftop site finder")
    home_max = st.select_slider("Home-size roof: below (m²)", [100, 200], value=200, key="home_max",
                                help="Candidate roofs smaller than this are counted as home-size (one household). "
                                     "Larger ones are shops, schools, offices, sheds or several houses detected as one.")
    big_min = st.select_slider("Large-roof list: at least (m²)", [500, 1000, 2000, 5000], value=500, key="big_min",
                               help="Roofs this big are listed one by one with coordinates. The list keeps the 300 largest per district.")
    osm_m = st.slider("Match OSM solar within (m)", 0, 50, 15, 5,
                      help="A roof counts as 'known solar' if an OpenStreetMap solar feature lies within this distance of its outline box.")
    shed_ratio = st.select_slider("Drop greenhouse / farm-shed shapes: length at least", [0.0, 3.0, 4.0, 5.0, 6.0, 8.0], value=4.0,
                                  key="shed_ratio", format_func=lambda x: "off" if x == 0 else f"{x:g} × width",
                                  help="Polytunnel greenhouses and poultry sheds are long and narrow, and their roofs cannot take "
                                       "panels. A listed roof this many times longer than wide, and no wider than the next "
                                       "setting, is left off the large-roof list. A rule of thumb, not validated: it also drops "
                                       "some long school or factory blocks and misses square polyhouses.")
    shed_width = st.slider("…and at most this wide (m)", 10, 30, 18, 1, key="shed_width", disabled=shed_ratio == 0,
                           help="Width of the outline read as a rectangle from its box and area (Methods tab).")

params = dict(min_area_m2=min_area, min_confidence=min_conf, usable_fraction=usable, m2_per_kwp=m2kwp,
              performance_ratio=pr, adoption_basis=basis, w_gap=w1, w_low_penetration=w2, w_low_conversion=w3, w_untapped=w4,
              home_max_m2=home_max, big_roof_min_m2=big_min, osm_match_m=float(osm_m),
              shed_max_width_m=float(shed_width), shed_min_length_ratio=float(shed_ratio))
with st.sidebar:
    farm_params = tab_farms.sidebar() if HAS_FARMS else None
df, summary = run(params)
recon = model.reconciliation(data)

# ---------------- Header ----------------
st.title("Odisha Rooftop Solar Opportunity Explorer")
st.markdown(
    "Where should rooftop solar adoption be accelerated? This tool compares **technical potential** "
    "(from 1.67 crore satellite-detected building footprints and NASA solar data) with **actual adoption** "
    "under PM Surya Ghar, district by district, and ranks where action would matter most."
)
TAB_NAMES = (["Overview", "Site analysis", "Map", "Priority list", "District profile", "Rooftop sites"]
             + (["Solar farm screening"] if HAS_FARMS else []) + ["Methods & data"])
tab_over, tab_site_, tab_map, tab_rank, tab_profile, tab_roof, *tab_farm, tab_meth = st.tabs(TAB_NAMES)

# ---------------- Overview ----------------
with tab_over:
    c = st.columns(4)
    c[0].metric("Systems installed (PM Surya Ghar)", fmt(summary["installs"]),
                help=f"{summary['installed_mw']:,.0f} MW installed capacity")
    c[1].metric("Pending applications", fmt(summary["pending"]),
                help="Applications minus installations")
    c[2].metric("Upper-bound technical potential", f"{summary['potential_mw']/1000:,.1f} GW",
                help=f"{summary['potential_gwh']:,.0f} GWh/year from {summary['candidates']:,} candidate rooftops")
    c[3].metric("Share of potential installed", f"{summary['penetration_pct']:.1f}%")

    st.subheader("Potential vs adoption")
    st.caption("Each dot is a district. The line shows installs expected from building stock alone (log-log fit); "
               "districts below it are under-adopting. Both axes use a log scale.")
    sc = px.scatter(
        df, x="candidates", y="installs", color="priority_tier", category_orders={"priority_tier": TIER_ORDER},
        color_discrete_map=TIER, log_x=True, log_y=True, hover_name="district",
        hover_data={"candidates": ":,", "installs": ":,.0f", "adoption_gap_pct": ":.0f",
                    "priority_tier": True},
        labels={"candidates": "Candidate rooftops", "installs": "Installations",
                "priority_tier": "Priority", "adoption_gap_pct": "Gap vs expected (%)"},
    )
    sc.update_traces(marker=dict(size=11, line=dict(width=2, color=RING)))
    line = df.sort_values("candidates")
    sc.add_trace(go.Scatter(x=line["candidates"], y=line["expected_installs"], mode="lines", name="Expected from building stock",
                            line=dict(width=2, color=REF_LINE, dash="dot"), hoverinfo="skip"))
    # Direct-label only the three most under-adopting districts (log axes take log10 coordinates).
    for _, r in df.nsmallest(3, "adoption_gap_pct").iterrows():
        sc.add_annotation(x=math.log10(r["candidates"]), y=math.log10(max(r["installs"], 1)), text=r["district"],
                          showarrow=False, yshift=14, font=dict(size=12))
    ticks = [1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000, 500000, 1000000]
    sc.update_xaxes(tickvals=ticks, ticktext=[f"{t:,}" for t in ticks], minor=dict(showgrid=False))
    sc.update_yaxes(tickvals=ticks, ticktext=[f"{t:,}" for t in ticks], minor=dict(showgrid=False))
    sc.update_layout(height=460, margin=dict(l=10, r=10, t=10, b=10), legend_title_text="Priority")
    st.plotly_chart(sc, width="stretch", theme="streamlit")
    fit = summary["fit"]
    st.caption(f"Baseline fit: R² = {fit['r2']:.2f}; leave-one-out median error {fit['loo_median_abs_pct_error']:.0f}%. "
               f"Building stock explains only part of adoption, so treat the gap as a signal to investigate, not a verdict.")

    st.subheader("Adoption over time (Odisha)")
    daily = data["daily"]
    ts = go.Figure()
    ts.add_trace(go.Scatter(x=daily["date"], y=daily["installs"], name="Installations (tracker)", mode="lines",
                            line=dict(width=2, color=SERIES["installs"]),
                            hovertemplate="%{x|%d %b %Y}<br>%{y:,} installations<extra></extra>"))
    ts.add_trace(go.Scatter(x=daily["date"], y=daily["applications"], name="Applications (tracker)", mode="lines",
                            line=dict(width=2, color=SERIES["applications"], dash="dash"),
                            hovertemplate="%{x|%d %b %Y}<br>%{y:,} applications<extra></extra>"))
    ts.add_trace(go.Scatter(x=[pd.Timestamp(meta["official_state"]["as_on"])], y=[meta["official_state"]["installs"]],
                            name="Official installations (Lok Sabha)", mode="markers",
                            marker=dict(size=12, color=SERIES["official"], line=dict(width=2, color=RING)),
                            hovertemplate="%{x|%d %b %Y}<br>%{y:,} installations (official)<extra></extra>"))
    ts.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10), hovermode="x unified",
                     yaxis_title="Count", legend=dict(orientation="h", y=-0.2))
    st.plotly_chart(ts, width="stretch", theme="streamlit")
    st.caption("Tracker series starts 30 Aug 2026. Its applications count is noisy (for example a one-day jump on 1 Dec); "
               "installations rise steadily at about 1,200-1,400 per day.")

# ---------------- Map ----------------
METRICS = {
    "priority_score": ("Priority score (0-100)", ":.0f"),
    "untapped_mw": ("Untapped potential (MW)", ":,.0f"),
    "penetration_pct": ("Share of potential installed (%)", ":.2f"),
    "installs_per_1k_candidates": ("Installs per 1,000 candidate rooftops", ":.1f"),
    "conversion_pct": ("Applications converted to installs (%)", ":.0f"),
    "adoption_gap_pct": ("Gap vs expected installs (%)", ":.0f"),
    "potential_mw": ("Technical potential (MW)", ":,.0f"),
    "installs": ("Installations", ":,.0f"),
}
with tab_map:
    metric = st.selectbox("Colour districts by", list(METRICS), format_func=lambda k: METRICS[k][0], key="map_metric")
    label, f = METRICS[metric]
    if metric == "adoption_gap_pct":
        lim = float(df[metric].abs().quantile(0.9))
        scale, rng = GAP_SCALE, (-lim, lim)
        st.caption("Diverging scale: amber = fewer installs than expected from building stock, green = more.")
    else:
        scale, rng = SEQ, (float(df[metric].min()), float(df[metric].max()))
    m = px.choropleth_map(
        df, geojson=data["geojson"], locations="district", featureidkey="properties.district", color=metric,
        color_continuous_scale=scale, range_color=rng, map_style="carto-positron",
        center={"lat": 20.5, "lon": 84.4}, zoom=5.6, opacity=0.85, hover_name="district",
        hover_data={metric: f, "installs": ":,.0f", "potential_mw": ":,.0f", "priority_tier": True, "district": False},
        labels={metric: label, "installs": "Installations", "potential_mw": "Potential (MW)", "priority_tier": "Priority"},
    )
    m.update_traces(marker_line_width=1, marker_line_color="white")
    m.update_layout(height=620, margin=dict(l=0, r=0, t=0, b=0), coloraxis_colorbar=dict(title=label, thickness=12))
    st.plotly_chart(m, width="stretch", theme="streamlit")
    st.caption("Boundaries: Census 2011 districts (DataMeet, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), simplified). Basemap © OpenStreetMap contributors, © CARTO.")

# ---------------- Priority list ----------------
with tab_rank:
    st.caption("Score = weighted percentile ranks of gap vs expected, low penetration, low conversion and untapped MW. "
               "Change the weights in the sidebar; the ranking updates live.")
    bar = px.bar(df.sort_values("priority_score"), x="priority_score", y="district", orientation="h",
                 color="priority_tier", category_orders={"priority_tier": TIER_ORDER}, color_discrete_map=TIER,
                 hover_data={"priority_score": ":.0f", "untapped_mw": ":,.0f", "penetration_pct": ":.2f",
                             "pending": ":,.0f", "priority_tier": False},
                 labels={"priority_score": "Priority score", "district": "", "priority_tier": "Priority",
                         "untapped_mw": "Untapped MW", "penetration_pct": "Penetration %", "pending": "Pending apps"})
    bar.update_traces(marker_line_width=0)
    bar.update_yaxes(categoryorder="array", categoryarray=df.sort_values("priority_score")["district"].tolist())
    bar.update_layout(height=820, bargap=0.25, margin=dict(l=10, r=10, t=10, b=10), legend_title_text="Priority")
    st.plotly_chart(bar, width="stretch", theme="streamlit")

    table = df[["priority_rank", "district", "priority_tier", "priority_score", "candidates", "potential_mw",
                "capacity_mw", "untapped_mw", "penetration_pct", "installs", "applications", "conversion_pct",
                "adoption_gap_pct", "ghi_kwh_m2_day"]]
    st.dataframe(
        table, hide_index=True, width="stretch",
        column_config={
            "priority_rank": st.column_config.NumberColumn("Rank"),
            "district": st.column_config.TextColumn("District"),
            "priority_tier": st.column_config.TextColumn("Priority"),
            "priority_score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.0f"),
            "candidates": st.column_config.NumberColumn("Candidate rooftops", format="localized"),
            "potential_mw": st.column_config.NumberColumn("Potential MW", format="%.0f"),
            "capacity_mw": st.column_config.NumberColumn("Installed MW", format="%.1f"),
            "untapped_mw": st.column_config.NumberColumn("Untapped MW", format="%.0f"),
            "penetration_pct": st.column_config.NumberColumn("Penetration %", format="%.2f"),
            "installs": st.column_config.NumberColumn("Installs", format="localized"),
            "applications": st.column_config.NumberColumn("Applications", format="localized"),
            "conversion_pct": st.column_config.NumberColumn("Converted %", format="%.0f"),
            "adoption_gap_pct": st.column_config.NumberColumn("Gap vs expected %", format="%.0f"),
            "ghi_kwh_m2_day": st.column_config.NumberColumn("GHI kWh/m²/day", format="%.2f"),
        },
    )
    out = df.drop(columns=["recommendations"]).assign(recommendations=df["recommendations"].str.join(" | "))
    st.download_button("Download results (CSV)", out.to_csv(index=False).encode(), "odisha_rooftop_priority.csv", "text/csv")
    st.caption(f"Check against a naive baseline (rank by building count): {summary['top10_overlap_with_naive']} of the top 10 "
               f"districts are the same; rank correlation between priority score and building count is "
               f"{summary['spearman_score_vs_buildings']:.2f}, so the ranking is not just district size. "
               f"Caution: districts that rank high on the adoption gap may have more kutcha roofs or lower incomes. "
               f"Those data are not in the model yet, so verify locally before acting.")

# ---------------- District profile ----------------
with tab_profile:
    name = st.selectbox("District", df.sort_values("district")["district"], key="profile_district")
    r = df.set_index("district").loc[name]
    st.subheader(f"{name}: priority {r['priority_tier'].lower()} (rank {int(r['priority_rank'])} of 30)")
    c = st.columns(4)
    c[0].metric("Installations", f"{r['installs']:,.0f}", help=f"{r['capacity_mw']:.1f} MW")
    c[1].metric("Pending applications", f"{r['pending']:,.0f}", help=f"{r['conversion_pct']:.0f}% of applications installed")
    c[2].metric("Technical potential", f"{r['potential_mw']:,.0f} MW", help=f"{r['potential_gwh']:,.0f} GWh/year")
    c[3].metric("Share of potential installed", f"{r['penetration_pct']:.2f}%")
    c = st.columns(4)
    c[0].metric("Candidate rooftops", f"{r['candidates']:,.0f}", help=f"of {r['all_footprints']:,.0f} detected footprints")
    c[1].metric("Solar resource (kWh/m²/day)", f"{r['ghi_kwh_m2_day']:.2f}",
                help=f"Annual mean global horizontal irradiance (NASA POWER). July (monsoon): {r['ghi_monsoon_jul']:.2f}")
    c[2].metric("Expected installs (building stock)", f"{r['expected_installs']:,.0f}",
                delta=f"{r['adoption_gap_pct']:+.0f}% actual vs expected")
    c[3].metric("Average system size", f"{r['avg_system_kw']:.2f} kW")
    st.markdown("#### Suggested actions")
    st.caption("Rule-based suggestions (heuristics; thresholds listed under Methods). Validate with DISCOM and OREDA staff.")
    for rec in r["recommendations"]:
        st.markdown(f"- {rec}")

# ---------------- Site analysis (app/tab_site.py) ----------------
with tab_site_:
    tab_site.render(data, df, params, farm_params)

# ---------------- Rooftop sites (app/tab_rooftop.py) ----------------
with tab_roof:
    tab_rooftop.render(data, df, params)

# ---------------- Solar farm screening (app/tab_farms.py, device B) ----------------
if HAS_FARMS:
    with tab_farm[0]:
        tab_farms.render(data, df, params, farm_params)

# ---------------- Methods & data (app/tab_methods.py, device C) ----------------
with tab_meth:
    tab_methods.render(data, df, summary, recon, params, farm_params)
