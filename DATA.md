# Data provenance and licence log

Rule: a dataset is used only if it has a row here with source, licence read from the primary source, access date,
and a size or SHA-256 check. Free data only. Nothing is simulated. Last updated **2026-12-03**.

Rebuild everything with `python src/fetch_data.py` (see README).

## Used by the app

| Dataset | What we hold | Licence (primary source) | Verification |
|---|---|---|---|
| **Building footprints**: Google-Microsoft Open Buildings, combined by VIDA (Google V3 2023-10 + Microsoft 2024-05) | 16 GeoParquet S2 cells covering Odisha (`data/raw/buildings/vida/`, 4.65 GB). **16,705,304 footprints** inside the 30 districts. Fields used: `area_in_meters`, `confidence`, `bf_source`, `bbox`. | **ODbL v1.0** (VIDA README on source.coop, read 2026-12-03) | Each file's byte size matched the S3 listing. Cell list: `data/raw/buildings/vida_odisha_cells.json`. |
| **District boundaries**: DataMeet Census-2011 districts | `data/raw/boundaries/2011_Dist.*`, Odisha subset (30 districts, `ST_NM == "Odisha"`) | **CC BY 4.0** (repo README) | Script asserts exactly 30 districts. |
| **Solar resource**: NASA POWER climatology API v2.10.2 | `data/raw/nasa_power/<district>.json` (30 points; annual and July GHI, T2M; 2001-2025 climatology) | NASA POWER terms; cite per https://power.larc.nasa.gov/docs/referencing/ | Raw JSON saved per district. |
| **Official adoption (state)**: Lok Sabha Unstarred Q 1698, answered 29-07-2026, Annexure (MNRE) | `data/raw/adoption/LokSabha_AU1698_2026-07-29_annexure.pdf`. **Odisha as on 27-07-2026: 1,43,890 installations; 1,44,978 households; Rs 692.34 cr CFA.** | Parliament public record | SHA-256 `618fcbe74a7b2ddcbd2190bca30eb02c84bcdfd19f5f932ce3959135da1551ce`, re-downloaded and matched. |
| **District adoption**: Solentra PM Surya Ghar tracker, **THIRD-PARTY** (says it reads pmsuryaghar.gov.in daily since 29-08-2026; not affiliated with MNRE) | Snapshot of 2026-12-03 parsed to `solentra_odisha_districts_2026-12-03_raw.csv` and `solentra_odisha_daily_raw.csv`. The HTML page itself is **not redistributed** (no licence stated; publisher branding and contact details); only its hash is kept (`.html.sha256`). `--refresh-tracker` saves a new local snapshot. 30 districts: installs, applications, MW, average kW, subsidy, 7-day additions. | No licence stated; used as a labelled cross-check source | SHA-256 `56af8ee9e5955e1645804afc4dbb0b348560045289e43b26823218d12a24630d`. District rows sum to the page headline (3,08,404 installs; 4,76,685 applications). |

| **Known solar installations**: OpenStreetMap via Overpass API (`power=generator` + `generator:source=solar`; `power=plant` + `plant:source=solar`) | `data/raw/osm/osm_solar_odisha_2026-12-03.json` (OSM base 2026-12-03T17:43Z). **326 features: 263 generators, 63 plants; none tagged `location=roof`.** Flattened to `app/data/osm_solar.csv` with a district join. Used only to flag a roof as "solar mapped in OSM". | **ODbL v1.0** (© OpenStreetMap contributors; stated in the Overpass response) | SHA-256 `0dfe0e7e4907dc525357edd63105a5fa447ae5bcb0dc07313467339df9410ff5` (also in the `.sha256` file next to it). `src/fetch_osm_solar.py --refresh` takes a new dated snapshot. |
| **Rooftop site finder** (derived): the same VIDA footprints on a 0.01° grid (about 1.1 km) and the 300 largest roofs (≥ 500 m²) per district | `app/data/rooftop_grid.parquet` (106,025 cells; cell × district × area class × confidence class → count, roof m²) and `app/data/big_roofs.csv` (8,809 roofs: centre, bounding box, area, confidence, source) | **ODbL v1.0** (derived database) | `tests/test_model.py` checks that per-district grid counts equal `building_bins.csv` exactly for several filters, and that grid potential equals the district potential. |

**Caveat for the rooftop finder:** OSM maps 326 solar features in Odisha, while the tracker counts 3,08,404 PM Surya Ghar installations, so
"no solar mapped in OSM" must never be read as "roof without panels". The app shows this warning next to the map.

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
- OSM solar generators via Overpass: public servers were overloaded on 2026-12-03. Retry for a validation layer.
- Global Solar Atlas GeoTIFF: JavaScript download page. NASA POWER is used instead.
- Distribution transformers and feeders, meter data, application-level funnel data, verified Odisha rooftop-solar labels: no free source found.

## Open items (ranked)
1. **Census 2011 roof-material and household tables per district** (ORGI NADA). These would turn the upper-bound potential into a realistic one and give a footprint-completeness check.
2. Re-snapshot the tracker closer to the deadline (`python src/fetch_data.py --refresh-tracker`) and check for a newer parliamentary annexure.
3. ~~OSM rooftop-solar tags as a sanity layer~~ Done 2026-12-03 (326 features, see above). Too sparse to validate adoption; used only as a flag.
4. Transcribe the OREDA government-building table as a separate layer.

## Attribution
Google-Microsoft Open Buildings combined by VIDA (ODbL v1.0), containing Google Open Buildings and Microsoft Global ML Building Footprints;
DataMeet India community (CC BY 4.0); NASA Langley Research Center POWER Project; Parliament of India / MNRE (Lok Sabha USQ 1698);
Solentra PM Surya Ghar tracker (third-party). Basemap © OpenStreetMap contributors, © CARTO.
