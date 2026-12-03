"""Map picker for the Site analysis tab: a Streamlit custom component (v1 protocol) served from app/components/site_picker/.

The page offers three ways to choose a point (tap the map, search a place name, enter coordinates), a radius slider and an
"Analyse this area" button. It returns {lat, lon, radius_km, name, method, ts} only when the button is pressed; ts makes
every press a new value, so pressing twice on the same point still reruns the app.
Leaflet is bundled (vendor/, BSD-2-Clause); place names (places.json, OSM, ODbL) and the outline are static files.
"""
from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_DIR = Path(__file__).parent / "components" / "site_picker"
_picker = components.declare_component("site_picker", path=str(_DIR))
HEIGHT = 640


def site_picker(key: str = "site_picker", done_ts: int | None = None, done_msg: str | None = None,
                done_ok: bool = True) -> dict | None:
    """Render the picker. done_ts/done_msg tell the page that the pick it sent last has been analysed."""
    return _picker(key=key, default=None, height=HEIGHT, done_ts=done_ts, done_msg=done_msg, done_ok=done_ok)
