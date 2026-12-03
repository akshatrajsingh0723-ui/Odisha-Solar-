# Project rules for Claude (and humans)

Odisha Rooftop Solar Opportunity Explorer, Odisha Energy Innovathon 2027. Deadline **13 Dec 2026**, team of 5.

## Non-negotiables
- **Authentic data only.** Never invent, estimate-and-hide, or simulate data. Every dataset needs a row in `DATA.md`
  with source URL, licence read from the primary source, access date, and SHA-256 for saved files.
- Third-party data must be labelled as such everywhere it appears, both in the app and in the pitch.
- Keep **technical potential** and **adoption opportunity** as separate metrics.
- Every assumption is a named parameter in `app/model.py::Params` with a sidebar control. No magic constants.
- The official adoption anchor is Lok Sabha USQ 1698 (as on 27-07-2026, Odisha 143,890 installs). District numbers come from
  the Solentra tracker snapshot (third-party). Do not mix them silently.

## Layout
- `app/` is the deployable Streamlit app. It reads only `app/data/`, which is small and committed.
- `src/` is the pipeline. Run `python src/fetch_data.py` to rebuild `app/data/`. `data/raw` and `data/processed` are git-ignored,
  except `data/raw/adoption/` (small evidence files).
- `tests/` run with `pytest -q`. This includes a headless app run. Keep it passing before every commit.

## Team split (until 13 Dec 2026)
Three devices work in parallel with fixed file ownership (`tools/team_ownership.json`); read `docs/TEAM_PLAN.md` before editing anything.
Devices B and C get a base zip and send hand-off zips back (`tools/team_handoff.py`); they never use GitHub.
Device A (this repo's owner machine) applies hand-offs and is the only one that pushes to GitHub (Render auto-deploys `main`).
Solar-farm assumptions live in `app/farms.py::FarmParams` (device B), each with a sidebar control in `app/tab_farms.py`.

## Working notes
- Use the venv: `.venv/Scripts/python` on Windows.
- Memory is limited on the main dev machine. Stream large parquet files in batches (see `src/process_vida.py`) and never load all footprints at once.
- Footprint licence is ODbL. Keep the attribution lines in the app's Methods tab and in README.
- Open items are tracked at the bottom of `DATA.md`.
