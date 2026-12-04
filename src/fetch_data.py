"""Rebuild everything the app uses from original sources, in order.

    python src/fetch_data.py                    # full rebuild (downloads ~4.6 GB of building footprints once)
    python src/fetch_data.py --refresh-tracker  # also take a fresh snapshot of the district adoption tracker
    python src/fetch_data.py --refresh-osm      # also take a fresh OpenStreetMap solar snapshot
    python src/fetch_data.py --skip-farms       # rooftop layer only (the farm layer downloads ~700 MB of land cover and DEM)

Run from the repository root with requirements-pipeline.txt installed. Each step is idempotent:
downloaded files are reused when present and size/hash checks pass.
"""
import subprocess
import sys

STEPS = [
    ["src/fetch_boundaries.py"],
    ["src/vida_cells.py"],        # which footprint files cover Odisha (listing only)
    ["src/vida_download.py"],     # download them, verifying byte sizes
    ["src/process_vida.py"],      # stream-aggregate footprints to district x area x confidence bins
    ["src/process_rooftop_grid.py"],  # same footprints -> ~1 km grid of candidate roofs + largest roofs per district
    ["src/fetch_osm_solar.py"] + (["--refresh"] if "--refresh-osm" in sys.argv else []),  # mapped solar (ODbL)
    ["src/fetch_osm_solar_geom.py"] + (["--refresh"] if "--refresh-osm" in sys.argv else []),  # their outlines (ODbL)
    ["src/fetch_nasa_power.py"],
    ["src/fetch_adoption.py"] + (["--refresh-tracker"] if "--refresh-tracker" in sys.argv else []),
    ["src/clean_adoption.py"],
    ["src/build_app_data.py"],
    ["src/fetch_osm_places.py"] + (["--refresh"] if "--refresh-osm" in sys.argv else []),  # place names (ODbL)
    ["src/build_site_picker_data.py"],  # app/components/site_picker/places.json, odisha.geojson
]
if "--skip-farms" not in sys.argv:  # solar farm screening; needs app/data/osm_solar.csv from build_app_data.py
    STEPS += [
        ["src/fetch_worldcover.py"],   # ESA WorldCover 2021 v200, 7 tiles (562 MB), SHA-256 recorded
        ["src/fetch_dem.py"],          # Copernicus DEM GLO-90, 30 tiles (137 MB)
        ["src/fetch_osm_power.py"],    # OSM substations, lines, protected areas, water (dated snapshots)
        ["src/process_farm_sites.py"], # 100 m equal-area grid -> open-land patches
        ["src/build_farm_data.py"],    # app/data/farm_patches.csv, farm_meta.json
    ]
for step in STEPS:
    print(f"\n=== {' '.join(step)}", flush=True)
    subprocess.run([sys.executable, *step], check=True)
print("\nDone. Run: streamlit run app/streamlit_app.py")
