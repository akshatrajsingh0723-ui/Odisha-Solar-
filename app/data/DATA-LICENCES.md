# Licences for files in this folder

| File | Derived from | Licence |
|---|---|---|
| `building_bins.csv` | Google-Microsoft Open Buildings, combined by VIDA (contains Google Open Buildings V3 and Microsoft Global ML Building Footprints) | **ODbL v1.0**. This is a derived database: redistributions must keep this licence and attribution. https://opendatacommons.org/licenses/odbl/1-0/ |
| `districts.geojson`, `district_areas.csv` | [Census-2011 district boundaries](https://github.com/datameet/maps) by the DataMeet India community. **Modified**: Odisha subset (30 districts), simplified (0.005° tolerance), coordinates rounded to 4 decimals, areas computed (`src/build_app_data.py`). | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `solar_resource.csv` | NASA Langley Research Center POWER Project | NASA POWER data terms |
| `adoption.csv`, `tracker_daily.csv` | Solentra PM Surya Ghar tracker (third-party; reads pmsuryaghar.gov.in) | No licence stated; factual figures cited with source |
| `rooftop_grid.parquet`, `big_roofs.csv`, `big_roofs_listed.csv` (the rows of `big_roofs.csv` the app lists now), `roof_exclusions.csv` (roofs hidden by hand) | Same footprints as `building_bins.csv`, on a 0.01° grid and as a largest-roofs list | **ODbL v1.0** derived database: keep this licence and attribution when redistributing, including CSV downloads from the app. |
| `osm_solar.csv` | © OpenStreetMap contributors (Overpass API snapshot, see `meta.json` → `osm_solar`) | **ODbL v1.0** (https://www.openstreetmap.org/copyright) |
| `osm_solar_mount.csv` | OSM solar outlines compared with the VIDA footprints (6 Dec 2026 pack, `src/solar_mounting.py` there); `big_roofs.csv` also carries `roof_lat`, `roof_lon`, `solar_share` from the same comparison | **ODbL v1.0** |
| `homes_district.csv` | Home solar plans, district totals (6 Dec 2026 pack, `src/build_home_data.py` there): VIDA footprints (ODbL) laid out with modules; values from the Global Solar Atlas 2.0 (PVOUT, optimum tilt; Solargis / World Bank Group, ESMAP; CC BY 4.0), GHSL GHS-BUILT-C and GHS-SMOD R2023A (European Commission JRC; CC BY 4.0) and Census 2011 HH-2A shares (GODL-India) | **ODbL v1.0**, containing CC BY 4.0 and GODL-India values: keep those attributions (listed in `homes_meta.json` → `sources` of the 6 Dec pack) |
| `census_roof.csv` | Census of India 2011, table HH-2A (HH0402A), Odisha districts, via data.gov.in (6 Dec 2026 pack, `src/census_roof.py` there; `pct_concrete` computed) | [Government Open Data License - India](https://www.data.gov.in/sites/default/files/Gazette_Notification_OGDL.pdf). Attribution: Office of the Registrar General & Census Commissioner, India, 2014, Households by predominant material of roof of census houses occupied by them, 2011, Open Government Data Platform India, 21/03/2014 |
| `farm_patches.csv`, `farm_meta.json` | Candidate solar farm patches: ESA WorldCover 10 m 2021 v200 land cover (adapted), Copernicus DEM GLO-90 slope (adapted), and OpenStreetMap substations, power lines, water, protected areas and solar plants (see `farm_meta.json` → `sources`) | **ODbL v1.0** (https://opendatacommons.org/licenses/odbl/1-0/), containing adapted ESA WorldCover data (CC BY 4.0) and Copernicus DEM data (licence notice and disclaimer below). The tab's CSV download carries these notices in `#` lines. |
| `../components/site_picker/places.json` | Place names from OpenStreetMap (Overpass snapshot 2026-12-04), with their district | **ODbL v1.0** © OpenStreetMap contributors |
| `../components/site_picker/odisha.geojson` | Union of `districts.geojson` (DataMeet, modified) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `../components/site_picker/vendor/leaflet.*` | Leaflet 1.9.4 map library | BSD-2-Clause (`vendor/LEAFLET-LICENSE.txt`) |
| `meta.json` | Lok Sabha Unstarred Question 1698 (MNRE), plus provenance of the above | Public record |
| `validation_summary.json` | Counts from the team's own hand-check labels (`docs/validation/*.csv`), made by looking at imagery. It holds counts and dates only: no coordinates and no imagery. (The sample CSVs in `docs/validation/` copy coordinates and areas from `big_roofs.csv`, so those columns stay ODbL.) | Team's own work |

## Notices for `farm_patches.csv` and `farm_meta.json` (keep together)

Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover
consortium (CC BY 4.0). Zanaga, D. et al., 2022. ESA WorldCover 10 m 2021 v200. doi:10.5281/zenodo.7254221.
Slope: produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided
under COPERNICUS by the European Union and ESA; all rights reserved. The organisations in charge of the Copernicus programme
by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM™-90.
Substations, power lines, water, protected areas, solar plants: © OpenStreetMap contributors, ODbL 1.0
(https://www.openstreetmap.org/copyright). Neither ESA nor the Copernicus programme endorses this tool.
