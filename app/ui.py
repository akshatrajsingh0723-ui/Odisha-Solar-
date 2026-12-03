"""Shared UI helpers for every tab module: theme colours, number format, data loading. Owned by device A (see docs/TEAM_PLAN.md).
Tab modules import from here; nothing here imports a tab module."""
from __future__ import annotations

import base64
from pathlib import Path

import streamlit as st

import model

@st.cache_resource
def background_css() -> str:
    """Faded rooftop-solar photo behind the whole app (public domain, see Methods & data for credit).
    Embedded as a data URI so it works on any host, with no static-file route needed."""
    img = Path(__file__).parent / "assets" / "bg_solar_house.jpg"
    if not img.exists():
        return ""
    uri = base64.b64encode(img.read_bytes()).decode()
    return f"""
<style>
/* The banner sits inside the scrolling main area, so it scrolls away with the page instead of staying behind the text. */
[data-testid="stMain"]::before {{
    content: ""; position: absolute; top: 0; left: 0; right: 0; height: 560px; z-index: 0; pointer-events: none;
    background:
        linear-gradient(to bottom, rgba(255,255,255,0.38) 0%, rgba(255,255,255,0.64) 45%, rgba(255,255,255,1) 100%),
        url("data:image/jpeg;base64,{uri}") center 40% / cover no-repeat;
}}
[data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stHeader"] {{ background: transparent !important; }}
[data-testid="stAppViewContainer"] > *, [data-testid="stHeader"] {{ position: relative; z-index: 1; }}
[data-testid="stMain"] {{ position: relative; }}
[data-testid="stMainBlockContainer"] {{ position: relative; z-index: 1; }}
[data-testid="stSidebar"] {{ background: rgba(242,246,236,0.94) !important; }}
[data-testid="stHeader"] {{ background: rgba(255,255,255,0.92) !important; box-shadow: 0 1px 0 rgba(29,43,31,0.06); }}
</style>"""


# Theme: muted forest green, white and mustard yellow (set in .streamlit/config.toml). No neon.
# Sequential magnitude = one green ramp, light to dark. Priority tiers = ordinal greens (darkest = highest).
# Yellow carries "attention": applications (pending work), caution notices and the under-adopting end of the gap scale.
SEQ = ["#eef5e9", "#d3e6c8", "#b4d6a4", "#8fbf7c", "#6aa65c", "#4a8a46", "#2f6b3a", "#1f5a30"]
TIER = {"High": "#1f5a30", "Medium": "#6aa65c", "Low": "#b4d6a4"}
RING = "#ffffff"  # 2px surface-coloured ring around overlapping markers
GAP_SCALE = ["#a87400", "#e3c36a", "#f6f3e8", "#9fcb8f", "#2f6b3a"]  # amber (fewer than expected) - warm white - green (more)
SERIES = {"installs": "#2f6b3a", "applications": "#a87400", "official": "#1d2b1f"}
REF_LINE = "#7a8577"
TIER_ORDER = ["High", "Medium", "Low"]


@st.cache_resource
def get_data():
    """Loaded once per server process and shared read-only (the rooftop grid is too big to copy on every rerun)."""
    return model.load_data()


@st.cache_data(max_entries=16)  # bounded: Render free tier has 512 MB
def run(params: dict):
    return model.compute(get_data(), model.Params(**params))


def fmt(n: float, unit: str = "") -> str:
    if n >= 1e7:
        return f"{n/1e7:.2f} crore{unit}"
    if n >= 1e5:
        return f"{n/1e5:.2f} lakh{unit}"
    return f"{n:,.0f}{unit}"
