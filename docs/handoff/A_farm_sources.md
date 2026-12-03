# Leads for device B: solar farm screening sources (from device A, 3 Dec 2026)

**These are research leads, not verified project facts.** Before using any of them, open the primary page yourself.
Save and hash the document (or quote it into DATA.md hand-off rows), and note the access date. Items marked UNVERIFIED could not be confirmed.

## Land cover: ESA WorldCover 10 m 2021 v200
- Licence: CC BY 4.0, "provided free of charge, without restriction of use" (Product User Manual v2.0, §5.1).
  Attribution: "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium".
  PUM: https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PUM_V2.0.pdf
- Tile URL: `https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{TILE}_Map.tif`.
  Tiles are 3°×3°, named by their lower-left corner.
- Tiles touching Odisha's box, with sizes from the bucket listing: N15E081 (39 MB), N18E081 (132), N18E084 (54), N18E087 (2), N21E081 (124), N21E084 (128), N21E087 (82). About 560 MB in all.
  N15E084 does not exist (sea). For the exact set, intersect the grid file https://esa-worldcover.s3.eu-central-1.amazonaws.com/esa_worldcover_grid_composites.fgb with the Odisha boundary.
- Classes: 10 tree, 20 shrubland, 30 grassland, 40 cropland, 50 built-up, 60 bare/sparse, 70 snow/ice, 80 water, 90 herbaceous wetland, 95 mangroves, 100 moss/lichen.
  No-data value: UNVERIFIED (read it from the GeoTIFF).

## Elevation: Copernicus DEM
- The EULA ships inside each tile's `INFO/` folder. Art. 4 allows distribution and adaptation, so derived products are fine.
- Art. 6(b) notice for modified data: "produced using Copernicus WorldDEM-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved". Art. 6(c) requires a liability disclaimer too.
- **Codes: `COG_30` = GLO-90 (90 m), `COG_10` = GLO-30 (30 m).** GLO-90 tile (about 6 MB):
  `https://copernicus-dem-90m.s3.eu-central-1.amazonaws.com/Copernicus_DSM_COG_30_N20_00_E085_00_DEM/Copernicus_DSM_COG_30_N20_00_E085_00_DEM.tif`
  1°×1° tiles named by the lower-left corner. Odisha needs about N17-N22 × E081-E087; some of those are sea and do not exist.

## PM-KUSUM Component A (MNRE guidelines, PDF metadata 2019-07-22): https://pmkusum.mnre.gov.in/assets/pdf/KUSUMguidelines.pdf
- Plant size: "500 kW to 2 MW". Smaller plants are allowed "in specific cases".
- Land: "primarily on Barren / uncultivable land". Agricultural land only "in stilt fashion".
  **So the `open+crop` basis must be labelled "agrivoltaic (stilt) only", not ordinary ground-mounted.**
- Substation: "preferably installed within five km radius of the sub-stations". This is a preference, not a rule.
  The 2022 MNRE FAQ (PIB) says "should be within 5 km": https://static.pib.gov.in/WriteReadData/specificdocs/documents/2022/jun/doc202261766501.pdf
- Who can build: farmers, groups of farmers, cooperatives, panchayats, FPOs, WUAs, or through developers or the DISCOM.
- UNVERIFIED: the comprehensive guidelines dated 17.01.2024 reportedly supersede the 2019 text. mnre.gov.in only renders in a browser. Check https://mnre.gov.in/en/pradhan-mantri-kisan-urja-suraksha-evam-utthaan-mahabhiyaan-pm-kusum/

## Land per MW
- "an average of four acres of land is required to set up 1 MW capacity". MNRE's Lok Sabha reply, PIB, 20 Jul 2023: https://pib.gov.in/PressReleasePage.aspx?PRID=1941142
  4 acres is about 1.62 ha, so a sensible `ha_per_mw` default is 1.62 with this citation. Keep it a slider.
- UNVERIFIED: "5 acres per MW" for solar parks (seen only in third-party copies).

## Slope (none Indian; sources state **percent** slope, so the contract uses percent)
- NREL TP-6A20-51946 (2012), rural utility-scale PV: excludes slope ≥ 3%. https://www.osti.gov/servlets/purl/1219777
- NREL TP-6A20-87843 (Jan 2024), Table 4: > 10% excluded (Reference regime), > 5% (Limited regime). https://docs.nlr.gov/docs/fy24osti/87843.pdf
- IRENA 2021 (Mauritania zoning): PV slope "below 11%". https://www.irena.org/-/media/Files/IRENA/Agency/Publication/2021/Jun/IRENA_utility_solar_wind_Mauritania_2021.pdf
- Suggested slider: max slope 3-15%, default 5% (NREL "Limited"), citing the source in the help text.

## Protected areas
- **Do not use WDPA/WDPCA in the app.** Its terms (https://www.protectedplanet.net/en/legal) forbid commercial use and sub-licensing without permission, and forbid redistribution through interactive web maps that give download access. A derived GeoJSON in the browser likely counts.
- Use OpenStreetMap (ODbL) instead: `boundary=protected_area` (+ `protect_class`, `protection_title`), `leisure=nature_reserve`.
  India guidance: https://wiki.openstreetmap.org/wiki/India/Forests. Reserve Forest boundaries are also mapped as `boundary=protected_area` where present. Coverage is incomplete; say so in the app.

## Existing solar farms (to avoid re-proposing built sites)
- Already in the app: OSM `power=plant` + `plant:source=solar`, 63 in Odisha (`app/data/osm_solar.csv`, `kind == "plant"`).
- Global Energy Monitor, Global Solar Power Tracker: CC BY 4.0, utility-scale ≥ 1 MW, release Feb 2026. Records carrying a TransitionZero ID are CC BY-NC 4.0, so **drop those rows**. https://globalenergymonitor.org/projects/global-solar-power-tracker/
- Kruitwagen et al. 2021 global PV inventory: CC BY 4.0, v1.0.0 (2021, so dated). https://zenodo.org/records/5005868
- TZ-SAM: CC BY-NC 4.0, so do not use it.
