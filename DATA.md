# Data provenance and licence log

Rule: a dataset is used only if it has a row here with source, licence read from the primary source, access date,
and a size or SHA-256 check. Free data only. Nothing is simulated. Last updated **2026-12-04** (farm cropland cap, site outlines and OSM ownership evidence; device C provenance check; solar farm rows from device B; input hashes by device A).
Inputs too large or too many for git (16 VIDA footprint files, the DataMeet boundary files, the NASA POWER JSONs) have SHA-256,
byte size and file timestamp in `docs/input_sha256.txt` (`python src/hash_inputs.py`). Where no fetch log exists, the access date
given is the file timestamp or the date the file was first committed, and is labelled as such. Source URLs marked "used by `src/…`" are the ones the
pipeline downloads from.

Rebuild everything with `python src/fetch_data.py` (see README).

## Used by the app

| Dataset | What we hold | Licence (primary source) | Verification |
|---|---|---|---|
| **Building footprints**: Google-Microsoft Open Buildings, combined by VIDA (Google V3 2023-10 + Microsoft 2024-05). Bucket `https://s3.us-west-2.amazonaws.com/us-west-2.opendata.source.coop`, prefix `vida/google-microsoft-open-buildings/geoparquet/by_country_s2/country_iso=IND/` (used by `src/vida_cells.py`, `src/vida_download.py`) | 16 GeoParquet S2 cells covering Odisha (`data/raw/buildings/vida/`, 4.65 GB). **16,705,304 footprints** inside the 30 districts. Fields used: `area_in_meters`, `confidence`, `bf_source`, `bbox`. | **ODbL v1.0** (VIDA README on source.coop, read 2026-12-03) | Each file's byte size matched the S3 listing; SHA-256 of all 16 in `docs/input_sha256.txt` (file timestamps 2026-12-03). Cell list: `data/raw/buildings/vida_odisha_cells.json`. |
| **District boundaries**: DataMeet Census-2011 districts (https://github.com/datameet/maps; files from `https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2011/2011_Dist.*`, used by `src/fetch_boundaries.py`) | `data/raw/boundaries/2011_Dist.*`, Odisha subset (30 districts, `ST_NM == "Odisha"`). The app copy (`app/data/districts.geojson`) is **modified**: simplified (0.005° tolerance) and coordinates rounded to 4 decimals (`src/build_app_data.py`). | **CC BY 4.0** (repo README; re-read 2026-12-04: datasets are CC BY 4.0 unless stated, and the repo's MIT LICENSE covers code) | Script asserts exactly 30 districts. SHA-256 and size of the 4 shapefile parts in `docs/input_sha256.txt`; file timestamps 2026-12-03 (proxy for the access date). |
| **Solar resource**: NASA POWER climatology API v2.10.2, `https://power.larc.nasa.gov/api/temporal/climatology/point` (`ALLSKY_SFC_SW_DWN`, `T2M`, community RE; used by `src/fetch_nasa_power.py`) | `data/raw/nasa_power/<district>.json` (30 points; annual and July GHI, T2M; 2001-2025 climatology) | NASA POWER terms; cite per https://power.larc.nasa.gov/docs/referencing/ | Raw JSON saved per district, as the API returned it. SHA-256 and size of all 30 in `docs/input_sha256.txt` (plus `bhubaneswar_climatology.json`, an earlier test call the app does not use); file timestamps 2026-12-03 (proxy for the access date). |
| **Official adoption (state)**: Lok Sabha Unstarred Q 1698, answered 29-07-2026, Annexure (MNRE), `https://sansad.in/getFile/lsapps/loksabhaquestions/annex/188/AU1698_2rIKl9.pdf` (used by `src/fetch_adoption.py`) | `data/raw/adoption/LokSabha_AU1698_2026-07-29_annexure.pdf`. **Odisha as on 27-07-2026: 1,43,890 installations; 1,44,978 households; Rs 692.34 cr CFA.** | Parliament public record | SHA-256 `618fcbe74a7b2ddcbd2190bca30eb02c84bcdfd19f5f932ce3959135da1551ce`, re-downloaded and matched. Access date not logged; the file was first committed on 2026-12-03. |
| **District adoption**: Solentra PM Surya Ghar tracker, **THIRD-PARTY** (says it reads pmsuryaghar.gov.in daily since 29-08-2026; not affiliated with MNRE), `https://solentra.in/pm-surya-ghar/odisha.html` (used by `src/fetch_adoption.py`; also in `meta.json`) | Snapshot of 2026-12-03 parsed to `solentra_odisha_districts_2026-12-03_raw.csv` and `solentra_odisha_daily_raw.csv`. The HTML page itself is **not redistributed** (no licence stated; publisher branding and contact details); only its hash is kept (`.html.sha256`). `--refresh-tracker` saves a new local snapshot. 30 districts: installs, applications, MW, average kW, subsidy, 7-day additions. | No licence stated; used as a labelled cross-check source | SHA-256 `56af8ee9e5955e1645804afc4dbb0b348560045289e43b26823218d12a24630d`. District rows sum to the page headline (3,08,404 installs; 4,76,685 applications). |
| **Known solar installations**: OpenStreetMap via Overpass API (`power=generator` + `generator:source=solar`; `power=plant` + `plant:source=solar`); servers `https://overpass-api.de/api/interpreter` and two mirrors, tried in turn (used by `src/fetch_osm_solar.py`) | `data/raw/osm/osm_solar_odisha_2026-12-03.json` (OSM base 2026-12-03T17:43Z). **326 features: 263 generators, 63 plants; none tagged `location=roof`.** Flattened to `app/data/osm_solar.csv` with a district join. Used only to flag a roof as "solar mapped in OSM". **Positions (2026-12-04):** the snapshot holds only each feature's bounding-box centre (`out center`), which sat **outside its own outline for 7 of 63 plants and 15 of 263 generators** (up to 487 m away; Bhubaneshwar Airport Solar Farm 282 m). `src/fetch_osm_solar_geom.py` fetched the outlines of the same 326 ids (`data/raw/osm/osm_solar_geom_odisha_2026-12-04.json`, OSM base 2026-12-04, all 326 closed) and `src/solar_positions.py` now puts each point inside its outline (shapely `representative_point`), groups plant polygons less than 150 m apart into one site (63 plants → 50 sites), and applies the hand corrections in `data/corrections/solar_corrections.csv` (none yet). The outlines are drawn on the map (`app/data/osm_solar_geom.geojson`). One generator moved across a district border: its outline is in Jajapur, its old bounding-box centre was in Cuttack (OSM panel counts Cuttack 8 → 7, Jajapur 3 → 4). | **ODbL v1.0** per https://www.openstreetmap.org/copyright (re-read 2026-12-04; legal code https://opendatacommons.org/licenses/odbl/1-0/). Attribution "© OpenStreetMap contributors". The Overpass response itself says only "made available under ODbL" (no version). Hand corrections are the team's own work, made by looking at imagery (nothing copied), and are released with the file under ODbL. | **ODbL v1.0** per https://www.openstreetmap.org/copyright (re-read 2026-12-04; legal code https://opendatacommons.org/licenses/odbl/1-0/). Attribution "© OpenStreetMap contributors". The Overpass response itself says only "made available under ODbL" (no version). | SHA-256 `0dfe0e7e4907dc525357edd63105a5fa447ae5bcb0dc07313467339df9410ff5` (also in the `.sha256` file next to it). `src/fetch_osm_solar.py --refresh` takes a new dated snapshot. |
| **Rooftop site finder** (derived): the same VIDA footprints on a 0.01° grid (about 1.1 km) and the 300 largest roofs (≥ 500 m²) per district | `app/data/rooftop_grid.parquet` (106,025 cells; cell × district × area class × confidence class → count, roof m²) and `app/data/big_roofs.csv` (8,809 roofs: centre, bounding box, area, confidence, source) | **ODbL v1.0** (derived database) | `tests/test_model.py` checks that per-district grid counts equal `building_bins.csv` exactly for several filters, and that grid potential equals the district potential. |
| **Validation labels** (team's own work, device C): hand-checks of a random sample of the large-roof list, and later of solar farm patches | `docs/validation/roof_sample.csv`: 50 roofs drawn with seed 2026 from the 8,727 roofs the app lists with default settings (`src/sample_validation.py`; draw recorded in `docs/validation/sample_meta.json`). Labels: real building, roof type, panels visible, plus imagery source, imagery date and checker for every row. Summary: `app/data/validation_summary.json` (`src/validation_report.py`). | Team's own labels. Imagery is only **looked at** (top-down views, no Street View); no imagery or screenshot is stored in the project or the pitch. | `tests/test_validation.py` re-draws the sample from the seed and recomputes the summary from the CSV. Labelling status: **not started on 2026-12-04**, so there are no results yet. Farm sample: `docs/validation/farm_sample.csv`, 30 of the 8,292 `open` patches of the shipped `farm_patches.csv`, drawn 2026-12-04 with seed 2026; not labelled yet. |
| **Land cover**: ESA WorldCover 10 m 2021 v200 (doi:10.5281/zenodo.7254221) | 7 tiles of 3°×3° (`data/raw/worldcover/`, 562 MB): N15E081, N18E081, N18E084, N18E087, N21E081, N21E084, N21E087 (every tile intersecting Odisha; none missing). Product User Manual v2.0 saved alongside. Used only as per-cell class counts on a 100 m grid. | **CC BY 4.0**. PUM v2.0 p.19 s.5.1: "The WorldCover product is provided free of charge, without restriction of use"; Zenodo record and the tile `license` tag say the same (read 2026-12-04). Data products must cite the dataset (s.5.1). | Byte count of every tile matched the S3 `Content-Length`; SHA-256 per tile in the appendix and in `farm_meta.json` → `sources.worldcover.tiles`. |
| **Elevation**: Copernicus DEM GLO-90, `COG_30` tiles on AWS Open Data (2021 release; 3 arc-second, about 90 m) | 30 tiles of 1°×1° (`data/raw/dem/`, 137 MB), every tile intersecting Odisha buffered by 0.05° (none missing). Used only for slope on the 100 m grid. | **Licence for COP-DEM-GLO-90-F Global 90m Full, Free & Open** (ESA, in the CCM data access licence issued 21/02/2025, pp.19-21; read 2026-12-04). Art. 4 allows reproduction, distribution, communication to the public and adaptation; Art. 5 free of charge. Art. 6(b) notice and Art. 6(c) disclaimer are required (text in section 4). Note: the `INFO/eula_F.pdf` inside each AWS tile folder is the GLO-30-R / EEA-10-R licence, not the GLO-90 one (recorded mismatch). | Byte counts matched S3; SHA-256 per tile in the appendix and `farm_meta.json` → `sources.dem.tiles`. |
| **Grid, water and protected areas**: OpenStreetMap via Overpass API (overpass-api.de), area `ISO3166-2=IN-OD` | Three dated snapshots in `data/raw/osm_power/`: `osm_power_odisha_2026-12-04.json` (`power=substation` + `power=line`; OSM base 2026-12-03T18:34Z; 501 substations, 1,639 lines), `osm_protected_odisha_2026-12-04.json` (`boundary=protected_area` + `leisure=nature_reserve`; 29 polygons), `osm_water_odisha_2026-12-04.json` (`natural=water` + `landuse=reservoir`; 9,470 polygons). Railway traction and industrial substations (27) are left out of the distance. | **ODbL v1.0** (openstreetmap.org/copyright, read 2026-12-04). Service: FOSSGIS terms for overpass-api.de say "Mass downloading of data is prohibited"; we ran four one-off queries. | SHA-256 in the appendix, in `.sha256` files and in `farm_meta.json` (`sources.osm_power`, `osm_protected`, `osm_water`). The fetch script refuses mirrors whose database is more than 14 days old (one mirror served a 2026-06-01 database). Only features inside Odisha are queried (as instructed), so near the state border a closer substation or line in a neighbouring state may exist. |
| **Existing solar plants** | Reuses `app/data/osm_solar.csv` rows with `kind == "plant"` (63 plants), already in DATA.md. | ODbL v1.0 | `farm_meta.json` records the SHA-256 of the copy used. **Known mismatch (2026-12-04):** the farm screening was run with the old bounding-box points; `osm_solar.csv` now holds points inside the outlines, so its hash no longer matches `farm_meta.json`. Re-running needs the WorldCover and DEM tiles (about 700 MB, not on device A). Effect is limited to the "≥ 0.5 km from an existing plant" rule: plant points moved a median 31 m and at most 487 m, which can matter only for patches near that 0.5 km limit. |
| **Solar farm screening** (derived): `app/data/farm_patches.csv` + `app/data/farm_meta.json` | 20,928 candidate patches of at least 20 ha: 8,292 `open` (shrub, grass, bare) and 12,636 `open+crop` (agrivoltaic, stilt only). 2.99 MB. `farm_meta.json` holds every threshold, source hash, the evidence documents and the 474 substations drawn on the map. | **ODbL v1.0** for the file (patches are shaped and flagged with OSM data), containing adapted ESA WorldCover data (CC BY 4.0, attribution kept) and Copernicus DEM slope (notice and disclaimer kept). Our reading, not legal advice: CC BY 4.0 s.3(a)(4) allows an adapter's licence that does not stop recipients complying with CC BY. | `tests/test_farms.py` checks the contract columns, unique ids, district names, value ranges, the 3 MB budget, monotonic filters and the capacity formula. |
| **Solar farm site outlines** (derived, for the map website): `app/data/farm_outlines.json` (`src/farm_outlines.py`) | The exact shape (the patch's own 100 m cells) of each `open` patch that passes the default screening, so the map outlines only the screened land instead of the patch's bounding box (which was a median 3.7 times the patch and covered neighbouring land, often cropland). 2026-12-04: **269 targets, 221 outlined, 48 without an outline** (the map shows a marker only, never a box). Rebuilt by reading ESA WorldCover 2021 v200 tiles N18E081, N18E084, N21E081, N21E084, N21E087 from the same public bucket the pipeline used (`https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/`), with HTTP range requests on the cloud-optimised GeoTIFFs (only the blocks covering each patch), then applying the pipeline's open-cell rule with the thresholds in `farm_meta.json`. | Released with `farm_patches.csv` under **ODbL v1.0** (patch shapes depend on the OSM water layer), containing adapted ESA WorldCover data (**CC BY 4.0**, attribution kept). | An outline is kept only if its cell count, eligible hectares, cropland share and bounding box **all** match the patch's row in `farm_patches.csv` (to the CSV's rounding); 221 exact matches show the same pixels were read. Whole-tile SHA-256 was not re-checked (only blocks were read). In all 48 misses the group of open cells inside the box is larger than the patch (median 5 extra cells): cells the pipeline dropped for OSM water, the slope cap or the district mask, which this script does not re-check. `tests/test_farm_outlines.py`. |
| **Land ownership evidence**: OpenStreetMap via Overpass API (servers as for the grid layer; area `ISO3166-2=IN-OD`; used by `src/farm_ownership.py`) | `data/raw/osm/osm_ownership_odisha_2026-12-04.json` (20 kB, OSM base 2026-12-04T18:04:49Z): areas tagged `ownership=*`, or `access=private` together with `landuse`, `leisure`, `amenity` or `man_made`. **23 areas, all `access=private` (parking, sports pitches, playgrounds, gardens, a pool); no `ownership=*` tag anywhere in Odisha.** Overlaid on the site outlines (a site without an outline is tested at its centre point) to give `app/data/farm_ownership.csv` (share of each candidate site under private / public tags, with OSM ids) and `farm_ownership_meta.json`. **Result 2026-12-04: none of the 269 candidate sites overlaps a tagged area**, so the map labels every site "ownership not known: check the plots on Bhulekh". Private land is never dropped, only labelled. Nothing is inferred from land cover: there is no open land-ownership map of Odisha (Bhulekh is a plot-by-plot lookup). | **ODbL v1.0** (openstreetmap.org/copyright). One one-off query (FOSSGIS terms forbid mass downloading). | SHA-256 `b3e16e1e96c0d789f3037381455a005896e00a6e8e547cc91958b59858bfee2b` (also in the `.sha256` file and `farm_ownership_meta.json`; checked by `tests/test_farm_outlines.py`). `python src/farm_ownership.py --refresh` takes a new snapshot. |
| **Place names** for the Site analysis search: OpenStreetMap via Overpass API (`https://overpass-api.de/api/interpreter`; nodes with `place` = city, town, suburb, village, hamlet or neighbourhood and a `name`, area `ISO3166-2=IN-OD`; used by `src/fetch_osm_places.py`) | `data/raw/osm/osm_places_odisha_2026-12-04.json` (3.4 MB, rebuilt by the script; only its `.sha256` file is in git): 13,065 nodes, OSM base 2026-12-03T22:26:18Z. 13,030 lie inside the 30 districts and go, with their district, into `app/components/site_picker/places.json` (626 kB; `src/build_site_picker_data.py`). | **ODbL v1.0** (the Overpass response states it; openstreetmap.org/copyright) | SHA-256 `0dcb16da19f9a46de4a07c3524eb9d2f9f54719964357491a2c73f1decd7f0e5`. Used only to find a point; no number in the app comes from it. |

**Solar farm screening: licences as read by device B on 2026-12-04** (`docs/handoff/B_data_rows.md`; evidence hashes in `src/farm_sources.py` and `farm_meta.json`). Raw files and full SHA-256 lists: `B_data_rows.md` appendix.

**Evidence documents behind defaults and benchmarks** (not data; cited facts only; none redistributed):

| Document | Used for | SHA-256 (first 16) |
|---|---|---|
| MNRE, PM-KUSUM comprehensive guidelines, Order 17.01.2024 (apipmk.mnre.gov.in docid 115) | subsumes earlier amendments; Component A "Decentralized Ground/ Stilt Mounted" plants "by farmers on their land", 0.5-2 MW; "preferably installed within five km radius of the sub-stations"; "around 4-5 acres" per MW (s.6.4.2) | `0993f5b01b355958` |
| MNRE, PM-KUSUM guidelines, OM 22.07.2019 (pmkusum.mnre.gov.in) | agricultural land "in stilt fashion" only (p.4): the `open+crop` label | `bfb90a7e328bbba1` |
| MNRE OMs of 28.03.2026 and 25.11.2026 (scanned; docid 199, 215) | no PM-KUSUM completion beyond 31.03.2027; scheme to be subsumed under PM KUSUM 2.0 (a proposal) | `2fd3685d37a898f9`, `be0e13617840467e` |
| PIB release 1941142, 20 Jul 2023 (MNRE Lok Sabha reply) | "an average of four acres of land is required to set up 1 MW capacity" → `ha_per_mw` = 1.62 | `453ce4e45df058fd` |
| MNRE Solar Park scheme, 12 Dec 2014 | "at least 5 Acres per MW" (parks of 500 MW and above): top of the land slider range | `b92e9265cfaa0614` |
| NREL/TP-6A20-87843 (2024), Table 4 | slope exclusion > 5 % (Limited), > 10 % (Reference) → `max_slope_pct` = 5 | `bbc635b3c6f1fb93` |
| NREL/TP-6A20-51946 (2012) | ≥ 3 % excluded for rural utility PV | `37c00312660e4b8a` |
| IRENA (2021), Mauritania zoning | PV slope "below 11%" | `b3ecfa7af2b57c7c` |
| NISE (2025), *Solar PV Potential of India (Ground Mounted)* | India: slope ≤ 10° (17.6 %), < 5° ideal; substations within 10 km; Odisha feasible wasteland 1,108.22 km² for 139.47 GWp, using shadow-free row spacing (about 0.8 ha/MWp, derived), so compare areas, not MW (benchmark; all rights reserved, cite only) | `45dc6eeeeeccec07` |
| ESA WorldCover PUM v2.0 | licence, citation, accuracy (Asia 82.1 ± 1.0 %), "grassland may contain uncultivated cropland", mines counted as bare | `4301a3d95260d88b` |
| Copernicus CCM licence (issued 21/02/2025) with GLO-90-F licence; DEM Product Handbook v6.1 | Art. 4-7 terms, notice, disclaimer; "Digital Surface Model" | `bb4a01dcd7f61ace`, `344f7fb07628a2f8` |
| OSM copyright page; FOSSGIS usage policy | ODbL share-alike; no mass downloading | `befaa25d123c858f`, `3f5f1a11393289f5` |
| Odisha RE Policy 2022, Gazette Extraordinary No. 3354 (30 Nov 2022) | government / IDCO land-bank route; RE land deemed converted to non-agricultural use; solar parks ≥ 25 MW | `2ddcfdd1c4900a53` |

Full hashes, URLs and quotes: `src/farm_sources.py` and `farm_meta.json` → `evidence`.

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

## Map website (`site/`, GitHub Pages)

The website publishes **no new data**. `src/build_site.py` writes `site/data/` from the app's files above, at the default assumptions,
so each file keeps the licence of what it is derived from:

| File | Derived from | Licence |
|---|---|---|
| `cells.json`, `roofs.json` | `rooftop_grid.parquet`, `big_roofs.csv` (building footprints by VIDA) | ODbL v1.0 |
| `farms.json`, `subs.json` | `farm_patches.csv`, `farm_meta.json` | ODbL v1.0, containing ESA WorldCover (CC BY 4.0) and Copernicus DEM (notice and disclaimer on the page's About panel) |
| `solar.json`, `solar_geom.json`, `cities.json`, `places.json` | OSM snapshots (solar features and their outlines, place names), plus the hand corrections. `cities.json` adds the count of OSM solar features within 5 km of each city or town | ODbL v1.0 |
| `review.json` | The validation samples' id columns (`docs/validation/*_sample.csv`), the label vocabularies and column orders (`src/validation_common.py`), the corrections file's columns, and the hidden-roof file's columns, reasons and rows (`app/data/roof_exclusions.csv`) | Team's own work (sample points and hidden roofs come from the ODbL footprints and farm layer) |
| `districts.json`, `meta.json` | The app's district results (tracker, Lok Sabha figure, NASA POWER, footprints) | As the sources above |
| `districts.geojson`, `odisha.geojson` | DataMeet boundaries (modified) | CC BY 4.0 |

City hover numbers: installation counts are not published per city, so a city shows the OSM-mapped solar within 5 km and its
**district** total from the tracker, labelled as such. Nothing is split or estimated per city.

Base maps (loaded by the visitor's browser, not stored):
- **OpenStreetMap standard tiles** (tile.openstreetmap.org), darkened with a CSS filter in the dark theme. OSM tile usage policy: attribution, no bulk use.
- **Esri World Imagery** (optional "Satellite" view), attribution "Esri, Maxar, Earthstar Geographics". **UNVERIFIED:** Esri's terms for
  keyless use of this tile service in a public web page were not read. Remove the Satellite option if they turn out not to allow it.
- CARTO raster basemaps were not used: they now answer "API key required" (checked 2026-12-04).

**Review mode** (pencil button): a person corrects solar positions and labels the validation samples on the Esri satellite view.
It is human-only (no model guesses anything), keeps the work in the visitor's browser, sends nothing, stores no imagery, and
downloads CSVs in the exact project formats (`data/corrections/solar_corrections.csv`, `docs/validation/*_sample.csv`).

**Greenhouses and farm sheds on the large-roof list (2026-12-05).** Many large outlines are polytunnel greenhouses, shade-net
houses or poultry sheds, whose roofs cannot take panels. No open dataset marks them: an Overpass count on 2026-12-05 found, in
Odisha, 0 `building=greenhouse`, 3 `landuse=greenhouse_horticulture`, 11 farm-shed buildings and 31 `landuse=farmyard`. Two steps,
neither a new dataset:
- **Shape rule** (`app/model.py`, `Params.shed_max_width_m` = 18 m, `shed_min_length_ratio` = 4, sidebar controls): each outline is
  read as a rectangle from its box and area (`roof_shape()`), and long, narrow ones are left off. With the defaults it removes 1,442
  of 8,727 listed roofs. A rule of thumb, not validated: a look at 16 removed and 16 kept roofs on Esri imagery during development
  found both farm sheds and real roofs among the removed (long school, hostel and factory blocks), and square polyhouses among the
  kept. Its precision is not measured; `greenhouse` is now a `label_roof_type` value, so the 50-roof sample (redrawn 2026-12-05 from
  the 7,285 roofs left, before any labels existed) will show how many remain.
- **Hidden by hand** (`app/data/roof_exclusions.csv`, read and checked by `model.read_roof_exclusions()`): on the map website, a
  person switches to the satellite view, clicks an orange roof dot and hides it as a greenhouse, a farm shed or not a building.
  The page records the checker's name, the imagery and the reason, and downloads the whole file. Team's own work from looking at
  imagery (nothing copied), released under ODbL with the footprints. The validation population ignores these hides (it is drawn
  before them), so hiding a sampled roof never breaks the report.
- **`app/data/big_roofs_listed.csv`** (`src/export_listed_roofs.py`): `big_roofs.csv` with only the roofs the app lists with the
  default settings (7,285 of 8,809: 82 below the confidence threshold and 1,442 greenhouse / farm-shed shapes left out). Header
  and kept lines are copied byte for byte, so the format is identical; nothing is added, moved or rounded. The app still reads
  `big_roofs.csv` (the sidebar can loosen the rule). Re-run the script after new hides; `--check` and the tests catch a stale file.
Esri at zoom 18 was sharp enough to see single buildings at the first sample roofs (checked 2026-12-04); it shows no capture date,
so `imagery_date` is `unknown` unless another viewer gives it. The Esri terms caveat above applies to this mode too.

## Held but not used in the app

| Dataset | Why not used |
|---|---|
| OREDA `District-Wise.pdf` (Feb 2026): feasible capacity on **government buildings** (29 districts, 854 buildings, 68,468.52 kW). SHA-256 `340dd23eaf09b7590bceb6defbe96c6762f258b9ddea10201acb631177336c2a` | Government buildings only, and the first rows' text extraction is ambiguous. It could be added as a separate layer after manual transcription. |
| Microsoft GlobalMLBuildingFootprints, 25 level-9 tiles (CDLA Permissive 2.0) | **Incomplete for Odisha:** only 16 of 30 districts have data, so it would bias rankings. Superseded by VIDA, which also contains the Microsoft footprints. |
| WDPA / WDPCA protected areas | Licence forbids this use (commercial use and redistribution via interactive web maps); OSM protected areas used instead. |
| Global Energy Monitor, Global Solar Power Tracker (Feb 2026) | CC BY 4.0 (records with a TransitionZero ID are CC BY-NC 4.0), but the download needs a form with name and email; not submitted. |
| Kruitwagen et al. 2021 PV inventory (Zenodo 5005868, CC BY 4.0) | Snapshot to end of 2018, misses most Odisha plants built since. |
| NISE 2025 district table | All rights reserved; one state total is cited as a benchmark, nothing republished. |
| PM KUSUM 2.0 terms; PIB reuse terms; CARTO basemap terms; hackathon IP terms; the GRIDCO nodal-agency notice | Not found or not checked: UNVERIFIED. |
| `app/data/homes_district.csv` (added 2026-12-08 from the 6 Dec 2026 home-solar-data pack): district totals of 7,682,315 candidate home roofs at default settings (houses, modules that fit, recommended kWp, kWh/yr, central CFA worked out from the scheme's rates, not sanctioned). **ODbL v1.0** (derived from the VIDA footprints and OSM), containing Global Solar Atlas 2.0 (Solargis / World Bank Group, ESMAP; CC BY 4.0), GHSL GHS-BUILT-C and GHS-SMOD R2023A (European Commission JRC; CC BY 4.0) and Census 2011 HH-2A (GODL-India) values. Full provenance row and raw-input SHA-256s: `DATA.md` and `app/data/homes_meta.json` of that pack. | Read only by the 6 Dec code's Homes tab, which this copy does not have. Upper bounds, not surveyed homes. Checked 2026-12-08: every district total equals the sum of that pack's per-roof export rows. |
| `app/data/census_roof.csv` (added 2026-12-08, same pack): Census of India 2011, table HH-2A (HH0402A), "Households by predominant material of roof", Odisha, 30 districts × Total/Rural/Urban, via https://www.data.gov.in/resource/households-predominant-material-roof-census-houses-occupied-them-2011. **Government Open Data License - India**. Attribution: Office of the Registrar General & Census Commissioner, India, 2014, Households by predominant material of roof of census houses occupied by them, 2011, Open Government Data Platform India, 21/03/2014, <resource URL above>. Raw files' SHA-256 (from the pack's `DATA.md`): `ff9baa4b324bf365e0cb6df4f2338bcac2d279363e78388a91903004fdfaec19` (state), `63b5da568ccedc88dc751fb3bb957a6a8563ebe2df8d882977cd7ff0ef23cd25` (all-India). | Not read by this app yet (open item 1 asks for exactly this table). Households, not buildings; 2011. Checked 2026-12-08: roof classes add up to households and Total = Rural + Urban in every district. |
| `app/data/osm_solar_mount.csv` (added 2026-12-08, same pack): each OSM solar outline compared with the VIDA footprints (ground 277, no building under it 48, tagged as a building 1). **ODbL v1.0**. `big_roofs.csv` now also carries `roof_lat`/`roof_lon` (a point on the roof; the box centre `lat`/`lon` stays the key and is off the roof for 523 L- or U-shaped roofs) and `solar_share` (share of the outline inside a mapped OSM solar outline: 18 roofs, 10 of them on this app's default list) from the same comparison. | This app does not read these yet: it still flags "solar mapped" from the OSM point within `osm_match_m` (1 listed roof), while the 6 Dec code also counts `solar_share` > 0. |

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
5. **Validation:** label the 50 sampled roofs and the 30 sampled farm patches (both drawn; see `docs/validation/LABELLING_GUIDE.md`),
   then run `python src/validation_report.py` and `python pitch/pitch_numbers.py`. If time allows, have a second person re-label about 10 roofs without seeing the
   first labels, to show how far two checkers agree.
6. ~~Farm sources~~ Done 2026-12-04: device B's rows are above and in `app/data/DATA-LICENCES.md`.
7. ~~Hashes and dates for the remaining inputs~~ Done 2026-12-04: `docs/input_sha256.txt`. Access dates for these files are file
   timestamps, not fetch logs.
8. ~~**`app/data/osm_solar.csv` in git is the version from before the position fix**~~ Fixed in this working copy 2026-12-08
   (not committed yet): `app/data/osm_solar.csv` is now the post-fix file from the 6 Dec 2026 packs (taken from the merged CSV folder
   of 7 Dec; SHA-256 `cd71662aba93abde…`, byte-identical to the packs' copy, and `src/solar_positions.py` rebuilds it byte for byte
   from `data/processed/osm_solar_odisha.csv` and the 2026-12-04 outlines). `python src/build_site.py` now runs and every `site/data`
   file comes out byte-identical to the committed one; both tests pass. Device A still needs to commit the file on `main`.
   (Found 2026-12-04: the committed file had no `site_id`, `pos_src`, `area_m2` and one generator in Cuttack instead of Jajapur.)
9. 48 of the 269 candidate sites have no exact outline. Re-running `src/farm_outlines.py` with the OSM water mask and slope grid
   (a machine with `data/processed/farm/`) would recover most of them.
10. **Greenhouse / farm-shed shape rule is unvalidated** (see the map website section). The labels of open item 5 will show how many
   greenhouses are left on the list; hide the rest by hand. `big_roofs_all` in the pitch (every outline of at least 500 m²) still
   counts greenhouses, because the district bins hold no shapes.

## Attribution
Google-Microsoft Open Buildings combined by VIDA (ODbL v1.0), containing Google Open Buildings and Microsoft Global ML Building Footprints;
solar features © OpenStreetMap contributors (ODbL v1.0);
Census-2011 district boundaries by the DataMeet India community (CC BY 4.0, https://github.com/datameet/maps; modified: Odisha subset, simplified); NASA Langley Research Center POWER Project; Parliament of India / MNRE (Lok Sabha USQ 1698);
Solentra PM Surya Ghar tracker (third-party). Basemap © OpenStreetMap contributors, © CARTO.

Solar farm screening:
Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover
consortium (CC BY 4.0). Zanaga, D. et al., 2022. ESA WorldCover 10 m 2021 v200. doi:10.5281/zenodo.7254221.
Slope: produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided
under COPERNICUS by the European Union and ESA; all rights reserved. The organisations in charge of the Copernicus programme
by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM™-90.
Substations, power lines, water, protected areas, solar plants: © OpenStreetMap contributors, ODbL 1.0
(https://www.openstreetmap.org/copyright). Neither ESA nor the Copernicus programme endorses this tool.

Site analysis map: place names © OpenStreetMap contributors (ODbL v1.0); map tiles from tile.openstreetmap.org (© OpenStreetMap contributors, used under the OSMF tile usage policy); map library Leaflet 1.9.4 (BSD-2-Clause), bundled in `app/components/site_picker/vendor/` and checked against Leaflet's published SRI hashes.
