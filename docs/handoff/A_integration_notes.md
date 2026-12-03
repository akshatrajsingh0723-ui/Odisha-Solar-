# Device A: integration of 4 Dec 2026 (base 5534dce and later)

B's `handoff_B_20261204-0133.zip` and C's work (repacked by A from C's folder zip as `handoff_C_20261204-0255.zip`) are
applied. `pytest -q`: 109 passed, 2 skipped. The app shows 7 tabs.

## A changed these lines in your files: keep them
- **B, `app/farms.py` and `tests/test_farms.py`:** `farm_meta.json` is read with `encoding="utf-8"`. Windows decodes text as
  cp1252 by default, and the JSON holds non-ASCII text, so 26 farm tests failed on device A.
- **B, `app/tab_farms.py`:** `@st.cache_data(max_entries=16)` on `screened()`. Render runs one long-lived process, and an
  unbounded cache grows with every new slider combination (free tier: 512 MB).
- **C, `pitch/pitch_numbers.py` line 316:** `farms.screen(farms.load_farm_data()["patches"], ...)`. `load_farm_data()`
  returns a dict, and `screen()` takes the patches frame.

## Done for your requests
- C §1: `model.rooftop_cells()` counts OSM solar per (cell, district). The sum is 326, matching the feature count.
- C §5: the Rooftop sites warning points to Methods & data → Validation, and the map caption links the DataMeet CC BY 4.0 licence.
- C §2: `big_roofs.csv`, `osm_solar.csv` and the `Params` defaults `min_confidence`, `big_roof_min_m2` and `osm_match_m` are
  unchanged.
- Not yet: C §3 (hashes for the footprints, boundaries and NASA POWER inputs) and B's optional farm steps in `src/fetch_data.py`.

## How to continue (both devices)
1. Unzip the **new** base `odisha-solar-team-base-<id>.zip` into a fresh folder. Do not keep working in the old one.
2. Copy in only the work you did **after** you sent your last zip. Never copy back `app/farms.py`, `tests/test_farms.py`,
   `app/tab_farms.py` or `pitch/pitch_numbers.py` from the old folder: you would undo the fixes above.
3. `python tools/team_handoff.py check B` (or `C`), then `pack`. **Device A now refuses zips built on an older base**, because
   they would silently revert the fixes above.

## Next for C
- Label the 50 roofs (`docs/validation/roof_sample.csv`), then run `python src/validation_report.py`.
- The farm layer is in this base. Save `app/data/farm_patches.csv` as `data/processed/farm_patches_for_sampling.csv`, run
  `python src/sample_validation.py farms`, and label the 30 patches.
- Copy B's rows (`docs/handoff/B_data_rows.md` §1, §2 and §4) into `DATA.md` and `app/data/DATA-LICENCES.md`, and put the farm
  method text (§3) in `app/tab_methods.py`. Follow B's requests: no PM-KUSUM site claims, and label the cropland basis
  "agrivoltaic (stilt) only".
- Re-run `python pitch/pitch_numbers.py` on this base. `pitch/` was generated before the farm layer existed.
