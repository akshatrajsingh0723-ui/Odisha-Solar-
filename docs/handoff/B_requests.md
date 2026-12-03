# Requests from device B to the owners of other files

Device B only edits its own files (`tools/team_ownership.json`). These are changes or checks needed elsewhere.

## For C (DATA.md, README.md, app/data/DATA-LICENCES.md, app/tab_methods.py, pitch)

1. **DATA.md**: paste the rows of `docs/handoff/B_data_rows.md` sections 1 and 2 (rows are in the existing column order).
2. **app/data/DATA-LICENCES.md**: add `farm_patches.csv` / `farm_meta.json`: ODbL 1.0, containing adapted ESA WorldCover
   (CC BY 4.0) and Copernicus DEM GLO-90 data. Keep the attribution block of `B_data_rows.md` section 4 word for word: the
   Copernicus DEM licence (Art. 6(b) and 6(c)) prescribes the notice and the liability sentence.
3. **app/tab_methods.py**: `farm_params` is `farms.FarmParams(...).as_dict()`, with keys `min_area_ha, max_slope_pct,
   max_substation_km, land_basis, exclude_protected, min_dist_solar_plant_km, ha_per_mw`. Suggested text: section 3 of
   `B_data_rows.md`, with the live values, plus the limitations paragraph of section 4. Show the Copernicus disclaimer sentence.
   Thresholds and counts are in `farms.load_farm_data()["meta"]` (`pipeline_thresholds`, `n_patches`, `dropped_by_size_budget`).
4. **Pitch and README**: please do **not** present candidate patches as PM-KUSUM sites. MNRE's OM of 25 Nov 2026 says no
   PM-KUSUM project gets time beyond 31.03.2027 (extension only where the PPA was signed by 31.12.2025), and PM KUSUM 2.0 is a
   proposal (OM 28 Mar 2026). The 0.5-2 MW size and the 5 km substation preference are used as benchmarks. Also never add
   farm MW to rooftop GW, and say "agrivoltaic (stilt) only" for the cropland basis.
5. **Farm validation sample**: B sends no file to C; every hand-off goes to A. Once A has applied this hand-off, draw the
   sample on system A from `app/data/farm_patches.csv` (`land_basis == "open"`, seed 2026 as planned), and keep
   `lat, lon, area_ha` with each label, because `patch_id` is only stable within one build.
   Useful extra label for `notes`: mine / quarry / dump, riverbed, port land (known false positives of land cover).
6. **Methods "plausibility" idea (optional)**: NISE (2025) finds 1,108.22 km² of feasible wasteland in Odisha with its own
   method; the farm tab shows our open area under the current filters next to it. Compare areas, not MW.

## For A (integration)

1. No edit to A's files is needed: `app/tab_farms.py` plugs in through `HAS_FARMS`. `tests/test_app.py` passes with 7 tabs.
2. `requirements-pipeline.txt` gained `rasterio==1.5.2`, `scipy==1.18.1`, `pypdf==7.2.0`, `cryptography==51.0.0` (pipeline
   only). `requirements.txt` is unchanged: the app imports only streamlit, plotly, pandas, numpy (and its own modules).
3. Optional in `src/fetch_data.py`: farm steps, in this order, after `fetch_boundaries.py` and `fetch_osm_solar.py`:
   `fetch_worldcover.py` (562 MB), `fetch_dem.py` (137 MB), `fetch_osm_power.py`, `process_farm_sites.py`, `build_farm_data.py`.
   `python src/farm_sources.py --fetch` downloads and checks the evidence documents. The land-cover step reads WorldCover in
   2,000-pixel windows with (CPU count − 2) worker processes; the state grid is 6,434 × 5,286 cells. Measured on device B
   (macOS, 10 CPUs): a full `process_farm_sites.py --recount` took 44 s with a peak of 4.8 GB in the main process
   (`/usr/bin/time -l`); later runs reuse the cached grids (13 s).
4. Render memory: the farm tab loads a 3 MB CSV and a 64 kB JSON once per process (`st.cache_resource`).
5. Licence note for README (A or C): `farm_patches.csv` is published under ODbL 1.0; the CSV the tab offers for download
   carries the licence, attributions and the Copernicus disclaimer in `#` comment lines at the top
   (`pandas.read_csv(path, comment="#")` reads it).
