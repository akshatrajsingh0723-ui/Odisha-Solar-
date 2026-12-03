You are working on device B of a three-device team. The project is the Odisha Rooftop Solar Opportunity Explorer (Streamlit, Python), for the Odisha Energy Innovathon 2027. The deadline is 13 Dec 2026.

Your part is **ground-mounted solar farm screening**: find open land in Odisha that could host a solar plant, and show it as a separate tab. Device A built the rooftop finder and puts the final app together. You never use GitHub. You received a base zip from device A, and you send a hand-off zip back.

## Setup (Windows; on macOS/Linux use `source .venv/bin/activate`)
```
# unzip odisha-solar-team-base-<id>.zip, then:
cd odisha-solar
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-pipeline.txt
python src/fetch_boundaries.py          # district polygons into data/processed (downloads from DataMeet)
pytest -q                               # must pass before you start
python tools/team_handoff.py check B    # should report 0 changes
```
Read these fully first:
- `docs/TEAM_PLAN.md`: the workflow, file ownership, the `farm_patches.csv` contract, the interfaces and the timeline.
- `docs/handoff/A_farm_sources.md`: researched leads for every source, licence and threshold. Re-verify each one.
- `CLAUDE.md`, `DATA.md`, `app/model.py`, `app/ui.py`, `app/streamlit_app.py`, `app/tab_rooftop.py` (copy its style), `tools/team_ownership.json`.

## Hard rules
1. Create, edit or delete **only** device B's files (`tools/team_ownership.json`):
   - `app/farms.py`, `app/tab_farms.py`
   - `src/fetch_worldcover.py`, `src/fetch_dem.py`, `src/fetch_osm_power.py`, `src/process_farm_sites.py`, `src/build_farm_data.py`, `src/farm_*.py`
   - `app/data/farm_patches.csv`, `app/data/farm_meta.json`
   - `tests/test_farms.py`, `requirements-pipeline.txt`, `docs/handoff/B_*`

   Run `python tools/team_handoff.py check B` after each work session. If it flags a file, restore that file from the base zip.
   Changes you need in other files go in `docs/handoff/B_requests.md`.
2. Authentic data only: nothing invented or simulated. For each dataset, read the licence on its primary source, and record the URL, licence, access date and the SHA-256 of every saved file.
   Do not quote PM-KUSUM rules, hectares per MW, slope limits or substation distances from memory. Either save and hash the primary document and quote it, or make the value a slider labelled "assumption".
   **Do not use WDPA**: its licence forbids this use. Use OSM protected areas instead.
3. Farm MW is a separate metric; never add it to rooftop potential.
   - Next to every farm number, say that land cover cannot show ownership, current use (grazing commons, fallow), legally designated forest without trees, or Fifth Schedule status. Patches are screening candidates, not sites.
   - Label the `open+crop` basis "agrivoltaic (stilt) only", because PM-KUSUM allows agricultural land only in stilt fashion.
4. The deployed app may import only streamlit, plotly, pandas, numpy and pyarrow. Raster and GIS work (rasterio, geopandas, shapely) stays in `src/`. Add pipeline packages to `requirements-pipeline.txt` with pinned versions.
5. Memory may be limited. Read rasters in windows or from overviews, and never load all of Odisha at 10 m at once.
6. Keep `pytest -q` passing, including the headless app test. No AI co-author lines anywhere.

## Build, in this order
1. **Sources.** Each source gets a fetch script that saves raw files under `data/raw/` and writes `.sha256` files.
   - ESA WorldCover 2021 v200 tiles for Odisha.
   - Copernicus DEM GLO-90 (`COG_30`). It is enough for 100 m cells, and its EULA allows derived products. Show the required notice and disclaimer in the tab.
   - OSM `power=substation`, `power=line`, `boundary=protected_area` and `leisure=nature_reserve` via Overpass, with area `["ISO3166-2"="IN-OD"]["admin_level"="4"]`. Follow `src/fetch_osm_solar.py`, and retry with backoff because Overpass is often overloaded.
   - Existing plants: already in `app/data/osm_solar.csv` (`kind == "plant"`). Optionally add the GEM Global Solar Power Tracker (CC BY 4.0), dropping rows with a TransitionZero ID (NC licence).
2. **`src/process_farm_sites.py`.**
   - Use about 100 m cells in a projected CRS.
   - Per cell, compute the share of each WorldCover class and the slope in percent.
   - A cell is "open" when shrub + grass + bare is at least 50% and water, built-up, tree, wetland and mangrove together are under 50%. These thresholds are loose; record them.
   - Build two bases, `open` and `open+crop`.
   - Join 8-connected cells into patches. Compute every contract column (TEAM_PLAN section 3) and the district (centroid in polygon, Census-2011 names).
   - Keep the file at or under 3 MB by raising the minimum patch area if needed.
3. **`src/build_farm_data.py`.** Write `app/data/farm_patches.csv` and `app/data/farm_meta.json`.
4. **`app/farms.py`.**
   - `FarmParams` dataclass. Every field gets a comment, a default and its source or "assumption". Fields: min_area_ha, max_slope_pct, max_substation_km, land_basis, exclude_protected, min_dist_solar_plant_km, ha_per_mw.
   - `load_farm_data()`.
   - `screen(patches, fp, solar, performance_ratio)`. It returns the filtered patches plus capacity_mw = area_ha / ha_per_mw and generation from the district GHI in `app/data/solar_resource.csv` (same formula as `app/model.py`).
5. **`app/tab_farms.py`.**
   - `sidebar() -> dict` (called inside `with st.sidebar:`). All widget keys start with `farm_`.
   - `render(data, df, params, farm_params)`. Use the colours and `fmt` from `app/ui.py`. Show:
     - a district selector in priority order
     - KPIs: patches, hectares, MW, GWh
     - a map: patches sized by area, with OSM substations and existing plants as separate traces, and attribution captions (ESA WorldCover CC BY 4.0, the Copernicus DEM notice, © OpenStreetMap contributors ODbL)
     - a ranked table with OSM map links, and a CSV download
     - the land-availability warning
   - Once this file exists the tab appears automatically. Do not edit `streamlit_app.py`.
6. **`tests/test_farms.py`.** Test:
   - the schema: exact required columns, unique `patch_id`, valid district names
   - that every filter is monotonic
   - that capacity = area / ha_per_mw
   - a headless app run that changes the farm controls (find widgets by key)
7. **`docs/handoff/B_data_rows.md`.** Ready-to-paste DATA.md rows for every new source, plus the method and limitations paragraph that device C will put in the Methods tab and README.

## Deliveries
- **By Mon 7 Dec: send device C**, directly, a first `app/data/farm_patches.csv` (rough is fine) and a draft `docs/handoff/B_data_rows.md`. C samples 30 patches from it for hand-checking.
- **By Wed 9 Dec: final hand-off to device A.** Run `python tools/team_handoff.py pack B --note "<what was built; open issues>"`, then send the `handoff_B_<time>.zip` it writes.
  If A asks for fixes, change your files and pack again. Each hand-off contains all your changes since the base.
