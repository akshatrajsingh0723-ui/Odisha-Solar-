# Project: Rooftop Solar Adoption Acceleration

## 1. Project Description

India has significant rooftop solar potential, but adoption remains uneven across states, districts and communities. Although government schemes such as PM Surya Ghar provide financial incentives, many suitable buildings remain without solar installations due to limited awareness, financial constraints, installation barriers and differences in local solar potential.

Our project aims to develop a geospatial intelligence platform that accelerates rooftop solar adoption, with Odisha as the primary focus. The platform will combine existing solar installation locations, satellite-derived building footprints, solar irradiation data and government adoption statistics to identify areas with high untapped rooftop solar potential.

Using geospatial analysis and predictive modelling, the system will estimate the number of potentially suitable rooftops, their possible electricity generation capacity and the gap between existing installations and potential adoption. It will rank districts and localities based on adoption opportunities and generate actionable recommendations for prioritising subsidies, awareness campaigns, financing support and solar installation infrastructure.

The ultimate objective is to help policymakers, DISCOMs and solar companies identify where rooftop solar adoption should be accelerated and make data-driven decisions to increase distributed renewable energy generation.

## 2. Dataset Requirements

### A. Existing Solar Installation Data — Essential

**Purpose:** Identify buildings and geographical areas where solar installations already exist.

Required information:
- Installation latitude and longitude.
- Installation type: rooftop or ground-mounted.
- Solar technology: photovoltaic.
- Installed capacity (kW/MW).
- Installation date or year.
- Number of solar panels, if available.
- Installation status.

Potential sources:
- OpenStreetMap (OSM) solar installation GeoJSON.
- PM Surya Ghar portal.
- Odisha DISCOMs and government renewable energy agencies.
- State renewable energy databases.

Preferred format: GeoJSON, CSV or shapefile.

### B. Building Footprint Data — Essential

**Purpose:** Identify buildings that could potentially adopt rooftop solar.

Required information:
- Building polygon geometry.
- Geographic coordinates.
- Building footprint area.
- Building classification, if available.
- Building identification or unique ID.
- Number of floors, if available.

Potential sources:
- Microsoft Global ML Building Footprints.
- OpenStreetMap building polygons.
- Satellite-derived building datasets.

Preferred format: GeoJSON, GeoPackage or shapefile.

### C. Solar Irradiation and Energy Potential Data — Essential

**Purpose:** Estimate the solar energy generation potential of different geographical locations.

Required information:
- Global Horizontal Irradiance (GHI).
- Direct Normal Irradiance (DNI).
- Global Tilted Irradiance (GTI).
- Photovoltaic power potential (PVOUT).
- Temperature and meteorological information.

Potential sources:
- Global Solar Atlas.
- NASA POWER.
- National solar resource datasets.

Preferred format: GeoTIFF, NetCDF, CSV or API data.

### D. Government Rooftop Solar Adoption Statistics — Essential

**Purpose:** Measure actual adoption and identify geographical adoption gaps.

Required information:
- State and district.
- Applications received.
- Installations completed.
- Installed capacity.
- Applications pending.
- Subsidy released.
- Monthly or yearly adoption statistics.
- Scheme and installation status.

Potential sources:
- PM Surya Ghar National Portal.
- Ministry of New and Renewable Energy (MNRE).
- Odisha government renewable energy agencies.
- DISCOM records.

Preferred format: CSV, Excel, PDF or API.

### E. Administrative Geographic Boundaries — Essential

**Purpose:** Connect all datasets to districts, blocks, towns and villages.

Required information:
- State boundaries.
- District boundaries.
- Block and tehsil boundaries.
- Municipal and urban boundaries.
- Village boundaries, wherever available.
- Administrative codes and unique identifiers.

Potential sources:
- Survey of India.
- Census of India.
- Odisha government GIS resources.
- DataMeet administrative boundary datasets.

Preferred format: GeoJSON or shapefile.

### F. Population and Socioeconomic Data — Additional

**Purpose:** Understand where financial, demographic and infrastructure-related barriers may be restricting adoption.

Required information:
- Population density.
- Number of households.
- Urban and rural classification.
- Household electrification.
- Income or consumption proxies.
- Electricity consumption, where available.

Potential sources:
- Census of India.
- Government open data portals.
- NFHS or other relevant statistical datasets.
- DISCOM and electricity distribution records.

### G. Electricity Distribution Infrastructure — Additional

**Purpose:** Understand whether local electricity infrastructure can support additional rooftop solar installations.

Required information:
- Distribution transformer locations.
- Distribution feeder information.
- Substation locations.
- Grid capacity and hosting capacity, if available.
- Electricity tariff categories.

Potential sources:
- Odisha DISCOMs.
- Power Grid and state electricity infrastructure records.
- Government energy databases.

## 3. Expected System Outputs

1. **Existing Solar Installation Map:** Geographical distribution of known rooftop solar installations.
2. **Untapped Rooftop Map:** Buildings without known solar installations that may be suitable for adoption.
3. **Solar Potential Estimation:** Estimated possible installed capacity and annual electricity generation.
4. **District Adoption Ranking:** Identify districts with high potential but comparatively low adoption.
5. **Adoption Gap Analysis:** Compare applications, installations and available rooftop potential.
6. **Priority Recommendation Engine:** Identify locations that should receive greater attention for subsidies, awareness and installation support.
7. **Interactive Dashboard:** Display maps, district statistics, solar potential and adoption trends.

## 4. Recommended Technology Stack

- Geospatial processing: Python, GeoPandas, Rasterio, Shapely.
- Mapping: Mapbox, Leaflet or Folium.
- Satellite and raster analysis: Google Earth Engine or Rasterio.
- Machine learning: Scikit-learn, XGBoost.
- Database: PostgreSQL with PostGIS.
- Backend: FastAPI.
- Frontend: React.
- Visualization: Plotly or other dashboard libraries.

## 5. Geographical Scope

Primary focus: Odisha, covering all 30 districts.

Secondary scope: Other Indian states to enable comparative analysis, benchmark adoption rates and identify successful implementation strategies.

The system should be designed so that additional states and datasets can be incorporated without changing its core architecture.


Dataset acquisition priority
I would collect the datasets in this order:
Priority	Dataset	Why it matters
1	Government adoption statistics	Establishes actual adoption
2	Building footprints	Establishes the potential building inventory
3	Solar irradiation	Estimates generation potential
4	OSM solar GeoJSON	Locates known installations
5	District boundaries	Enables spatial aggregation
6	DISCOM infrastructure	Improves feasibility assessment
7	Socioeconomic data	Improves intervention recommendations

Three important technical considerations
1. A building without an OSM solar tag is not necessarily a building without solar. You need to cross-reference OSM with official installation records wherever possible.

2. Building footprint area is not actual usable rooftop area. For accurate estimates, you eventually need roof slope, orientation, shading and obstructions from suitable satellite imagery, DSM or other elevation data.

3. Keep potential and adoption separate. Your model should produce two different metrics:
- Technical potential: How much rooftop solar could realistically be installed?
- Adoption opportunity: How much of that potential remains untapped, considering economic and infrastructure constraints?