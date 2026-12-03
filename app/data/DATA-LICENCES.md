# Licences for files in this folder

| File | Derived from | Licence |
|---|---|---|
| `building_bins.csv` | Google-Microsoft Open Buildings, combined by VIDA (contains Google Open Buildings V3 and Microsoft Global ML Building Footprints) | **ODbL v1.0**. This is a derived database: redistributions must keep this licence and attribution. https://opendatacommons.org/licenses/odbl/1-0/ |
| `districts.geojson`, `district_areas.csv` | [Census-2011 district boundaries](https://github.com/datameet/maps) by the DataMeet India community. **Modified**: Odisha subset (30 districts), simplified (0.005° tolerance), coordinates rounded to 4 decimals, areas computed (`src/build_app_data.py`). | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `solar_resource.csv` | NASA Langley Research Center POWER Project | NASA POWER data terms |
| `adoption.csv`, `tracker_daily.csv` | Solentra PM Surya Ghar tracker (third-party; reads pmsuryaghar.gov.in) | No licence stated; factual figures cited with source |
| `rooftop_grid.parquet`, `big_roofs.csv` | Same footprints as `building_bins.csv`, on a 0.01° grid and as a largest-roofs list | **ODbL v1.0** derived database: keep this licence and attribution when redistributing, including CSV downloads from the app. |
| `osm_solar.csv` | © OpenStreetMap contributors (Overpass API snapshot, see `meta.json` → `osm_solar`) | **ODbL v1.0** (https://www.openstreetmap.org/copyright) |
| `meta.json` | Lok Sabha Unstarred Question 1698 (MNRE), plus provenance of the above | Public record |
| `validation_summary.json` | Counts from the team's own hand-check labels (`docs/validation/*.csv`), made by looking at imagery. It holds counts and dates only: no coordinates and no imagery. (The sample CSVs in `docs/validation/` copy coordinates and areas from `big_roofs.csv`, so those columns stay ODbL.) | Team's own work |
