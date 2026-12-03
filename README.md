# Odisha Rooftop Solar Opportunity Explorer

**Odisha Energy Innovathon 2027** · deadline 13 Dec 2026

Where should rooftop solar adoption be accelerated in Odisha? This app compares **technical rooftop potential**
(1.67 crore machine-detected building footprints plus NASA solar data) with **actual PM Surya Ghar adoption**,
district by district. It ranks the 30 districts by priority and suggests an action for each one.

- **Users:** OREDA, the four DISCOMs and the state energy department, deciding where to put subsidies,
  awareness camps, installer capacity and pipeline clearing.
- **Built on real, sourced data only.** Every input file is traceable to a saved original with a SHA-256 hash (see [DATA.md](DATA.md)).
  Assumptions are visible sliders, not hidden constants.

> The original planning notes and the problem brief are in [`docs/`](docs/).

## What the app shows

| Tab | Contents |
|---|---|
| Overview | Headline numbers, potential vs adoption scatter with a building-stock baseline, adoption trend with the official anchor point |
| Map | Choropleth of any metric: priority, untapped MW, penetration, conversion, gap vs expected |
| Priority list | Ranked districts, full table, CSV download, comparison against a naive baseline |
| District profile | One district's numbers and rule-based suggested actions |
| Methods & data | Formulas, limitations, tracker vs official consistency check, sources and licences |

## Key results with default assumptions (as of 3 Dec 2026)

- 3.08 lakh systems installed (671.7 MW) and 1.68 lakh applications still pending.
- Upper-bound technical potential is about 31 GW, so about 2.1% of it is installed. The upper bound includes all roof types; see limitations.
- Under-adopting relative to building stock: Koraput, Kandhamal, Nabarangapur and Malkangiri, 52-71% below expected.
- Lowest application-to-install conversion: Anugul (31%) and Kandhamal (34%). These point to a pipeline problem rather than a demand problem.
- **Top-10 priority** (default weights): Koraput, Nabarangapur, Kandhamal, Sundargarh, Anugul, Kendujhar, Malkangiri, Mayurbhanj, Debagarh, Rayagada.
  Compared with a naive "biggest districts first" list, it swaps out districts that are large but already adopting well
  (Ganjam, Baleshwar, Cuttack, Khordha, Balangir, Kalahandi) for districts adopting far below what their building stock predicts.
  Only 4 of 10 districts overlap with the naive list, and the rank correlation between score and building count is 0.12.
- The building-stock baseline explains only part of adoption (R² 0.55, leave-one-out median error 56%). Treat the gaps as leads to investigate, not verdicts.
  The southern districts that rank highest may have more kutcha roofs or lower incomes. Census roof-material data (next step) is needed to separate a barrier from an unsuitable building stock.

## Run locally

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

The app needs only `app/data/` (about 150 KB, committed). It does not need the raw data.

## Deploy

The app is a stateless Streamlit app with no secrets, so any of these works:

- **Streamlit Community Cloud:** New app, pick this repo, main file `app/streamlit_app.py`.
- **Render:** New > Blueprint, pick this repo. `render.yaml` builds the `Dockerfile` with a health check on `/_stcore/health`.
- **Any container host** (Railway, Fly.io, Cloud Run, Hugging Face Spaces):
  `docker build -t odisha-solar . && docker run -p 8501:8501 odisha-solar`. The container honours `$PORT`.

## Rebuild the data from original sources

```bash
pip install -r requirements-pipeline.txt
python src/fetch_data.py                    # first run downloads ~4.6 GB of footprints, then caches
python src/fetch_data.py --refresh-tracker  # also take a fresh district adoption snapshot
pytest -q
```

| Step | Script | Output |
|---|---|---|
| District boundaries (DataMeet, Census 2011) | `src/fetch_boundaries.py` | `data/processed/odisha_districts_2011.geojson` |
| Footprint files covering Odisha | `src/vida_cells.py`, `src/vida_download.py` | 16 GeoParquet files, size-checked |
| Footprints to district bins (streamed, low memory) | `src/process_vida.py` | `data/processed/vida_district_bins.csv` |
| Solar resource (NASA POWER, 30 points) | `src/fetch_nasa_power.py` | `data/processed/nasa_power_districts.csv` |
| Adoption (official PDFs hash-verified, tracker snapshot parsed) | `src/fetch_adoption.py`, `src/clean_adoption.py` | `data/processed/adoption_districts.csv` |
| App bundle | `src/build_app_data.py` | `app/data/*` |

## Method (short)

1. **Candidate rooftops:** footprints of at least 40 m² with Google confidence of at least 0.70. Microsoft footprints are kept because they have no confidence score.
2. **Potential (MW)** = roof area × usable share (0.40) ÷ 10 m² per kWp.
3. **Generation (GWh)** = MW × GHI × 365 × performance ratio (0.75).
4. **Penetration** = installed MW ÷ potential MW. **Conversion** = installs ÷ applications.
5. **Gap** = actual installs ÷ installs expected from building stock (log-log fit across districts) − 1.
6. **Priority** = weighted percentile ranks of gap vs expected (0.35), low penetration (0.30), low conversion (0.15) and untapped MW (0.20).
   The first three are size-adjusted, so the ranking is not just district size.
7. **Suggestions** are transparent rules, listed in the app.

## Limitations

- **Potential is an upper bound.** Roof material (concrete vs thatch or tin), building use and shading are not in the data.
  Census 2011 roof-material tables are the next addition.
- Footprints are ML-detected (Google V3 2023, Microsoft 2024) and contain errors. Boundaries are Census 2011.
- District adoption comes from a **third-party tracker** that reads pmsuryaghar.gov.in. Its **state total** is plausible against the
  official Lok Sabha figure: the implied daily rate between the two is within 11% of the tracker's own rate. The **district split**
  is not independently verified, because no official district source was reachable. The app can switch to official-anchored totals.
- NASA POWER is coarse, so it scales generation but does not differentiate districts.
- No household-level, meter or DISCOM network data are used. Nothing is simulated.

## Design variations (static prototypes)

`designs/` holds 10 visual directions for the website: Glassmorphism, Claymorphism, Neumorphism, Liquid Glass,
Bento Grid, Aurora UI, Neobrutalism, Swiss Style, Material Design 3 and Skeuomorphism. Every page renders the same real numbers
(default assumptions) through `designs/shared/render.js` and `designs/shared/data.js`, which `src/build_design_data.py` generates from the app.
Open `designs/index.html`, or build one shareable file with `python src/bundle_designs.py`. That writes `dist/odisha-solar-designs.html`,
which has everything inlined so you can send a single file, and `dist/odisha-solar-designs.zip`.

## Repository layout

```
app/            Streamlit app (streamlit_app.py), model (model.py), small data bundle (data/)
src/            reproducible data pipeline
tests/          model tests + headless app tests (pytest)
data/           raw/ and processed/ (git-ignored except data/raw/adoption evidence files)
docs/           problem brief, original planning notes
designs/        10 static design variations + gallery (index.html)
DATA.md         provenance, licences, hashes, open issues
```

## Licences and attribution

Building footprints: Google-Microsoft Open Buildings combined by VIDA (**ODbL v1.0**). They contain Google Open Buildings and Microsoft
Global ML Building Footprints. Derived databases must stay under ODbL with attribution.
Boundaries: DataMeet India community (CC BY 4.0). Solar data: NASA Langley Research Center POWER Project.
Adoption: Parliament of India / MNRE (Lok Sabha USQ 1698); Solentra tracker (third-party).
