# Team plan: three devices, zip hand-offs, no merge conflicts (until 13 Dec 2026)

Goal: add two site-finding layers to the explorer, and make every number in them traceable and validated.

| Device | Part | Gets | Sends back |
|---|---|---|---|
| **A** (owner machine) | Rooftop site finder (done), integration, deploy | - | - |
| **B** | Ground-mounted solar farm screening: data, pipeline, model, tab | base zip from A | `handoff_B_<time>.zip` to A |
| **C** | Provenance, Methods text, validation (hand-checks), README, pitch | base zip from A | `handoff_C_<time>.zip` to A |

**No GitHub for B and C.** Device A sends a base zip and gets hand-off zips back. **Only A integrates, and only A pushes to GitHub** (`main` auto-deploys to Render).

## 0. The hand-off workflow (tools/team_handoff.py, standard library only)

1. **A** builds the base zip: `python tools/team_handoff.py make-base`.
   The output, `dist/odisha-solar-team-base-<id>.zip`, holds the committed project plus `docs/team_base_manifest.json`, a SHA-256 for every file.
2. **B / C** unzip it, work in the `odisha-solar/` folder, and check often: `python tools/team_handoff.py check B` (or `C`).
   The check lists every file changed since the base and flags any file the device does not own.
3. **B / C** pack when done: `python tools/team_handoff.py pack B --note "what changed"`.
   Packing runs `pytest -q`, refuses if a non-owned file changed, and writes `handoff_B_<time>.zip`. That zip holds only the device's changed files plus `HANDOFF.json`. Send it to A.
   You may send several hand-offs; each one contains all your changes since the base.
4. **A** runs `python tools/team_handoff.py apply <zip> --dry-run` and then without `--dry-run`. Apply rejects the zip if it touches a file outside that device's list, if a file is corrupt, or if A changed that file since the base.
   Then A runs `pytest -q`, reviews `git diff`, and commits.

Raw downloads (`data/raw/`) and intermediates (`data/processed/`) never travel. Only `app/data/` outputs, code, tests and docs do.

## 1. File ownership (the rule that prevents conflicts)

`tools/team_ownership.json` is the authoritative list; the table mirrors it. **A owns every file not listed for B or C.**
Everyone may *read* any file, but may *create, edit or delete* only their own.
If you need a change in someone else's file, write it in `docs/handoff/<your device>_requests.md` (your own file); its owner applies it.

| Owner | Files |
|---|---|
| **A** | Everything else: `app/model.py`, `app/ui.py`, `app/streamlit_app.py`, `app/tab_rooftop.py`, `app/data/meta.json` and the other existing `app/data/*`, `src/process_rooftop_grid.py`, `src/fetch_osm_solar.py`, `src/build_app_data.py`, `src/fetch_data.py`, `tests/test_app.py`, `tests/test_model.py`, `tools/`, `CLAUDE.md`, `.gitignore`, `Dockerfile`, `render.yaml`, `requirements.txt`, `designs/`, `docs/TEAM_PLAN.md`, `docs/handoff/A_*` |
| **B** | `app/farms.py`, `app/tab_farms.py`, `src/fetch_worldcover.py`, `src/fetch_dem.py`, `src/fetch_osm_power.py`, `src/process_farm_sites.py`, `src/build_farm_data.py`, `src/farm_*.py`, `app/data/farm_patches.csv`, `app/data/farm_meta.json`, `tests/test_farms.py`, `requirements-pipeline.txt`, `docs/handoff/B_*` |
| **C** | `DATA.md`, `README.md`, `app/data/DATA-LICENCES.md`, `app/tab_methods.py`, `src/sample_validation.py`, `src/validation_report.py`, `src/validation_*.py`, `app/data/validation_summary.json`, `docs/validation/*`, `tests/test_validation.py`, `pitch/*`, `docs/handoff/C_*` |

`requirements.txt` (the deployed app) stays as is: the app may only use streamlit, plotly, pandas, numpy and pyarrow (pyarrow ships with streamlit).

## 2. How the pieces plug together (already wired in the base)

`app/streamlit_app.py` (A) builds the sidebar and the tabs and calls one module per tab:

```
tab_rooftop.render(data, df, params)                                          # A
tab_farms.sidebar() -> dict ; tab_farms.render(data, df, params, farm_params) # B, loaded only if app/tab_farms.py exists
tab_methods.render(data, df, summary, recon, params, farm_params)             # C (farm_params is None until B's tab exists)
```

- `data` = `model.load_data()`: read-only and shared, so do not mutate it. `df, summary` = `model.compute(...)`: 30 districts, in priority order.
  `params` = `model.Params` as a dict. `recon` = `model.reconciliation(data)`.
- Shared look: import `SEQ, SERIES, TIER, GAP_SCALE, REF_LINE, fmt, get_data` from `app/ui.py`. Do not make new colour schemes.
- When B adds `app/tab_farms.py`, the "Solar farm screening" tab and its sidebar section appear **with no edit to A's files**.
  `tests/test_app.py` already expects the extra tab, and it looks widgets up by key, so new widgets don't break it. (Tested on 3 Dec with a stand-in module.)
- Widget keys: B's start with `farm_`, C's with `meth_`.
- A will not change these signatures, `app/ui.py` names or `app/data` schemas before 13 Dec. If that becomes unavoidable, A sends a new base zip with a changelog.

## 3. Contract: `app/data/farm_patches.csv` (B writes, A and C read)

One row per candidate patch of connected open land. Required columns, in this order. Extra columns may follow, but the app must not depend on them.

| Column | Type | Meaning |
|---|---|---|
| `patch_id` | int, unique | Stable within one build |
| `district` | str | Census-2011 name exactly as in `app/data/district_areas.csv` |
| `lat`, `lon` | float, 5 dp | Patch centroid (WGS84) |
| `xmin`, `ymin`, `xmax`, `ymax` | float, 5 dp | Patch bounding box (WGS84) |
| `area_ha` | float | Computed in an equal-area or UTM projection; name it in `farm_meta.json` |
| `land_basis` | str | `open` = WorldCover shrubland (20) + grassland (30) + bare/sparse (60). `open+crop` = the same plus cropland (40); under PM-KUSUM that is **agrivoltaic (stilt) only**. The same land can appear under both bases. |
| `share_shrub_pct`, `share_grass_pct`, `share_bare_pct`, `share_crop_pct` | float 0-100 | Land-cover mix inside the patch |
| `slope_mean_pct`, `slope_p90_pct` | float | DEM slope in **percent**, the unit the screening literature uses |
| `dist_substation_km` | float | To the nearest OSM `power=substation` |
| `substation_kv` | float or empty | Highest voltage tagged on that substation, in kV |
| `dist_line_km` | float | To the nearest OSM `power=line` |
| `in_protected` | bool | Overlaps an OSM protected area (`boundary=protected_area`, `leisure=nature_reserve`). **Do not use WDPA** (licence). |
| `dist_solar_plant_km` | float | To the nearest existing solar plant (`app/data/osm_solar.csv` with `kind == "plant"`, plus any CC BY source B adds) |

Size budget: `farm_patches.csv` must stay at or under 3 MB. If more patches pass, raise the pipeline's minimum patch area and record it.
The pipeline uses **loose** thresholds, recorded in `farm_meta.json`; the **sidebar sliders** do the real filtering in the app.
Water, built-up, tree cover, wetland and mangrove pixels are never part of a patch.

`app/data/farm_meta.json` (B): `{"built", "projection", "cell_m", "pipeline_thresholds": {...}, "n_patches": {"open": n, "open+crop": n},
"sources": {"worldcover": {"url", "licence", "accessed", "tiles": {"<name>": "<sha256>"}}, "dem": {...}, "osm_power": {"snapshot", "sha256", "licence"}, ...}}`.

Leads for every farm source, licence and threshold are in `docs/handoff/A_farm_sources.md`. Re-verify each one before use.

## 4. Contract: validation (C writes, A shows)

- `src/sample_validation.py` draws the samples with **seed 2026**:
  - 50 roofs from `app/data/big_roofs.csv`, via `model.big_roofs(data, model.Params())`;
  - 30 patches with `land_basis == "open"` from B's interim `farm_patches.csv`. B sends that file straight to C (see timeline); C keeps it at `data/processed/farm_patches_for_sampling.csv`, which never travels.
  Re-running the script reproduces the same rows.
- Labels:
  - `docs/validation/roof_sample.csv`: `sample_id, district, lat, lon, area_in_meters, label_is_building [yes/no/unsure], label_roof_type [rcc_flat/metal_sheet/tile/thatch/unclear], label_panels_visible [yes/no/unclear], imagery, imagery_date, checker, notes`
  - `docs/validation/farm_sample.csv`: `sample_id, patch_id, district, lat, lon, area_ha, label_open_land [yes/no/unsure], label_current_use [crop/grazing/scrub/bare/water/built/forest/other], label_access_visible [yes/no/unclear], imagery, imagery_date, checker, notes`
- `src/validation_report.py` writes `app/data/validation_summary.json`. For each layer it records `n`, `n_yes`, `precision`, the Wilson 95% interval, label counts and `checked_on`. `tab_methods.render` shows it when the file exists.
- Look, don't copy: record labels only. Put no imagery screenshots in the project or the pitch unless the imagery's licence allows it.

## 5. Timeline

| Date (Dec 2026) | A | B | C |
|---|---|---|---|
| Thu 3 | Send the base zip to B and C | Unzip, set up venv, read | Unzip, set up venv, read |
| Fri 4 - Sat 5 | Polish rooftop tab | Verify sources; download WorldCover, DEM, OSM power | DATA.md/README for rooftop; sample and label 50 roofs |
| Sun 6 - Mon 7 | Help unblock | `process_farm_sites.py`. **By Mon 7, send an interim `farm_patches.csv` and a draft `docs/handoff/B_data_rows.md` straight to C.** | Methods text; roof validation report |
| Tue 8 - Wed 9 | Integrate any early hand-offs | `farms.py`, `tab_farms.py`, tests. **Wed 9: final `handoff_B_*.zip` to A.** | Label 30 patches; farm rows in DATA.md; pitch draft. **Wed 9: `handoff_C_*.zip` to A.** |
| Thu 10 | Apply both hand-offs, full tests, send back fix requests | Fixes as a new hand-off | Fixes as a new hand-off |
| Fri 11 | Refresh the tracker snapshot. With the team's OK, push to GitHub `main` (deploys); check memory on Render | Freeze | Final pitch numbers from the deployed app |
| Sat 12 | Rehearsal, buffer | Rehearsal | Rehearsal |

## 6. Rules for everyone (from CLAUDE.md)

- Authentic data only. Every dataset needs a DATA.md row: source URL, licence read from the primary source, access date, SHA-256. C writes these from B's hand-off rows.
- No figure from memory. Plant sizes, hectares per MW, slope limits and substation distances are either quoted from a saved, hashed primary document or shown as a slider labelled "assumption".
- Rooftop potential and ground-mounted (farm) potential stay separate. Never add farm MW into rooftop totals.
- "Empty" land in land cover is not available land. Ownership, grazing commons, legally designated forest without trees and Fifth Schedule areas are not in the data. Say so next to every farm number.
- `pytest -q` passes before every hand-off, including the headless app run. Packing enforces this.
- No AI co-author lines in commit messages or hand-off notes.

## 7. Integration on device A

```
python tools/team_handoff.py apply handoff_C_....zip --dry-run
python tools/team_handoff.py apply handoff_C_....zip
python tools/team_handoff.py apply handoff_B_....zip --dry-run
python tools/team_handoff.py apply handoff_B_....zip
pytest -q
git add -A && git commit -m "Integrate device B and C hand-offs"
```
`docs/handoff/applied.json` records what was applied, so a later hand-off from the same device replaces the earlier one cleanly.
