# Odisha Rooftop Solar Opportunity Explorer

**Odisha Energy Innovathon 2027** · deadline 13 Dec 2026

Where should rooftop solar adoption be accelerated in Odisha? This app compares **technical rooftop potential**
(1.67 crore machine-detected building footprints plus NASA solar data) with **actual PM Surya Ghar adoption**,
district by district. It ranks the 30 districts by priority and suggests an action for each one. Inside a district it lists
candidate roofs, and a separate layer screens open land for ground-mounted solar farms (never added to rooftop potential).
The **Site analysis** tab answers the same question for any point: tap the map, search a place or type coordinates, and press Analyse.

**Live map website: https://arnavkotnala.github.io/odisha-solar/** (free on GitHub Pages; no server, loads instantly).
A full-screen dark map of the same data with the default assumptions:
- blue dots are solar panels mapped in OpenStreetMap, and panel icons are mapped solar plants
- hover a district or city for its numbers, click a district for its stats, double-click for the Odisha totals
- click any spot and choose **Rooftop solar** (how many home-size and large roofs, a typical home system and its kWh) or
  **Solar farm** (open land that passes the screening, MW and kWh a year, nearest substation)

The website lives in [`site/`](site/). `python src/build_site.py` writes its data from the app's own Python (`app/model.py`, `app/farms.py`),
and `tests/test_site_parity.py` checks that the browser's sums equal `app/site_analysis.py` at random points.
`python tools/check_site.py` drives it in Chromium (hover, click, double-click, both analyses, search, theme, mobile, console errors).
The Streamlit app below stays the adjustable tool, with every assumption as a slider.

- **Users:** OREDA, the four DISCOMs and the state energy department, deciding where to put subsidies,
  awareness camps, installer capacity and pipeline clearing.
- **Built on real, sourced data only.** Every input has a row in [DATA.md](DATA.md) with its source and licence.
  The adoption evidence (Lok Sabha annexure, tracker snapshot), the OpenStreetMap snapshots and the land-cover and elevation tiles
  carry SHA-256 hashes. The footprint, boundary and NASA POWER files are listed with SHA-256, size and file timestamp in
  [`docs/input_sha256.txt`](docs/input_sha256.txt). Where no fetch log exists, the access date is a file timestamp, and DATA.md says so.
  The physical assumptions, filters and weights are visible sliders, not hidden constants.

> The original planning notes and the problem brief are in [`docs/`](docs/).

## What the app shows

| Tab | Contents |
|---|---|
| Overview | Headline numbers, potential vs adoption scatter with a building-stock baseline, adoption trend with the official anchor point |
| Site analysis | Pick any point in Odisha (tap the map, search one of 13,030 place names, or type coordinates), set a radius and press **Analyse this area**: candidate rooftops and their potential, the listed large roofs, open land for a ground-mounted plant (separate figure), the nearest mapped substation and the solar yield, with a map, tables and a CSV download |
| Map | Choropleth of any metric: priority, untapped MW, penetration, conversion, gap vs expected |
| Priority list | Ranked districts, full table, CSV download, comparison against a naive baseline |
| District profile | One district's numbers and rule-based suggested actions |
| Rooftop sites | Inside one district: a ~1 km grid of candidate roofs (home-size vs larger), the largest single roofs with coordinates and map links, solar already mapped in OpenStreetMap, CSV downloads |
| Solar farm screening | Candidate open-land patches for ground-mounted plants (ESA WorldCover, Copernicus DEM, OSM grid), filtered by area, slope, substation distance, protected areas and distance from existing plants; indicative MW and GWh; ranked table and CSV download. A screening layer, not site approval |
| Methods & data | Formulas, rooftop site finder method, hand-check validation results, limitations, tracker vs official consistency check, sources and licences |

## Key results with default assumptions (as of 3 Dec 2026)

- 3.08 lakh systems installed (671.7 MW). Applications exceed installations by 1.68 lakh (third-party tracker). That is not a verified
  backlog: the daily gap moved between 1.65 and 2.14 lakh over the last 7 readings, and no free source says which applications are live.
- Upper-bound technical potential is about 31 GW, so about 2.1% of it is installed. The upper bound includes all roof types; see limitations.
- District figures below (gaps against the baseline, conversion, Top-10, the leave-one-out check) use the district split of the
  **third-party** Solentra tracker (3 Dec 2026). Only its state total is cross-checked against the official figure, so the district
  split is not independently verified.
- Under-adopting relative to building stock: Koraput, Kandhamal, Nabarangapur and Malkangiri, 52-71% below expected.
- Lowest application-to-install conversion: Anugul (31%) and Kandhamal (34%). These are the first places to check where applications
  stall. The data cannot say at which step, or rule out applications that were dropped or rejected.
- **Top-10 priority** (default weights): Koraput, Nabarangapur, Kandhamal, Sundargarh, Anugul, Kendujhar, Malkangiri, Mayurbhanj, Debagarh, Rayagada.
  Compared with a naive "biggest districts first" list, it swaps out six large districts for smaller ones that are 27-71% below what
  their building stock predicts (Koraput, Kandhamal, Nabarangapur, Malkangiri, Debagarh, Rayagada). Four of the six dropped are above
  their baseline (Baleshwar, Ganjam, Khordha, Cuttack); the other two are near or modestly below it and rank just outside the top 10
  (Balangir 11th, Kalahandi 12th). Only 4 of 10 districts overlap with the naive list, and the rank correlation between score and
  building count is 0.12.
- The building-stock baseline explains only part of adoption (R² 0.55). Checked leave-one-out, a typical district's installs land within
  a factor of 1.56 of the baseline (median error 56%); the four districts above miss it by a factor of 2.1-3.5. Treat the gaps as leads to investigate, not verdicts.
  The southern districts that rank highest may have more kutcha roofs or lower incomes. Census roof-material data (next step) is needed to separate a barrier from an unsuitable building stock.
- **Rooftop site finder:** 81.17 lakh candidate roofs in 98,579 grid cells of about 1 km. 94.7% of them are home-size (under 200 m²), holding 80.5% of the candidate roof area.
  Odisha has 43,827 candidate roofs of at least 500 m² (about 1,885 MWp, upper bound). The app lists only the 300 largest per district
  (27 of 30 districts reach that cap): **8,727 large roofs** with coordinates, about 823 MWp at the default assumptions.
  **Only 1 of these 8,727 has a solar feature mapped in OpenStreetMap within 15 m**, so the OSM flag cannot tell which roofs already have panels.
- **Validation:** 50 of the 8,727 listed large roofs were drawn at random (seed 2026) for hand-checking on imagery. Labelling has not
  started yet (4 Dec 2026). The Methods tab shows the measured precision with its 95% interval once `app/data/validation_summary.json` holds labels.

## Run locally

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

The app needs only `app/data/` (about 5.3 MB, committed; 4.4 MB of it is the rooftop grid). It does not need the raw data.

## Deploy

Step-by-step Render instructions are in [DEPLOY.md](DEPLOY.md). In short: Render → **New → Blueprint** → connect this GitHub repo →
**Apply**. `render.yaml` builds the `Dockerfile` (free plan, branch `main`, health check `/_stcore/health`). There are no secrets or
environment variables to fill in. Any other container host also works:
`docker build -t odisha-solar . && docker run -p 8501:8501 odisha-solar` (the container honours `$PORT`).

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
| Footprints to a ~1 km grid and the largest roofs per district (streamed) | `src/process_rooftop_grid.py` | `data/processed/rooftop_grid.parquet`, `big_roofs.csv` |
| Solar mapped in OpenStreetMap (dated Overpass snapshot + `.sha256`) | `src/fetch_osm_solar.py` (`--refresh` for a new snapshot) | `data/raw/osm/`, `data/processed/osm_solar_odisha.csv` |
| Outlines of those features (dated snapshot + `.sha256`), points moved inside them, hand corrections applied | `src/fetch_osm_solar_geom.py`, `src/solar_positions.py` (also run by `build_app_data.py`) | `data/processed/osm_solar_geom.geojson`, `app/data/osm_solar.csv`, `app/data/osm_solar_geom.geojson` |
| Adoption (official PDFs hash-verified, tracker snapshot parsed) | `src/fetch_adoption.py`, `src/clean_adoption.py` | `data/processed/adoption_districts.csv` |
| App bundle | `src/build_app_data.py` | `app/data/*` |
| Solar farm sources: land cover, elevation, OSM grid, water and protected areas (hashed) | `src/fetch_worldcover.py`, `src/fetch_dem.py`, `src/fetch_osm_power.py`; evidence documents `src/farm_sources.py --fetch` | `data/raw/worldcover/`, `data/raw/dem/`, `data/raw/osm_power/` |
| Solar farm patches (100 m equal-area grid, 8-connected patches) | `src/process_farm_sites.py`, `src/build_farm_data.py` | `app/data/farm_patches.csv`, `app/data/farm_meta.json` |
| SHA-256 of large raw inputs | `src/hash_inputs.py` | `docs/input_sha256.txt` |
| Place names for the Site analysis search (dated Overpass snapshot + `.sha256`) | `src/fetch_osm_places.py`, `src/build_site_picker_data.py` | `app/components/site_picker/places.json`, `odisha.geojson` |
| Validation sample and summary (hand labels in between) | `src/sample_validation.py`, `src/validation_report.py` | `docs/validation/*.csv`, `app/data/validation_summary.json` |

## Method (short)

1. **Candidate rooftops:** footprints of at least 40 m² with Google confidence of at least 0.70. Microsoft footprints are kept because they have no confidence score.
2. **Potential (MW)** = roof area × usable share (0.40) ÷ 10 m² per kWp.
3. **Generation (GWh)** = MW × GHI × 365 × performance ratio (0.75).
4. **Penetration** = installed MW ÷ potential MW. **Conversion** = installs ÷ applications.
5. **Gap** = actual installs ÷ installs expected from building stock (log-log fit across districts) − 1.
6. **Priority** = weighted percentile ranks of gap vs expected (0.35), low penetration (0.30), low conversion (0.15) and untapped MW (0.20).
   The first three are size-adjusted, so the ranking is not just district size.
7. **Suggestions** are transparent rules, listed in the app.

### Rooftop site finder (Rooftop sites tab)

1. **Grid:** every footprint goes into a 0.01° cell (about 1.1 km) by the centre of its outline box, and into a district by the same
   point-in-polygon rule as the district table. The same size and confidence filters apply, so a district's cells add up exactly
   to its district total (checked in `tests/test_model.py`).
2. **Home-size vs larger roofs:** candidate roofs under 200 m² (sidebar: 100 or 200) count as home-size, assumed to be one household.
   Larger ones are shops, schools, offices, sheds, or several houses detected as one outline.
3. **Cell potential** = roof area × usable share ÷ m² per kWp, and generation uses the district GHI, the same formulas as the district model.
4. **Large-roof list (a capped shortlist):** the pipeline keeps only the 300 largest outlines of at least 500 m² per district, and 27 of
   the 30 districts reach that cap. The app lists those above the sidebar size (500 to 5,000 m²) that pass the confidence filter, with a
   system size, generation and an OpenStreetMap map link. It is not a count of all large roofs.
5. **"Solar mapped in OSM" flag:** a listed roof is flagged when an OpenStreetMap solar feature lies within 15 m (sidebar: 0-50 m) of its
   outline box. **"No solar mapped in OSM" does not mean "no panels".** OSM holds 326 solar features in Odisha (snapshot 3 Dec 2026),
   while about 3.08 lakh PM Surya Ghar systems are installed (third-party tracker), and 211 of those features are one cluster in Rayagada.
   The flag marks the few sites volunteers have mapped; it says nothing about every other roof.

### Site analysis (Site analysis tab)

The map picker (`app/components/site_picker/`, a small Streamlit component with Leaflet bundled) offers three ways to choose a point:
tap the map, search a place name (OpenStreetMap places in Odisha, filtered in the browser, so no geocoding service is called), or type
coordinates. Points outside Odisha are refused. **Analyse this area** sends the point and radius (1 to 25 km) to `app/site_analysis.py`,
which uses the same data and sidebar settings as the other tabs:
- **Rooftops:** grid cells (about 1.1 km) whose centre lies inside the circle: candidate roofs, home-size vs larger, potential MW and GWh
  (the same formula as the Rooftop sites tab). Cells at the edge count only when their centre is inside, so the area is approximate.
- **Large roofs:** the listed large roofs inside the circle. The list holds only the 300 largest per district.
- **Open land (separate figure):** solar farm patches whose centre is inside the circle, before and after the farm filters in the sidebar,
  with indicative MW. Never added to rooftop MW.
- **Grid and resource:** the nearest substation mapped in OpenStreetMap, and the district's yield (GHI × 365 × performance ratio).
- **Mapped solar:** OpenStreetMap solar features inside the circle, with the same "no solar mapped is not no panels" warning.

### Solar farm screening (Solar farm screening tab)

A separate layer that looks for open land where a ground-mounted plant could
stand. Odisha is cut into 1-ha cells (100 m, Albers equal-area projection). Each 10 m ESA WorldCover 2021 pixel is
counted in the cell that contains its centre. A cell is *open* when shrubland, grassland and bare ground make up at least
50 % of it and tree cover, built-up, water, wetland and mangrove less than 50 %; the agrivoltaic basis also counts
cropland. Cells inside an OpenStreetMap river, reservoir or lake are dropped, because WorldCover shows dry river beds and
reservoir margins as bare ground or grass, and cells steeper than 20 % are dropped too. Open cells are joined into patches
(8-connected; patches over 2,500 ha are cut along a 5 km grid). For each patch: eligible area (open pixels only), land-cover
shares, mean and 90th-percentile slope from the Copernicus DEM GLO-90, and the distance from its nearest cell to an OSM
substation, an OSM power line and an existing solar plant, plus a flag if it touches an OSM protected area. Patches of at
least 20 ha are kept (3 MB file budget). The sidebar then filters by area, slope (default 5 %: NREL 2024 "Limited" regime;
NISE 2025 uses ≤ 10° for India), substation distance (default 5 km: PM-KUSUM 2024 "preferably within five km"),
protected areas and distance from existing plants. Indicative capacity = area ÷ 1.62 ha per MW (MNRE, PIB 20 Jul 2023:
four acres per MW); generation uses the same formula as rooftops. Farm MW is never added to rooftop potential.

### Validation (hand-checks)

`src/sample_validation.py` draws a simple random sample with seed 2026: 50 roofs from the large-roof list (default settings), and
30 patches with `land_basis == "open"` from the shipped farm screening layer (`app/data/farm_patches.csv`). Each site is checked by looking at top-down imagery:
real building, roof type and visible panels for roofs; open land, current use and visible access for patches. The imagery source and date
go into every row, and no imagery is copied. Rows are labelled in draw order, so an unfinished file is still a random subset.
`src/validation_report.py` writes `app/data/validation_summary.json` with n, the number correct, precision and its Wilson 95% interval
per layer. The Methods tab shows it, marked "interim" until every drawn row is labelled. "Unsure" counts as not correct.
Among sampled real buildings with no OSM solar mapped, the share that shows panels is a rough estimate of how often "no solar mapped"
hides real panels on the large-roof list. It is probably an underestimate: panels installed after the imagery date cannot show, and
"unclear" counts as no.

```bash
python src/sample_validation.py check   # the CSVs in docs/validation/ are exactly the seed-2026 draw
python src/validation_report.py         # labels -> app/data/validation_summary.json
```
Labelling rules: [`docs/validation/LABELLING_GUIDE.md`](docs/validation/LABELLING_GUIDE.md).

**Review mode on the map website** (pencil button): label the samples on satellite imagery, one row at a time in draw order, with the
mapped solar hidden; and correct solar plant positions (move, redraw the outline, mark as not solar, add a missing one). It is
human-only: no model labels anything. Work stays in the browser until downloaded as CSV in the exact project format:
`docs/validation/*_sample.csv`, or rows for `data/corrections/solar_corrections.csv` (checked by `src/solar_positions.py`: every row
needs the checker's initials and a reason).

## Limitations

- **Potential is an upper bound.** Roof material (concrete vs thatch or tin), building use and shading are not in the data.
  Census 2011 roof-material tables are the next addition.
- Footprints are ML-detected (Google V3 2023, Microsoft 2024) and contain errors. Boundaries are Census 2011.
- District adoption comes from a **third-party tracker** that reads pmsuryaghar.gov.in. Its **state total** is plausible against the
  official Lok Sabha figure: the implied daily rate between the two (about 1,378/day) is about 11% above the tracker's own observed
  rate (about 1,239/day; ratio 1.11). The **district split**
  is not independently verified, because no official district source was reachable. The app can switch to official-anchored totals.
- NASA POWER is coarse, so it scales generation but does not differentiate districts.
- **Rooftop site finder:** an outline is not a usable roof. Shading, tilt, roof material and structural strength are unknown, and a very
  large outline can be a factory shed or several buildings detected as one. Treat the lists as leads, and check a site on imagery or in
  person before any outreach. The home-size split is by footprint size only, not by building use.
- **OpenStreetMap solar is far from complete:** 326 mapped features against about 3.08 lakh installations. "No solar mapped in OSM" does
  not mean "no panels".
- **Validation is small:** the 95% interval is up to about ±13 percentage points for 50 roofs and ±17 for 30 patches (widest when
  precision is near 50%). It covers the large-roof list (not home-size roofs or the grid counts) and a sample
  of `open` farm patches (not `open+crop`). It measures precision, not how many buildings or how much open land the data misses.
- **Solar farm screening:** **Land cover is not land availability.** It cannot show ownership, current use (grazing commons, fallow), legally designated
  forest without trees, or Fifth Schedule status. Patches are screening candidates, not sites. WorldCover's grassland class
  "may also contain uncultivated cropland" and it counts mines and waste dumps as bare ground (PUM v2.0, Table 3), so large
  patches in the Talcher and Ib Valley coalfields, near ports or on sand-mining leases need a lease-map check. WorldCover
  accuracy is 76.7 ± 0.5 % globally and 82.1 ± 1.0 % for Asia; there is no Odisha figure. The DEM is a surface model, so tree
  lines and villages raise the slope. OSM maps only 4 substations at 33 kV or less in Odisha, so distances to PM-KUSUM-type
  (33/11 kV) substations are upper bounds, and substations or lines in neighbouring states are not included. OSM protected
  areas and reserved forests are incomplete. Patches under 20 ha (48.8 % of the open land) are not in the app, including most
  PM-KUSUM-size parcels. For the agrivoltaic basis most rows are 5 km grid squares cut from one continuous farmland area.
  PM-KUSUM figures are benchmarks only: MNRE's OM of 25 Nov 2026 allows no completion beyond 31.03.2027, and PM KUSUM 2.0 is a
  proposal. The `open+crop` basis is **agrivoltaic (stilt) only** (PM-KUSUM 2019 guidelines: agricultural land "in stilt
  fashion"; the 2024 guidelines describe Component A plants as "Ground/ Stilt Mounted" on farmers' land).
- **Site analysis** only re-cuts the layers above for a circle, so it inherits all their limits. Its place search covers the 13,030 named
  places mapped in OpenStreetMap in Odisha; a village that OSM does not name cannot be found by name (use the map or coordinates).
- No household-level, meter or DISCOM network data are used. Nothing is simulated.

## Design variations (static prototypes)

`designs/` holds 10 visual directions for the website: Glassmorphism, Claymorphism, Neumorphism, Liquid Glass,
Bento Grid, Aurora UI, Neobrutalism, Swiss Style, Material Design 3 and Skeuomorphism. Every page renders the same real numbers
(default assumptions) through `designs/shared/render.js` and `designs/shared/data.js`, which `src/build_design_data.py` generates from the app.
Open `designs/index.html`, or build one shareable file with `python src/bundle_designs.py`. That writes `dist/odisha-solar-designs.html`,
which has everything inlined so you can send a single file, and `dist/odisha-solar-designs.zip`.

## Repository layout

```
app/            Streamlit app (streamlit_app.py), model (model.py), one module per tab (tab_*.py), data bundle (data/)
src/            reproducible data pipeline, validation sampling and report
tests/          model, validation and headless app tests (pytest)
data/           raw/ and processed/ (git-ignored except the small adoption and OSM evidence files)
docs/           problem brief, planning notes, team plan, hand-off notes (handoff/), validation samples and labels (validation/)
pitch/          pitch slides and the source of every number in them (NUMBERS.md)
tools/          zip hand-off between the team's devices (team_handoff.py) and file ownership
designs/        10 static design variations + gallery (index.html)
DATA.md         provenance, licences, hashes, open issues
```

## Licences and attribution

Building footprints: Google-Microsoft Open Buildings combined by VIDA (**ODbL v1.0**). They contain Google Open Buildings and Microsoft
Global ML Building Footprints. Derived databases must stay under ODbL with attribution. That includes the rooftop grid, the large-roof list
and the CSV downloads from the Rooftop sites tab.
Solar features: © OpenStreetMap contributors (**ODbL v1.0**).
Boundaries: Census-2011 districts by the [DataMeet India community](https://github.com/datameet/maps),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); modified (Odisha subset, simplified, coordinates rounded in `src/build_app_data.py`).
Solar data: NASA Langley Research Center POWER Project.
Adoption: Parliament of India / MNRE (Lok Sabha USQ 1698); Solentra tracker (third-party).
Map tiles: © OpenStreetMap contributors, © CARTO. Validation labels (the team's own work; both samples drawn, labelling not started as of 4 Dec 2026): imagery is looked at, not copied.

Solar farm screening (`app/data/farm_patches.csv`, `farm_meta.json`: **ODbL v1.0** as a whole):
Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover
consortium (CC BY 4.0). Zanaga, D. et al., 2022. ESA WorldCover 10 m 2021 v200. doi:10.5281/zenodo.7254221.
Slope: produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided
under COPERNICUS by the European Union and ESA; all rights reserved. The organisations in charge of the Copernicus programme
by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM™-90.
Substations, power lines, water, protected areas, solar plants: © OpenStreetMap contributors, ODbL 1.0
(https://www.openstreetmap.org/copyright). Neither ESA nor the Copernicus programme endorses this tool.

Site analysis map: place names © OpenStreetMap contributors (ODbL v1.0); map tiles © OpenStreetMap contributors (tile.openstreetmap.org, OSMF tile usage policy); Leaflet 1.9.4 (BSD-2-Clause), bundled.
