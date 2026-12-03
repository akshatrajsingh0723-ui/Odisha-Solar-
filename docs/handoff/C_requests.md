# Requests from device C to device A

Changes device C needs in files it does not own. Device C has not edited any of these files.

## 1. `app/model.py` → `rooftop_cells()`: OSM solar counted twice in a border cell (low priority)
- **What:** `osm_solar_mapped` is looked up by `cell_id` only, but the frame has one row per (`cell_id`, `district`).
  A grid cell cut by a district boundary therefore gets the cell's full OSM count in **each** district's row.
- **Evidence** (base `cd7d2a1`, default `Params()`):
  - the sum of `osm_solar_mapped` over all rows is 330, but there are 326 features;
  - all 4 extra counts come from one border cell (312501), which holds 2 features in Cuttack and 2 in Jajapur;
  - so that cell's Cuttack row and its Jajapur row each show 4 features instead of 2. Two rows are wrong.
- **Effect:** the cell hover and the "Densest clusters" table in the Rooftop sites tab can show a feature from the next district.
  The large-roof flag (`known_solar()`) and the tab's "Solar features mapped in OSM" metric are not affected.
- **Possible fix:** count by `(cell_id, district)`, using the `district` column already in `app/data/osm_solar.csv`.

## 2. Please keep the inputs of the validation sample unchanged until 13 Dec, or tell device C first
The roof sample and `app/data/validation_summary.json` are computed from:
- `app/data/big_roofs.csv`. `docs/validation/sample_meta.json` records its SHA-256 `68b6a19f…6c29`, with CRLF/LF ignored.
- Three `Params` defaults in `app/model.py`:
  - `min_confidence = 0.70` and `big_roof_min_m2 = 500` decide which roofs can be drawn;
  - `osm_match_m = 15.0` decides the OSM cross-check.

`tests/test_validation.py` re-draws the sample from seed 2026 and fails if any of these changes the rows. If one must change,
send a fresh base: device C will re-draw, and the hand labels may have to be redone.

**OSM refresh:** `osm_solar.csv` may change, but tell device C and include the new file (or a fresh base). An OSM refresh changes
the OSM cross-check in the summary, so `test_summary_matches_labelled_csvs` fails until device C regenerates the summary and sends
a new hand-off. Please do not run `src/validation_report.py` yourself. It rewrites a device C file, and `tools/team_handoff.py apply`
would then reject device C's next hand-off as a conflict.

`rooftop_grid.parquet` and the tracker files can change freely.

## 3. SHA-256 hashes and access dates for the inputs device C cannot check
CLAUDE.md asks for a source URL, access date and SHA-256 for every saved file. DATA.md now carries the download URLs used
by the pipeline scripts, but it still lacks:
- SHA-256 for the 16 VIDA footprint files (byte-size check only), `data/raw/boundaries/2011_Dist.*` and `data/raw/nasa_power/*.json`;
- the access (fetch) date of the NASA POWER JSONs, from the file timestamps or a fetch log;
- the date the Lok Sabha annexure was downloaded or re-downloaded.

These files are not in the base zip. Please compute the hashes, for example by adding them to `meta.json` in
`src/build_app_data.py`, and send them and the dates to device C for DATA.md. Until then, the README, the Methods tab and
the pitch say plainly which inputs are hashed and dated and which are not.

## 4. Tell device C if device B's final farm build differs from the interim one
The 30 farm patches are drawn from device B's interim `farm_patches.csv`. The validation summary holds nothing computed
from B's files, so it stays valid when B's layer is applied. `tests/test_validation.py::test_farm_sample_is_in_the_shipped_farm_layer`
runs once both the farm sample and `app/data/farm_patches.csv` are present. It fails if any sampled patch is missing from the
shipped layer, which happens if B's final build changed the inputs or thresholds. If it fails, tell device C (and send B's
final `farm_patches.csv`): device C will re-draw and re-label, or report the farm result as interim-build only.

## 5. Optional
- Point the Rooftop sites warning at the measured numbers. Once labels exist, the Methods tab shows how often panels are
  visible on roofs with no OSM solar mapped. A short "(see Methods & data → Validation)" at the end of the `st.warning` in
  `app/tab_rooftop.py` would connect the two.
- Link the DataMeet licence in the map caption in `app/streamlit_app.py`. CC BY 4.0 asks for a link to the licence and a note
  that the boundaries were modified; the Methods tab and DATA-LICENCES.md now carry both.

## 6. For information
- The base installs and passes `pytest -q` (19 passed) on **Python 3.14.7**: every pinned package has a wheel for it.
- `tests/test_validation.py` renders the Methods tab headlessly with `AppTest.from_function` (streamlit 1.68.0), with and without
  the optional files. The farm-sample tests skip on any device without the farm sample or without
  `data/processed/farm_patches_for_sampling.csv` (it never travels).
- `pitch/pitch_numbers.py` computes every pitch number from the app. On the integrated app, run `python pitch/pitch_numbers.py`
  to refresh `pitch/slides.md` and `pitch/NUMBERS.md`. It needs no extra packages. In a git checkout it records the commit the
  numbers came from, and flags any uncommitted change to `app/model.py` or `app/data`.
