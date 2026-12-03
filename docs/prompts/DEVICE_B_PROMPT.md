You are working on device B of a three-device team. The project is the Odisha Rooftop Solar Opportunity Explorer (Streamlit, Python), for the Odisha Energy Innovathon 2027. The deadline is 13 Dec 2026.

Your part is **ground-mounted solar farm screening**: find open land in Odisha that could host a solar plant, and show it as a separate tab. Device A built the rooftop finder and will merge your branch.

## Setup
```
git clone https://github.com/arnavkotnala/odisha-solar.git && cd odisha-solar
git switch team/base && git switch -c feat/farm-screening
python -m venv .venv && .venv/Scripts/activate      # Windows; source .venv/bin/activate elsewhere
pip install -r requirements-pipeline.txt
python src/fetch_boundaries.py                       # district polygons into data/processed (git-ignored)
pytest -q                                            # must pass before you start
```
Read these files first, fully: `docs/TEAM_PLAN.md` (file ownership, the `farm_patches.csv` contract, interfaces, timeline), `CLAUDE.md`, `DATA.md`, `app/model.py`, `app/ui.py`, `app/streamlit_app.py`, `app/tab_rooftop.py` (copy its style).

## Hard rules
1. Create or edit **only** the files listed for B in `docs/TEAM_PLAN.md` section 1:
   `app/farms.py`, `app/tab_farms.py`, `src/fetch_worldcover.py`, `src/fetch_dem.py`, `src/fetch_osm_power.py`, `src/process_farm_sites.py`, `src/build_farm_data.py`, `app/data/farm_patches.csv`, `app/data/farm_meta.json`, `tests/test_farms.py`, `requirements-pipeline.txt`, `docs/handoff/B_*.md`.
   Never touch `app/model.py`, `app/streamlit_app.py`, `app/ui.py`, `src/build_app_data.py`, `src/fetch_data.py`, `app/data/meta.json`, `DATA.md`, `README.md` or any test file other than `tests/test_farms.py`.
   If you need a change in someone else's file, write the request in `docs/handoff/B_requests.md`.
2. Push only `feat/farm-screening`. Never push `main` or `team/base`, never merge, never rebase shared branches.
3. Authentic data only: nothing invented or simulated. For every dataset, read the licence on its primary source and record the URL, licence, access date and SHA-256 of every saved file.
   Do not quote PM-KUSUM rules, hectares per MW, slope limits or substation distances from memory.
   Either save and hash the primary document (for example the MNRE PM-KUSUM guideline PDF) and quote it, or make the value a slider labelled "assumption".
4. Farm MW is a separate metric. Never add it to rooftop potential.
   Next to every farm number, say that land cover cannot show ownership, current use (grazing commons, fallow), legally designated forest without trees, or Fifth Schedule status. Patches are screening candidates, not sites.
5. The deployed app may import only streamlit, plotly, pandas, numpy and pyarrow. Raster and GIS work (rasterio, geopandas, shapely) stays in `src/`.
6. The machine may have limited memory. Read rasters in windows or from overviews, and never load all of Odisha at 10 m at once.
7. `pytest -q` passes, including the headless app test, before every push. No AI co-author lines in commits.

## Build, in this order
1. **Sources.** Each source gets its own fetch script that saves raw files under `data/raw/` and writes `.sha256` files.
   - ESA WorldCover 10 m 2021 v200 tiles covering Odisha (lon about 81.3-87.6, lat about 17.7-22.7).
   - A DEM for slope: Copernicus DEM. GLO-90 is enough for 100 m cells, so check its licence and prefer it if it allows this use.
   - OSM `power=substation`, `power=line`, and protected areas (`boundary=protected_area`, `leisure=nature_reserve`) via Overpass, with area `["ISO3166-2"="IN-OD"]["admin_level"="4"]`. See `src/fetch_osm_solar.py` for the pattern. Overpass is sometimes overloaded, so retry with backoff.
   - Existing solar plants are already in `app/data/osm_solar.csv` (`kind == "plant"`).
   - Optional: an open global solar-farm inventory, if its licence allows redistribution.
2. **`src/process_farm_sites.py`.**
   - Use about 100 m cells in a projected CRS.
   - Per cell, compute the share of each WorldCover class and the slope.
   - A cell is "open" when shrub + grass + bare is at least 50% and water, built-up, tree, wetland and mangrove together are under 50%. Make these thresholds loose and record them.
   - Build two bases, `open` and `open+crop` (the latter adds cropland).
   - Join 8-connected cells into patches. Compute every column of the `farm_patches.csv` contract (TEAM_PLAN section 3) and the district (centroid in polygon, Census-2011 names).
   - Keep the file at or under 3 MB by raising the minimum patch area if needed.
3. **`src/build_farm_data.py`.** Write `app/data/farm_patches.csv` and `app/data/farm_meta.json` (schema in TEAM_PLAN section 3).
4. **`app/farms.py`.**
   - `FarmParams` dataclass. Every field gets a comment, a default, and its source or "assumption". Fields: min_area_ha, max_slope_deg, max_substation_km, land_basis, exclude_protected, min_dist_solar_plant_km, ha_per_mw.
   - `load_farm_data()`.
   - `screen(patches, fp, solar, performance_ratio)`. It returns the filtered patches plus capacity_mw = area_ha / ha_per_mw and generation from the district GHI in `app/data/solar_resource.csv` (same formula as `app/model.py`).
5. **`app/tab_farms.py`.**
   - `sidebar() -> dict`, called inside `with st.sidebar:` by A's code. All widget keys start with `farm_`.
   - `render(data, df, params, farm_params)`. Use the colours and `fmt` from `app/ui.py`. Show:
     - a district selector (priority order, as in the rooftop tab)
     - KPIs (patches, hectares, MW, GWh)
     - a map: patches sized by area, OSM substations and existing plants as separate traces, with attribution captions (ESA WorldCover CC BY 4.0, Copernicus DEM, © OpenStreetMap contributors ODbL)
     - a ranked table with OSM map links, and a CSV download
     - the land-availability warning (rule 4)
   - When this file exists, the app shows the tab automatically. You do not edit `streamlit_app.py`.
6. **`tests/test_farms.py`.** Test the schema (exact required columns, unique patch_id, all 30 district names valid), that the filters are monotonic, that capacity = area / ha_per_mw, that open ⊆ open+crop per area, and a headless app run that switches the farm tab's controls.
7. **`docs/handoff/B_data_rows.md`.** Ready-to-paste DATA.md rows for every new source, plus the method and limitations paragraph device C will put in the Methods tab and README.

## Milestones
- Push a **first `app/data/farm_patches.csv` by Mon 7 Dec**, even if rough, so device C can sample 30 patches for hand-checks.
- Finish by Wed 9 Dec.
- Then push `feat/farm-screening` and post a short summary for device A: what was built, the source list, the open issues, and the output of `git diff --name-only team/base...HEAD`, which must list only your files.
