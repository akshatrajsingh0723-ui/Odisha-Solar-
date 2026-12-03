# Team plan: three devices, no merge conflicts (until 13 Dec 2026)

Goal: add two site-finding layers to the explorer, and make every number in them traceable and validated.

| Device | Part | Branch | Integrates? |
|---|---|---|---|
| **A** (owner machine) | Rooftop site finder (done on `team/base`), integration, deploy | `team/base` | **Yes. Only A merges and only A pushes `main`.** |
| **B** | Ground-mounted solar farm screening: data, pipeline, model, tab | `feat/farm-screening` (from `team/base`) | No |
| **C** | Provenance, Methods text, validation (hand-checks), README, pitch | `feat/docs-validation` (from `team/base`) | No |

`main` auto-deploys to Render. **B and C never push `main`, never merge other branches, and never rebase `team/base`.** They push only their own branch.

## 1. File ownership (the rule that prevents conflicts)

A file has exactly one owner. Everyone may *read* any file. You may only *create or edit* files in your own column.
If you need a change in someone else's file, write it in `docs/handoff/<your device>_requests.md` (your own file); the owner applies it.

| Owner | Files |
|---|---|
| **A** | `app/model.py`, `app/ui.py`, `app/streamlit_app.py`, `app/tab_rooftop.py`, `src/process_rooftop_grid.py`, `src/fetch_osm_solar.py`, `src/build_app_data.py`, `src/fetch_data.py`, `app/data/meta.json` and every `app/data/*` file not listed below, `tests/test_app.py`, `tests/test_model.py`, `CLAUDE.md`, `.gitignore`, `Dockerfile`, `render.yaml`, `requirements.txt`, `designs/`, `docs/TEAM_PLAN.md` |
| **B** | `app/farms.py`, `app/tab_farms.py`, `src/fetch_worldcover.py`, `src/fetch_dem.py`, `src/fetch_osm_power.py`, `src/process_farm_sites.py`, `src/build_farm_data.py`, `app/data/farm_patches.csv`, `app/data/farm_meta.json`, `tests/test_farms.py`, `requirements-pipeline.txt`, `docs/handoff/B_*.md` |
| **C** | `DATA.md`, `README.md`, `app/data/DATA-LICENCES.md`, `app/tab_methods.py`, `src/sample_validation.py`, `src/validation_report.py`, `app/data/validation_summary.json`, `docs/validation/`, `tests/test_validation.py`, `pitch/`, `docs/handoff/C_*.md` |

Not listed = ask A first. Raw downloads go under `data/raw/` and intermediates under `data/processed/`: both are git-ignored, so they never conflict.
`requirements.txt` (the deployed app) stays as is: the app may only use streamlit, plotly, pandas, numpy and pyarrow (pyarrow ships with streamlit).

## 2. How the pieces plug together (already wired on `team/base`)

`app/streamlit_app.py` (A) builds the sidebar and tabs and calls one module per tab:

```
tab_rooftop.render(data, df, params)                                   # A
tab_farms.sidebar() -> dict ; tab_farms.render(data, df, params, farm_params)   # B, loaded only if app/tab_farms.py exists
tab_methods.render(data, df, summary, recon, params, farm_params)     # C (farm_params is None until B's tab exists)
```

- `data` = `model.load_data()` (read-only, shared; do not mutate). `df, summary` = `model.compute(...)` (30 districts, priority order).
  `params` = `model.Params` as a dict. `recon` = `model.reconciliation(data)`.
- Shared look: import `SEQ, SERIES, TIER, GAP_SCALE, REF_LINE, fmt, get_data` from `app/ui.py`. Do not define new colour schemes.
- `app/streamlit_app.py` checks `importlib.util.find_spec("tab_farms")`. When B adds `app/tab_farms.py`, the "Solar farm screening" tab and its sidebar section appear with **no edit to A's files**.
- Every widget key in B's module starts with `farm_`; every widget key in C's module starts with `meth_`.

## 3. Contract: `app/data/farm_patches.csv` (B writes, A and C read)

One row per candidate patch (connected open land). Required columns, in this order. Extra columns may follow; the app must not depend on them.

| Column | Type | Meaning |
|---|---|---|
| `patch_id` | int, unique | Stable within one build |
| `district` | str | Census-2011 name exactly as in `app/data/district_areas.csv` |
| `lat`, `lon` | float, 5 dp | Patch centroid (WGS84) |
| `xmin`, `ymin`, `xmax`, `ymax` | float, 5 dp | Patch bounding box (WGS84) |
| `area_ha` | float | Area computed in an equal-area or UTM projection (say which in `farm_meta.json`) |
| `land_basis` | str | `open` = WorldCover shrubland (20) + grassland (30) + bare/sparse (60). `open+crop` = the same plus cropland (40). The same land can appear under both bases. |
| `share_shrub_pct`, `share_grass_pct`, `share_bare_pct`, `share_crop_pct` | float 0-100 | Land-cover mix inside the patch |
| `slope_mean_deg`, `slope_p90_deg` | float | From the DEM |
| `dist_substation_km` | float | To the nearest OSM `power=substation` |
| `substation_kv` | float or empty | Highest voltage tagged on that substation, kV |
| `dist_line_km` | float | To the nearest OSM `power=line` |
| `in_protected` | bool | Overlaps an OSM protected area (`boundary=protected_area`, `leisure=nature_reserve`) or another excluded source named in `farm_meta.json` |
| `dist_solar_plant_km` | float | To the nearest existing solar plant (`app/data/osm_solar.csv`, `kind == "plant"`, plus any other dataset B adds) |

Size budget: `farm_patches.csv` ≤ 3 MB. If more patches pass, raise the pipeline's minimum patch area and record it.
The pipeline uses **loose** thresholds (record them in `farm_meta.json`). The **sidebar sliders** do the real filtering in the app.
Water, built-up, tree cover, wetland and mangrove pixels are never part of a patch.

`app/data/farm_meta.json` (B): `{"built", "projection", "cell_m", "pipeline_thresholds": {...}, "n_patches": {"open": n, "open+crop": n},
"sources": {"worldcover": {"url", "licence", "accessed", "tiles": {"<name>": "<sha256>"}}, "dem": {...}, "osm_power": {"snapshot", "sha256", "licence"}, ...}}`.

## 4. Contract: validation (C writes, A shows)

- `src/sample_validation.py` draws the samples with **seed 2026**: 50 roofs from `app/data/big_roofs.csv` (filtered with default `Params`), and 30 patches from `app/data/farm_patches.csv` (`land_basis == "open"`, default `FarmParams`). Re-running it reproduces the same rows.
- Labels go in `docs/validation/roof_sample.csv` (`sample_id, district, lat, lon, area_in_meters, label_is_building [yes/no/unsure], label_roof_type [rcc_flat/metal_sheet/tile/thatch/unclear], label_panels_visible [yes/no/unclear], imagery, imagery_date, checker, notes`) and `docs/validation/farm_sample.csv` (`sample_id, patch_id, district, lat, lon, area_ha, label_open_land [yes/no/unsure], label_current_use [crop/grazing/scrub/bare/water/built/forest/other], label_access_visible [yes/no/unclear], imagery, imagery_date, checker, notes`).
- `src/validation_report.py` writes `app/data/validation_summary.json`: per layer `n`, `n_yes`, `precision`, Wilson 95% interval, label counts, `checked_on`. `tab_methods.render` shows it if the file exists.
- Look, don't copy: record labels only. No imagery screenshots go into the repo or the pitch unless the imagery's licence allows it.

## 5. Timeline

| Date (Dec 2026) | A | B | C |
|---|---|---|---|
| Thu 3 | Push `team/base` (rooftop finder + this plan) | Clone, read, set up venv | Clone, read, set up venv |
| Fri 4 - Sat 5 | Polish rooftop tab, design pages | Verify sources and licences; download WorldCover, DEM, OSM power | DATA.md and README for rooftop; sample and label 50 roofs |
| Sun 6 - Mon 7 | Help unblock | `process_farm_sites.py`; **push a first `farm_patches.csv` by Mon 7** so C can sample | Methods text; roof validation report |
| Tue 8 - Wed 9 | Dry-run merges of both branches | `farms.py`, `tab_farms.py`, tests; hand-off rows in `docs/handoff/B_data_rows.md` | Label 30 farm patches; DATA.md farm rows from B's hand-off; pitch draft |
| Thu 10 | **Integrate** B and C into `team/base`, full tests | Fix what A reports | Fix what A reports |
| Fri 11 | Refresh tracker snapshot; with the team's OK, merge to `main` (deploys) | Freeze | Pitch numbers taken from the deployed app |
| Sat 12 | Rehearsal, buffer | Rehearsal | Rehearsal |

## 6. Rules for everyone (from CLAUDE.md)

- Authentic data only. Every dataset needs a DATA.md row (C writes it from your hand-off): source URL, licence read from the primary source, access date, SHA-256.
- No figure from memory: plant sizes, hectares per MW, slope limits, substation distances are either quoted from a saved, hashed primary document or shown as a slider labelled "assumption".
- Keep rooftop potential and ground-mounted (farm) potential as separate metrics. Never add farm MW into rooftop totals.
- "Empty" land in land cover is not available land: ownership, grazing commons, legally designated forest without trees and Fifth Schedule areas are not in the data. Say so next to every farm number.
- `pytest -q` passes before every push, including the headless app run.
- Commit messages: plain and descriptive. No AI co-author lines.

## 7. Integration on device A (Thu 10)

```
git fetch origin
git switch team/base
git merge --no-ff origin/feat/docs-validation
git merge --no-ff origin/feat/farm-screening
python src/build_app_data.py && pytest -q
```
Before merging, A checks each branch touches only its owner's files:
`git diff --name-only team/base...origin/feat/farm-screening` (and the same for `feat/docs-validation`).
A file outside the list is sent back, not merged. `tests/test_app.py` already expects one more tab when `app/tab_farms.py` exists. Then A pushes `team/base`.
`main` is updated only after the whole team has reviewed the integrated app.
