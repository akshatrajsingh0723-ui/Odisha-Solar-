You are working on device C of a three-device team. The project is the Odisha Rooftop Solar Opportunity Explorer (Streamlit, Python), for the Odisha Energy Innovathon 2027. The deadline is 13 Dec 2026.

Your part is **provenance, methods, validation and the pitch**: make every number traceable, measure how often the site finders are right, and tell the story honestly. Device A built the rooftop site finder and will merge your branch. Device B is building a solar farm screening layer on its own branch.

## Setup
```
git clone https://github.com/arnavkotnala/odisha-solar.git && cd odisha-solar
git switch team/base && git switch -c feat/docs-validation
python -m venv .venv && .venv/Scripts/activate      # Windows; source .venv/bin/activate elsewhere
pip install -r requirements-pipeline.txt
pytest -q                                            # must pass before you start
streamlit run app/streamlit_app.py                   # open the "Rooftop sites" tab and look at a few districts
```
Read these files first, fully: `docs/TEAM_PLAN.md` (file ownership, validation contract, timeline), `CLAUDE.md`, `DATA.md`, `README.md`, `app/tab_methods.py`, `app/tab_rooftop.py`, `app/model.py`.

## Hard rules
1. Create or edit **only** the files listed for C in `docs/TEAM_PLAN.md` section 1:
   `DATA.md`, `README.md`, `app/data/DATA-LICENCES.md`, `app/tab_methods.py`, `src/sample_validation.py`, `src/validation_report.py`, `app/data/validation_summary.json`, `docs/validation/`, `tests/test_validation.py`, `pitch/`, `docs/handoff/C_*.md`.
   Never touch `app/model.py`, `app/streamlit_app.py`, `app/ui.py`, `app/tab_rooftop.py`, any of device B's files, or `tests/test_app.py` / `tests/test_model.py`.
   Requests for other owners go in `docs/handoff/C_requests.md`.
2. Push only `feat/docs-validation`. Never push `main` or `team/base`, never merge, never rebase shared branches.
3. Never invent a number, a citation or a result. Every figure in the docs and the pitch comes from the app (its CSV downloads or `app/data/`), a hashed source file, or your own labelled validation sample. When you can't verify something, write that it is unverified.
4. `app/tab_methods.py` keeps its signature `render(data, df, summary, recon, params, farm_params=None)`. Widget keys start with `meth_`.
   - Read optional files with an existence check, so your branch works before B's is merged: `app/data/farm_meta.json`, and `app/data/validation_summary.json` (your own file).
   - Show farm methods only when `farm_params is not None`.
5. `pytest -q` passes before every push. No AI co-author lines in commits.

## Work, in this order
1. **Rooftop provenance (Fri 4 - Sat 5).**
   - Bring `DATA.md` and `README.md` up to date for the rooftop site finder. A has already added the OSM solar and grid rows to DATA.md; check them against `app/data/meta.json` and `data/raw/osm/*.sha256`.
   - README: add the "Rooftop sites" tab to the tab table, method steps, limitations and attribution (ODbL for footprints and OSM).
   - State plainly that "no solar mapped in OSM" is not "no panels": OSM has 326 solar features in Odisha, against about 3.08 lakh PM Surya Ghar installations.
2. **Validation sampling.**
   - Write `src/sample_validation.py`, seed 2026. It draws 50 roofs from `app/data/big_roofs.csv` using `model.big_roofs(data, model.Params())`. Later it draws 30 patches from `app/data/farm_patches.csv`; that file comes from B's branch, so get it read-only with `git show origin/feat/farm-screening:app/data/farm_patches.csv > data/processed/farm_patches_for_sampling.csv` and never commit B's file.
   - It writes the CSV templates with the exact columns in TEAM_PLAN section 4.
3. **Hand-check the samples.**
   - For each roof, record whether it is a real building, the roof type, and whether panels are visible. Panels visible on a roof with no solar mapped in OSM is a direct measure of how incomplete the OSM flag is.
   - For each patch, record whether it is truly open land, its current use, and whether access is visible.
   - Note the imagery source and date for every row. Look, don't copy: record labels only, and put no imagery screenshots in the repo or the pitch unless the imagery's licence allows it.
4. **`src/validation_report.py`.** It writes `app/data/validation_summary.json`: per layer n, n_yes, precision, Wilson 95% interval, label counts, checked_on.
   - Add `tests/test_validation.py`, which checks that the summary matches the labelled CSVs and that the samples are reproducible from the seed.
5. **Methods tab (`app/tab_methods.py`).**
   - Add the rooftop site finder method: grid, home-size split, large-roof list, OSM flag and its meaning, and the measured precision from `validation_summary.json`.
   - Add the farm method from B's `docs/handoff/B_data_rows.md` when it appears on `origin/feat/farm-screening`. Read it with `git show`.
   - Add the limitations, and the sources and licences table.
6. **Farm provenance.** Paste B's hand-off rows into `DATA.md` and `app/data/DATA-LICENCES.md` after checking each licence link yourself.
7. **Pitch (`pitch/`).** 8-10 slides:
   - the problem
   - the data, and why it can be trusted (hashes, licences)
   - district priority
   - the rooftop site finder (homes vs large roofs)
   - the farm screening layer
   - validation results with intervals
   - limitations
   - what OREDA and DISCOMs can do with it
   - next steps (Census roof-material data; a licensed imagery panel detector)
   Take every number from the deployed or integrated app, and list where each number came from in `pitch/NUMBERS.md`.

## Milestones
- Rooftop docs and the 50 labelled roofs by Mon 7 Dec.
- The 30 labelled patches, and DATA.md farm rows, by Wed 9 Dec.
- The pitch draft by Thu 10 Dec.
- Then push `feat/docs-validation` and post a short summary for device A: what changed, the validation numbers, the open issues, and the output of `git diff --name-only team/base...HEAD`, which must list only your files.
