# Device A: final integration record (4 Dec 2026)

B's `handoff_B_20261204-0133.zip` and C's work (sent as a folder zip; repacked by A as `handoff_C_20261204-0255.zip`, all 20 files
C-owned) were applied on base `cd7d2a1`. These were the **final** hand-offs. Device A finished the remaining work itself, so the
file-ownership split in `tools/team_ownership.json` no longer limits who edits what.

## Fixes made during integration
- `app/farms.py`, `tests/test_farms.py`: `farm_meta.json` is read as UTF-8. Windows decodes text as cp1252 by default, so 26 farm tests failed on device A.
- `pitch/pitch_numbers.py`: `farms.screen()` receives `load_farm_data()["patches"]`, not the whole dict.
- `app/model.py`: OSM solar is counted per (cell, district). The total is now 326, matching the number of features (C request §1).
- `app/tab_rooftop.py`, `app/streamlit_app.py`: the OSM warning points to the validation section, and the map caption links the
  DataMeet CC BY 4.0 licence (C request §5).
- `st.cache_data(max_entries=…)` on every data cache. Render runs one long-lived process with 512 MB. Over 30 slider and district
  combinations the working set stayed at about 330 MB, peaking at 387 MB (headless, deploy-only venv, Windows).
- `tools/team_handoff.py apply` refuses zips built on an older base (override: `--allow-old-base`).

## Work A completed after the final zips
- **Farm validation sample:** `docs/validation/farm_sample.csv`, 30 of the 8,292 `open` patches of the shipped layer, drawn with seed 2026.
- **Farm provenance:** B's rows are in `DATA.md` and `app/data/DATA-LICENCES.md`, including the Copernicus Art. 6(b) and 6(c) notices.
  The licence wording is as device B read it on 2026-12-04. On 2026-12-04 A re-downloaded B's 16 evidence documents (`src/farm_sources.py --fetch`) and checked them. 14 are byte-identical to B's SHA-256. The two HTML pages (PIB release 1941142, the OSM copyright page) differ in bytes, as live pages do, but all 37 machine-readable quotes were found in the fresh copies. The 3 quotes from scanned pages were not re-read.
- **Methods tab and README:** B's method, limitations and attribution text, and the new tab.
- **Pitch:** the PM-KUSUM figures are benchmarks only, and no patch is presented as a scheme site.
- **Input hashes (C request §3):** `src/hash_inputs.py` writes `docs/input_sha256.txt` (VIDA, boundaries, NASA POWER). Where no
  fetch log exists, the access dates are file timestamps or first-commit dates, and are labelled that way.
- `src/fetch_data.py` runs the farm steps (`--skip-farms` leaves them out).

## Still open (needs a person)
- **Hand-label the 50 roofs and 30 farm patches** by looking at imagery (`docs/validation/LABELLING_GUIDE.md`). Then run
  `python src/validation_report.py` and `python pitch/pitch_numbers.py`, and commit. Until then the app and the pitch show validation as pending.
- Re-snapshot the adoption tracker closer to the deadline (`python src/fetch_data.py --refresh-tracker --skip-farms`, or
  `src/fetch_adoption.py --refresh-tracker` then `src/clean_adoption.py` and `src/build_app_data.py`). Note that `build_app_data.py`
  also rewrites `big_roofs.csv`: if its bytes change, the roof sample's pinned SHA-256 test fails.
