# Data provenance and licence log

Rule: a dataset is used only if it has a row here with source, licence read from the primary source, access date,
and a size or SHA-256 check. Free data only. Nothing is simulated. Last updated **2026-12-04** (device C provenance check, see below).
**Not yet fully met** (open item 7): NASA POWER has no recorded access date and no size or SHA-256 check; the Lok Sabha annexure has
no recorded access date; the boundaries have no size or SHA-256 check. Source URLs marked "used by `src/…`" are the ones the
pipeline downloads from.

Rebuild everything with `python src/fetch_data.py` (see README).

## Used by the app

| Dataset | What we hold | Licence (primary source) | Verification |
|---|---|---|---|
| **Building footprints**: Google-Microsoft Open Buildings, combined by VIDA (Google V3 2023-10 + Microsoft 2024-05). Bucket `https://s3.us-west-2.amazonaws.com/us-west-2.opendata.source.coop`, prefix `vida/google-microsoft-open-buildings/geoparquet/by_country_s2/country_iso=IND/` (used by `src/vida_cells.py`, `src/vida_download.py`) | 16 GeoParquet S2 cells covering Odisha (`data/raw/buildings/vida/`, 4.65 GB). **16,705,304 footprints** inside the 30 districts. Fields used: `area_in_meters`, `confidence`, `bf_source`, `bbox`. | **ODbL v1.0** (VIDA README on source.coop, read 2026-12-03) | Each file's byte size matched the S3 listing. Cell list: `data/raw/buildings/vida_odisha_cells.json`. |
| **District boundaries**: DataMeet Census-2011 districts (https://github.com/datameet/maps; files from `https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2011/2011_Dist.*`, used by `src/fetch_boundaries.py`) | `data/raw/boundaries/2011_Dist.*`, Odisha subset (30 districts, `ST_NM == "Odisha"`). The app copy (`app/data/districts.geojson`) is **modified**: simplified (0.005° tolerance) and coordinates rounded to 4 decimals (`src/build_app_data.py`). | **CC BY 4.0** (repo README; re-read 2026-12-04: datasets are CC BY 4.0 unless stated, and the repo's MIT LICENSE covers code) | Script asserts exactly 30 districts. No SHA-256 recorded (open item). |
| **Solar resource**: NASA POWER climatology API v2.10.2, `https://power.larc.nasa.gov/api/temporal/climatology/point` (`ALLSKY_SFC_SW_DWN`, `T2M`, community RE; used by `src/fetch_nasa_power.py`) | `data/raw/nasa_power/<district>.json` (30 points; annual and July GHI, T2M; 2001-2025 climatology) | NASA POWER terms; cite per https://power.larc.nasa.gov/docs/referencing/ | Raw JSON saved per district, as the API returned it. No access date or hash recorded yet (open item 7). |
| **Official adoption (state)**: Lok Sabha Unstarred Q 1698, answered 29-07-2026, Annexure (MNRE), `https://sansad.in/getFile/lsapps/loksabhaquestions/annex/188/AU1698_2rIKl9.pdf` (used by `src/fetch_adoption.py`) | `data/raw/adoption/LokSabha_AU1698_2026-07-29_annexure.pdf`. **Odisha as on 27-07-2026: 1,43,890 installations; 1,44,978 households; Rs 692.34 cr CFA.** | Parliament public record | SHA-256 `618fcbe74a7b2ddcbd2190bca30eb02c84bcdfd19f5f932ce3959135da1551ce`, re-downloaded and matched. Access date not recorded (open item 7). |
| **District adoption**: Solentra PM Surya Ghar tracker, **THIRD-PARTY** (says it reads pmsuryaghar.gov.in daily since 29-08-2026; not affiliated with MNRE), `https://solentra.in/pm-surya-ghar/odisha.html` (used by `src/fetch_adoption.py`; also in `meta.json`) | Snapshot of 2026-12-03 parsed to `solentra_odisha_districts_2026-12-03_raw.csv` and `solentra_odisha_daily_raw.csv`. The HTML page itself is **not redistributed** (no licence stated; publisher branding and contact details); only its hash is kept (`.html.sha256`). `--refresh-tracker` saves a new local snapshot. 30 districts: installs, applications, MW, average kW, subsidy, 7-day additions. | No licence stated; used as a labelled cross-check source | SHA-256 `56af8ee9e5955e1645804afc4dbb0b348560045289e43b26823218d12a24630d`. District rows sum to the page headline (3,08,404 installs; 4,76,685 applications). |
| **Known solar installations**: OpenStreetMap via Overpass API (`power=generator` + `generator:source=solar`; `power=plant` + `plant:source=solar`); servers `https://overpass-api.de/api/interpreter` and two mirrors, tried in turn (used by `src/fetch_osm_solar.py`) | `data/raw/osm/osm_solar_odisha_2026-12-03.json` (OSM base 2026-12-03T17:43Z). **326 features: 263 generators, 63 plants; none tagged `location=roof`.** Flattened to `app/data/osm_solar.csv` with a district join. Used only to flag a roof as "solar mapped in OSM". | **ODbL v1.0** per https://www.openstreetmap.org/copyright (re-read 2026-12-04; legal code https://opendatacommons.org/licenses/odbl/1-0/). Attribution "© OpenStreetMap contributors". The Overpass response itself says only "made available under ODbL" (no version). | SHA-256 `0dfe0e7e4907dc525357edd63105a5fa447ae5bcb0dc07313467339df9410ff5` (also in the `.sha256` file next to it). `src/fetch_osm_solar.py --refresh` takes a new dated snapshot. |
| **Rooftop site finder** (derived): the same VIDA footprints on a 0.01° grid (about 1.1 km) and the 300 largest roofs (≥ 500 m²) per district | `app/data/rooftop_grid.parquet` (106,025 cells; cell × district × area class × confidence class → count, roof m²) and `app/data/big_roofs.csv` (8,809 roofs: centre, bounding box, area, confidence, source) | **ODbL v1.0** (derived database) | `tests/test_model.py` checks that per-district grid counts equal `building_bins.csv` exactly for several filters, and that grid potential equals the district potential. |
| **Validation labels** (team's own work, device C): hand-checks of a random sample of the large-roof list, and later of solar farm patches | `docs/validation/roof_sample.csv`: 50 roofs drawn with seed 2026 from the 8,727 roofs the app lists with default settings (`src/sample_validation.py`; draw recorded in `docs/validation/sample_meta.json`). Labels: real building, roof type, panels visible, plus imagery source, imagery date and checker for every row. Summary: `app/data/validation_summary.json` (`src/validation_report.py`). | Team's own labels. Imagery is only **looked at** (top-down views, no Street View); no imagery or screenshot is stored in the project or the pitch. | `tests/test_validation.py` re-draws the sample from the seed and recomputes the summary from the CSV. Labelling status: **not started on 2026-12-04**, so there are no results yet. |

**Caveat for the rooftop finder:** OSM maps 326 solar features in Odisha, while the tracker counts 3,08,404 PM Surya Ghar installations, so
"no solar mapped in OSM" must never be read as "roof without panels". The app shows this warning next to the map.
With default settings only **1 of the 8,727** listed large roofs has an OSM solar feature within 15 m (3 within 50 m).
A feature is a mapped object, not an installation: **211 of the 263 generators lie in one spot in Rayagada** (all within about 0.4 km × 0.3 km),
which looks like one site mapped array by array. Only 52 generators are mapped in the rest of Odisha.

### Provenance check by device C (2026-12-04, base `cd7d2a1`)
Checked against `app/data/meta.json`, `data/raw/osm/*.sha256` and the files in the base zip:

| Claim in the rows above | Result |
|---|---|
| OSM snapshot SHA-256 `0dfe0e7e…410ff5` | **Matches** the file bytes, the `.sha256` file and `meta.json` → `osm_solar.sha256`. |
| OSM base 2026-12-03T17:43Z; ODbL stated in the Overpass response | **Matches**: `osm3s.timestamp_osm_base` = 2026-12-03T17:43:31Z; `osm3s.copyright` says the data "is made available under ODbL" (no version given). The version (1.0) and the attribution were read from openstreetmap.org/copyright on 2026-12-04. |
| VIDA footprints licence ODbL v1.0 | **Matches**: the VIDA dataset page on source.coop says it is shared under the Open Data Commons Open Database License (ODbL) v1.0 (re-read 2026-12-04). |
| Hashes for every input | **Not true for all inputs.** SHA-256 is recorded for the Lok Sabha annexure, the OREDA PDF, the tracker page and the OSM snapshot. The footprint files have a byte-size check only; the boundaries and NASA POWER files have no hash. These raw files are not in the base zip, so device C cannot hash them; requested from device A (`docs/handoff/C_requests.md`). |
| 326 features: 263 generators, 63 plants; none tagged `location=roof` | **Matches.** 326 elements = 283 ways + 43 relations (no nodes), all with a position. 263 `power=generator` (all `generator:source=solar`, `generator:method=photovoltaic`), 63 `power=plant` (all `plant:source=solar`). **No element has a `location` tag at all**, so `meta.json` lists them as `other` (263) and `plant` (63). |
| `app/data/osm_solar.csv` with a district join | **Matches**: 326 rows, every one inside a district; features in 18 of the 30 districts. |
| `big_roofs.csv`: 8,809 roofs, 300 largest ≥ 500 m² per district | **Matches**: 8,809 rows, 30 districts, at most 300 per district (3 districts have fewer), smallest 500.0 m²; 8,770 Google and 39 Microsoft outlines; no duplicate rows. With default settings (confidence ≥ 0.70) the app lists **8,727**. |
| `rooftop_grid.parquet`: 106,025 cells | **Matches**: 106,025 distinct cells (1,437,568 rows; 107,872 cell-district pairs, because cells on a district border are split). Grid constants in `meta.json` (0.01°, origin 81.0 E 17.5 N, 500 m², top 300) equal those in `src/process_rooftop_grid.py`. |
| Grid totals equal district totals | **Passes** (`tests/test_model.py`, run on device C). |
| 16,705,304 footprints, 16 files, 4.65 GB | **Not re-checked on device C**: the VIDA files are not in the base zip. The footprint count equals the sum of `building_bins.csv` (checked by the tests), not an independent recount. |

### Tracker vs official: plausibility check (state level only)
Official count was 1,43,890 on 27-07-2026, and the tracker's first reading was 1,90,733 on 30-08-2026. That implies **1,378 installs/day** in between.
The tracker's own observed rate afterwards is **1,239/day** (ratio 1.11). So the state total is plausible, and the gap with older figures is explained by time.
This check does **not** validate the district split, which no reachable official source publishes. Caveat: the tracker's daily *applications* series is noisy (for example 4,96,090 on 1 Dec, then 4,71,683 on 2 Dec).
The app offers an "official-anchored" mode that keeps district shares but scales totals to the Lok Sabha figure.

## Held but not used in the app

| Dataset | Why not used |
|---|---|
| OREDA `District-Wise.pdf` (Feb 2026): feasible capacity on **government buildings** (29 districts, 854 buildings, 68,468.52 kW). SHA-256 `340dd23eaf09b7590bceb6defbe96c6762f258b9ddea10201acb631177336c2a` | Government buildings only, and the first rows' text extraction is ambiguous. It could be added as a separate layer after manual transcription. |
| Microsoft GlobalMLBuildingFootprints, 25 level-9 tiles (CDLA Permissive 2.0) | **Incomplete for Odisha:** only 16 of 30 districts have data, so it would bias rankings. Superseded by VIDA, which also contains the Microsoft footprints. |

## Blocked or not available free
- Odisha open-data portal district beneficiaries (as on 24-01-2025): HTTP 503 on every attempt.
- pmsuryaghar.gov.in district dashboard: JavaScript app, so it is reached via the tracker instead.
- ~~OSM solar generators via Overpass: public servers were overloaded on 2026-12-03.~~ Resolved: the snapshot of 2026-12-03T17:43Z was saved (see the OSM row above).
- Global Solar Atlas GeoTIFF: JavaScript download page. NASA POWER is used instead.
- Distribution transformers and feeders, meter data, application-level funnel data, verified Odisha rooftop-solar labels: no free source found.

## Open items (ranked)
1. **Census 2011 roof-material and household tables per district** (ORGI NADA). These would turn the upper-bound potential into a realistic one and give a footprint-completeness check.
2. Re-snapshot the tracker closer to the deadline (`python src/fetch_data.py --refresh-tracker`) and check for a newer parliamentary annexure.
3. ~~OSM rooftop-solar tags as a sanity layer~~ Done 2026-12-03 (326 features, see above). Too sparse to validate adoption; used only as a flag.
4. Transcribe the OREDA government-building table as a separate layer.
5. **Validation:** label the 50 sampled roofs (due Mon 7 Dec), then run `python src/validation_report.py`. Draw and label 30 farm patches
   once device B's interim `farm_patches.csv` arrives. If time allows, have a second person re-label about 10 roofs without seeing the
   first labels, to show how far two checkers agree.
6. **Farm sources:** copy device B's rows from `docs/handoff/B_data_rows.md` here and into `app/data/DATA-LICENCES.md`, after checking each licence link.
   This includes a saved, hashed copy of the PM-KUSUM guideline that the "agrivoltaic (stilt) only" rule rests on (2019 text; check whether a later revision changed it).
7. **Hashes and dates for the remaining inputs:** record SHA-256 for the 16 VIDA files, `data/raw/boundaries/2011_Dist.*` and
   `data/raw/nasa_power/*.json`, and the access (fetch) dates of the NASA POWER JSONs and of the Lok Sabha annexure download.
   Device A holds these files (requested in `docs/handoff/C_requests.md`). Until then, the project does not claim that every input is hashed or dated.

## Attribution
Google-Microsoft Open Buildings combined by VIDA (ODbL v1.0), containing Google Open Buildings and Microsoft Global ML Building Footprints;
solar features © OpenStreetMap contributors (ODbL v1.0);
Census-2011 district boundaries by the DataMeet India community (CC BY 4.0, https://github.com/datameet/maps; modified: Odisha subset, simplified); NASA Langley Research Center POWER Project; Parliament of India / MNRE (Lok Sabha USQ 1698);
Solentra PM Surya Ghar tracker (third-party). Basemap © OpenStreetMap contributors, © CARTO.
