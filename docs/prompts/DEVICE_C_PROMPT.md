You are working on device C of a three-device team. The project is the Odisha Rooftop Solar Opportunity Explorer (Streamlit, Python), for the Odisha Energy Innovathon 2027. The deadline is 13 Dec 2026.

Your part is **provenance, methods, validation and the pitch**: make every number traceable, measure how often the site finders are right, and tell the story honestly.
- Device A built the rooftop site finder and puts the final app together.
- Device B is building a solar farm screening layer.

You never use GitHub. You received a base zip from device A, and you send a hand-off zip back.

## Setup (Windows; on macOS/Linux use `source .venv/bin/activate`)
```
# unzip odisha-solar-team-base-<id>.zip, then:
cd odisha-solar
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-pipeline.txt
pytest -q                               # must pass before you start
python tools/team_handoff.py check C    # should report 0 changes
streamlit run app/streamlit_app.py      # open the "Rooftop sites" tab and look at a few districts
```
Read these fully first:
- `docs/TEAM_PLAN.md`: the workflow, file ownership, the validation contract and the timeline.
- `CLAUDE.md`, `DATA.md`, `README.md`, `app/tab_methods.py`, `app/tab_rooftop.py`, `app/model.py`, `tools/team_ownership.json`.

## Hard rules
1. Create, edit or delete **only** device C's files (`tools/team_ownership.json`):
   - `DATA.md`, `README.md`, `app/data/DATA-LICENCES.md`, `app/tab_methods.py`
   - `src/sample_validation.py`, `src/validation_report.py`, `src/validation_*.py`
   - `app/data/validation_summary.json`, `docs/validation/*`, `tests/test_validation.py`
   - `pitch/*`, `docs/handoff/C_*`

   Run `python tools/team_handoff.py check C` after each work session. If it flags a file, restore that file from the base zip.
   Changes you need in other files go in `docs/handoff/C_requests.md`.
2. Never invent a number, a citation or a result. Every figure in the docs and the pitch comes from one of:
   - the app: its CSV downloads or `app/data/`
   - a hashed source file
   - your own labelled validation sample

   When something can't be verified, write that it is unverified.
3. `app/tab_methods.py` keeps its signature `render(data, df, summary, recon, params, farm_params=None)`. Widget keys start with `meth_`.
   - Read optional files only after an existence check: `app/data/farm_meta.json` (B's) and `app/data/validation_summary.json` (yours).
   - Show farm methods only when `farm_params is not None`.
4. Keep `pytest -q` passing. No AI co-author lines anywhere.

## Work, in this order
1. **Rooftop provenance (Fri 4 - Sat 5).**
   - Check the OSM solar and rooftop-grid rows that A already added to DATA.md against `app/data/meta.json` and `data/raw/osm/*.sha256`.
   - README: add the "Rooftop sites" tab to the tab table, plus its method steps, limitations and attribution (ODbL for the footprints and OSM).
   - State plainly that "no solar mapped in OSM" does not mean "no panels". OSM has 326 solar features in Odisha, against about 3.08 lakh PM Surya Ghar installations.
2. **Validation sampling: `src/sample_validation.py`, seed 2026.**
   - Draw 50 roofs from `app/data/big_roofs.csv` via `model.big_roofs(data, model.Params())`.
   - Later, draw 30 patches with `land_basis == "open"` from the interim `farm_patches.csv` that device B sends you by Mon 7. Save it as `data/processed/farm_patches_for_sampling.csv`; it never goes in your hand-off.
   - Write the CSV templates with exactly the columns in TEAM_PLAN section 4.
3. **Hand-check the samples.**
   - Roofs: is it a real building, what is the roof type, and are panels visible? Panels visible on a roof with no solar mapped in OSM directly measures how incomplete the OSM flag is.
   - Patches: is it truly open land, what is its current use, and is access visible?
   - Note the imagery source and date for every row. Look, don't copy: record labels only, and put no imagery screenshots in the project or pitch unless the imagery's licence allows it.
4. **`src/validation_report.py`.** It writes `app/data/validation_summary.json` with, for each layer: n, n_yes, precision, the Wilson 95% interval, label counts and checked_on.
   Add `tests/test_validation.py`: the summary must match the labelled CSVs, and the samples must reproduce from the seed.
5. **Methods tab (`app/tab_methods.py`).**
   - Add the rooftop site finder method: the grid, the home-size split, the large-roof list, the OSM flag and its meaning, and the measured precision from `validation_summary.json`.
   - Add the farm method from B's `docs/handoff/B_data_rows.md`. B sends it with the interim CSV, and the final version arrives at A.
   - Add the limitations, and the sources and licences table.
6. **Farm provenance.** Copy B's rows into `DATA.md` and `app/data/DATA-LICENCES.md`, checking each licence link yourself.
7. **Pitch (`pitch/`), 8-10 slides.**
   - the problem
   - the data, and why it can be trusted (hashes, licences)
   - district priority
   - the rooftop site finder (homes vs large roofs)
   - the farm screening layer
   - the validation results with intervals
   - the limitations
   - what OREDA and DISCOMs can do with it
   - next steps: Census roof-material data, and a panel detector trained on licensed imagery

   Take every number from the integrated or deployed app. List where each number came from in `pitch/NUMBERS.md`.

## Deliveries
- By Mon 7 Dec: the rooftop docs done and 50 roofs labelled.
- **By Wed 9 Dec: hand-off to device A.** Run `python tools/team_handoff.py pack C --note "<what changed; validation numbers; open issues>"` and send the `handoff_C_<time>.zip` it writes.
  If A asks for fixes, change your files and pack again. Each hand-off contains all your changes since the base.
- Thu 10 - Fri 11: finish the pitch from the integrated app (A sends you the numbers or a fresh base zip). Send it as another hand-off.
