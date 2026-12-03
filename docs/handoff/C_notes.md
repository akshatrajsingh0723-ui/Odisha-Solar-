# Device C: status and hand-off notes

Base `cd7d2a1`. Device C owns provenance, the Methods text, validation (hand-checks), the README and the pitch (see `docs/TEAM_PLAN.md`).

## Done (4 Dec 2026)
- **Rooftop provenance.** The OSM and rooftop-grid rows in `DATA.md` were checked against `app/data/meta.json`, the `.sha256` file
  and the data, and all match (DATA.md → "Provenance check by device C").
  - The licences were re-read at the primary sources: OSM ODbL at openstreetmap.org/copyright, VIDA ODbL on source.coop,
    DataMeet CC BY 4.0 in the repo README.
  - New finding: 211 of the 263 OSM generators are one cluster in Rayagada, so feature counts are not installation counts.
  - Gap found: the footprints, boundaries and NASA POWER inputs have no SHA-256. The claims were corrected, and the hashes are
    requested from device A.
- **README:**
  - added the Rooftop sites tab, its method, validation, limitations and attribution;
  - fixed the app data size (5.3 MB, not 150 KB) and the "every file hashed" claim;
  - stated that the large-roof list is capped (the 300 largest per district; 43,827 large roofs exist);
  - softened the unsupported claims about pending applications and "pipeline, not demand".
- **Validation sampling:**
  - `src/sample_validation.py` drew 50 roofs (seed 2026) from the 8,727 roofs the app lists with default settings.
  - The template is at `docs/validation/roof_sample.csv`, the draw is recorded in `docs/validation/sample_meta.json`, and the
    labelling rules are in `docs/validation/LABELLING_GUIDE.md`.
- **Report:** `src/validation_report.py` writes `app/data/validation_summary.json`. It checks the labels: allowed values, sample_id
  order with no gaps, real past dates, no ground-level imagery, UTF-8. A layer's `checked_on` date stays the same until its labels
  change, and the summary holds nothing from device B's files.
- **Methods tab:**
  - rooftop site finder method, including the cap;
  - validation results (interim results marked as such);
  - the farm method, only when `farm_params is not None`;
  - limitations, and a sources table with licence links.
  - It survives missing, unreadable or malformed optional files.
- **Pitch draft:** `pitch/slides_template.md` → `python pitch/pitch_numbers.py` → `pitch/slides.md` (Marp) and `pitch/NUMBERS.md`.
  Every figure comes from the app, and the script rejects digits typed into the template.
- **Independent review, two rounds:** reviewers re-derived the numbers and confirmed 43 issues, then 18 more after the fixes
  (wording, robustness, licence attribution, statistics, test brittleness). All are fixed in device C's files, except what
  needs device A: SHA-256 hashes for footprints, boundaries and NASA POWER, and access dates for NASA POWER and the Lok Sabha
  annexure (`C_requests.md` §3; DATA.md open item 7). DATA.md now gives the download URL each pipeline script uses.

## Open
1. **Label the 50 roofs** (due Mon 7 Dec), in order from R01 (see the guide). Then run `python src/validation_report.py` and
   `python pitch/pitch_numbers.py`.
2. **From device B**, due Mon 7 Dec: the interim `farm_patches.csv` and `B_data_rows.md`. Then:
   - save the CSV as `data/processed/farm_patches_for_sampling.csv` and run `python src/sample_validation.py farms`;
   - label the 30 patches;
   - copy B's rows into DATA.md and DATA-LICENCES.md, checking each licence link, including the hashed PM-KUSUM guideline the
     "agrivoltaic (stilt) only" rule rests on;
   - replace the contract-based farm method text in `app/tab_methods.py` with B's method paragraph, and add the WorldCover and
     Copernicus DEM attribution notices.
3. Wed 9 Dec: `python tools/team_handoff.py pack C --note "..."` and send the zip to device A.
4. Thu 10 to Fri 11, on the integrated base:
   - re-run `python pitch/pitch_numbers.py` and finish the pitch;
   - check that the farm sample is still in the shipped layer: `test_farm_sample_is_in_the_shipped_farm_layer` runs once
     `app/data/farm_patches.csv` is present.
5. Optional: a second checker re-labels about 10 roofs without seeing the first labels; record the agreement here.

## Requests to device A
See `docs/handoff/C_requests.md`:
- a small OSM double count in `rooftop_cells()`;
- keep `big_roofs.csv` and three `Params` defaults unchanged, or tell device C;
- hashes for the unhashed inputs;
- tell device C if B's final farm build differs from the interim one.
