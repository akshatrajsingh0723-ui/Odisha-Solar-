# Device B: DATA.md rows and Methods text for the solar farm screening layer (via A, for C's files)

Draft of 4 Dec 2026 (device B). Everything below was read from saved primary documents. `python src/farm_sources.py`
re-hashes the 16 evidence documents and checks every machine-readable quote (40 quotes; 3 more were read off scanned pages).
Raw files never travel; their SHA-256 values are in the appendix and in `app/data/farm_meta.json`.

## 1. Rows for DATA.md, "Used by the app" (same columns as the existing table)

| Dataset | What we hold | Licence (primary source) | Verification |
|---|---|---|---|
| **Land cover**: ESA WorldCover 10 m 2021 v200 (doi:10.5281/zenodo.7254221) | 7 tiles of 3°×3° (`data/raw/worldcover/`, 562 MB): N15E081, N18E081, N18E084, N18E087, N21E081, N21E084, N21E087 (every tile intersecting Odisha; none missing). Product User Manual v2.0 saved alongside. Used only as per-cell class counts on a 100 m grid. | **CC BY 4.0**. PUM v2.0 p.19 s.5.1: "The WorldCover product is provided free of charge, without restriction of use"; Zenodo record and the tile `license` tag say the same (read 2026-12-04). Data products must cite the dataset (s.5.1). | Byte count of every tile matched the S3 `Content-Length`; SHA-256 per tile in the appendix and in `farm_meta.json` → `sources.worldcover.tiles`. |
| **Elevation**: Copernicus DEM GLO-90, `COG_30` tiles on AWS Open Data (2021 release; 3 arc-second, about 90 m) | 30 tiles of 1°×1° (`data/raw/dem/`, 137 MB), every tile intersecting Odisha buffered by 0.05° (none missing). Used only for slope on the 100 m grid. | **Licence for COP-DEM-GLO-90-F Global 90m Full, Free & Open** (ESA, in the CCM data access licence issued 21/02/2025, pp.19-21; read 2026-12-04). Art. 4 allows reproduction, distribution, communication to the public and adaptation; Art. 5 free of charge. Art. 6(b) notice and Art. 6(c) disclaimer are required (text in section 4). Note: the `INFO/eula_F.pdf` inside each AWS tile folder is the GLO-30-R / EEA-10-R licence, not the GLO-90 one (recorded mismatch). | Byte counts matched S3; SHA-256 per tile in the appendix and `farm_meta.json` → `sources.dem.tiles`. |
| **Grid, water and protected areas**: OpenStreetMap via Overpass API (overpass-api.de), area `ISO3166-2=IN-OD` | Three dated snapshots in `data/raw/osm_power/`: `osm_power_odisha_2026-12-04.json` (`power=substation` + `power=line`; OSM base 2026-12-03T18:34Z; 501 substations, 1,639 lines), `osm_protected_odisha_2026-12-04.json` (`boundary=protected_area` + `leisure=nature_reserve`; 29 polygons), `osm_water_odisha_2026-12-04.json` (`natural=water` + `landuse=reservoir`; 9,470 polygons). Railway traction and industrial substations (27) are left out of the distance. | **ODbL v1.0** (openstreetmap.org/copyright, read 2026-12-04). Service: FOSSGIS terms for overpass-api.de say "Mass downloading of data is prohibited"; we ran four one-off queries. | SHA-256 in the appendix, in `.sha256` files and in `farm_meta.json` (`sources.osm_power`, `osm_protected`, `osm_water`). The fetch script refuses mirrors whose database is more than 14 days old (one mirror served a 2026-06-01 database). Only features inside Odisha are queried (as instructed), so near the state border a closer substation or line in a neighbouring state may exist. |
| **Existing solar plants** | Reuses `app/data/osm_solar.csv` rows with `kind == "plant"` (63 plants), already in DATA.md. | ODbL v1.0 | `farm_meta.json` records the SHA-256 of the copy used. |
| **Solar farm screening** (derived): `app/data/farm_patches.csv` + `app/data/farm_meta.json` | 20,928 candidate patches of at least 20 ha: 8,292 `open` (shrub, grass, bare) and 12,636 `open+crop` (agrivoltaic, stilt only). 2.99 MB. `farm_meta.json` holds every threshold, source hash, the evidence documents and the 474 substations drawn on the map. | **ODbL v1.0** for the file (patches are shaped and flagged with OSM data), containing adapted ESA WorldCover data (CC BY 4.0, attribution kept) and Copernicus DEM slope (notice and disclaimer kept). Our reading, not legal advice: CC BY 4.0 s.3(a)(4) allows an adapter's licence that does not stop recipients complying with CC BY. | `tests/test_farms.py` checks the contract columns, unique ids, district names, value ranges, the 3 MB budget, monotonic filters and the capacity formula. |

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

## 2. Rows for "Held but not used" / "Blocked or not available free"

| Dataset | Why not used |
|---|---|
| WDPA / WDPCA protected areas | Licence forbids this use (commercial use and redistribution via interactive web maps); OSM protected areas used instead. |
| Global Energy Monitor, Global Solar Power Tracker (Feb 2026) | CC BY 4.0 (records with a TransitionZero ID are CC BY-NC 4.0), but the download needs a form with name and email; not submitted. |
| Kruitwagen et al. 2021 PV inventory (Zenodo 5005868, CC BY 4.0) | Snapshot to end of 2018, misses most Odisha plants built since. |
| NISE 2025 district table | All rights reserved; one state total is cited as a benchmark, nothing republished. |
| PM KUSUM 2.0 terms; PIB reuse terms; CARTO basemap terms; hackathon IP terms; the GRIDCO nodal-agency notice | Not found or not checked: UNVERIFIED. |

## 3. Methods text (for `tab_methods.render` and README)

> **Solar farm screening (ground-mounted).** A separate layer that looks for open land where a ground-mounted plant could
> stand. Odisha is cut into 1-ha cells (100 m, Albers equal-area projection). Each 10 m ESA WorldCover 2021 pixel is
> counted in the cell that contains its centre. A cell is *open* when shrubland, grassland and bare ground make up at least
> 50 % of it and tree cover, built-up, water, wetland and mangrove less than 50 %; the agrivoltaic basis also counts
> cropland. Cells inside an OpenStreetMap river, reservoir or lake are dropped, because WorldCover shows dry river beds and
> reservoir margins as bare ground or grass, and cells steeper than 20 % are dropped too. Open cells are joined into patches
> (8-connected; patches over 2,500 ha are cut along a 5 km grid). For each patch: eligible area (open pixels only), land-cover
> shares, mean and 90th-percentile slope from the Copernicus DEM GLO-90, and the distance from its nearest cell to an OSM
> substation, an OSM power line and an existing solar plant, plus a flag if it touches an OSM protected area. Patches of at
> least 20 ha are kept (3 MB file budget). The sidebar then filters by area, slope (default 5 %: NREL 2024 "Limited" regime;
> NISE 2025 uses ≤ 10° for India), substation distance (default 5 km: PM-KUSUM 2024 "preferably within five km"),
> protected areas and distance from existing plants. Indicative capacity = area ÷ 1.62 ha per MW (MNRE, PIB 20 Jul 2023:
> four acres per MW); generation uses the same formula as rooftops. Farm MW is never added to rooftop potential.

## 4. Limitations and notices (for the Methods tab and README)

> **Land cover is not land availability.** It cannot show ownership, current use (grazing commons, fallow), legally designated
> forest without trees, or Fifth Schedule status. Patches are screening candidates, not sites. WorldCover's grassland class
> "may also contain uncultivated cropland" and it counts mines and waste dumps as bare ground (PUM v2.0, Table 3), so large
> patches in the Talcher and Ib Valley coalfields, near ports or on sand-mining leases need a lease-map check. WorldCover
> accuracy is 76.7 ± 0.5 % globally and 82.1 ± 1.0 % for Asia; there is no Odisha figure. The DEM is a surface model, so tree
> lines and villages raise the slope. OSM maps only 4 substations at 33 kV or less in Odisha, so distances to PM-KUSUM-type
> (33/11 kV) substations are upper bounds, and substations or lines in neighbouring states are not included. OSM protected
> areas and reserved forests are incomplete. Patches under 20 ha (48.8 % of the open land) are not in the app, including most
> PM-KUSUM-size parcels. For the agrivoltaic basis most rows are 5 km grid squares cut from one continuous farmland area.
> PM-KUSUM figures are benchmarks only: MNRE's OM of 25 Nov 2026 allows no completion beyond 31.03.2027, and PM KUSUM 2.0 is a
> proposal. The `open+crop` basis is **agrivoltaic (stilt) only** (PM-KUSUM 2019 guidelines: agricultural land "in stilt
> fashion"; the 2024 guidelines describe Component A plants as "Ground/ Stilt Mounted" on farmers' land).

Attribution block (keep together):

> Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover
> consortium (CC BY 4.0). Zanaga, D. et al., 2022. ESA WorldCover 10 m 2021 v200. doi:10.5281/zenodo.7254221.
> Slope: produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided
> under COPERNICUS by the European Union and ESA; all rights reserved. The organisations in charge of the Copernicus programme
> by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM™-90.
> Substations, power lines, water, protected areas, solar plants: © OpenStreetMap contributors, ODbL 1.0
> (https://www.openstreetmap.org/copyright). Neither ESA nor the Copernicus programme endorses this tool.

Farm sample (TEAM_PLAN section 4): B sends no file to C; this reaches C through A. Draw the sample on system A, after this
hand-off is applied, from `land_basis == "open"`. `patch_id` is stable only within one build, so keep the sampled rows'
`lat`, `lon` and `area_ha` with the labels.

## Appendix: SHA-256 of every raw file used (accessed 2026-12-04)

WorldCover (`data/raw/worldcover/`):
```
c8688cf916236e6df08aa076ac813bd3562a122b8feae92c92de6b78989e24e6  ESA_WorldCover_10m_2021_v200_N15E081_Map.tif
6c3470a2b235883df2577441199a6e730055776b86eb81f2b9e7f6adbd88278d  ESA_WorldCover_10m_2021_v200_N18E081_Map.tif
43a88a24791410e97c68b06be427b2d59a5fbcf73eeb7c7ed224c516fbc7b815  ESA_WorldCover_10m_2021_v200_N18E084_Map.tif
21c1aa0b7189713fd823b8944c4e359695a906813cf109c7c985f9a831941b12  ESA_WorldCover_10m_2021_v200_N18E087_Map.tif
a2041f7e61ce3abed44fd367d9222154141b01b96f3ab3664f609df25e52cd8f  ESA_WorldCover_10m_2021_v200_N21E081_Map.tif
aca090736006257bb9ecdbac7a1a03597d38bf0ed56504ac9499ec003e84fbbe  ESA_WorldCover_10m_2021_v200_N21E084_Map.tif
a652fbd8e327ceb600d309f1934223a8d95d7ab0902dbc524c830aba9587b160  ESA_WorldCover_10m_2021_v200_N21E087_Map.tif
4301a3d95260d88bd4315f43ccf2a12ef74ad391109b9f36e22b6e51d8490107  WorldCover_PUM_V2.0.pdf
```
OpenStreetMap (`data/raw/osm_power/`):
```
812645a1eda18d174a1f5a0451bcd3aa5049e9d97fc29306850d535640763e80  osm_power_odisha_2026-12-04.json      (OSM base 2026-12-03T18:34:38Z)
706031b98e3e8e9a67eaf13e288648ef31c4028d7bef4946bcc25d3b2415b1d7  osm_protected_odisha_2026-12-04.json  (OSM base 2026-12-03T18:38:49Z)
0eea7312e2170126a3a92f173e66e50b28a710d15cc00a11d4860bcfd9263fcf  osm_water_odisha_2026-12-04.json      (OSM base 2026-12-03T18:53:06Z)
```
Copernicus DEM GLO-90 (`data/raw/dem/`, 30 tiles): listed in `app/data/farm_meta.json` → `sources.dem.tiles` and in
`data/raw/dem/manifest.json`; each tile also has a `.sha256` file. District boundaries (DataMeet, fetched by A's
`src/fetch_boundaries.py`): `farm_meta.json` → `sources.boundaries.files`.
