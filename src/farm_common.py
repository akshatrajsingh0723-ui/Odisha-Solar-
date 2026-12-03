"""Shared helpers for the solar farm screening pipeline (device B): paths, hashing, downloads, the Odisha outline and the grid.

Run every farm script from the project root. Raw downloads go to data/raw/<source>/ with a .sha256 file next to each saved file,
and a per-source manifest.json (URL, bytes, SHA-256, access date). Intermediates go to data/processed/farm/.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import date
from pathlib import Path

import requests

RAW = Path("data/raw")
PROC = Path("data/processed/farm")
DISTRICTS = Path("data/processed/odisha_districts_2011.geojson")  # written by src/fetch_boundaries.py
UA = {"User-Agent": "odisha-solar-screening/1.0 (open-data research script)"}

# Equal-area projection for the whole state (Odisha straddles UTM zones 44N and 45N, so one UTM zone would distort one end).
# Albers conic with standard parallels inside the state: area is exact, distances and slopes are off by well under 1 %.
CRS_AEA = "+proj=aea +lat_1=18.5 +lat_2=21.5 +lat_0=20 +lon_0=84.5 +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
CRS_NAME = "Albers Equal Area Conic, WGS84, standard parallels 18.5N and 21.5N, origin 20N 84.5E (custom, metres)"
CELL_M = 100.0  # grid cell edge: 100 m, so one cell = 1 ha


def sha256(path: str | os.PathLike) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_sha256(path: str | os.PathLike) -> str:
    digest = sha256(path)
    Path(f"{path}.sha256").write_text(f"{digest}  {os.path.basename(path)}\n")
    return digest


def head_size(url: str, tries: int = 4) -> int | None:
    """Content-Length of a URL, or None when the object does not exist (404/403 on S3)."""
    for i in range(tries):
        try:
            r = requests.head(url, headers=UA, timeout=60, allow_redirects=True)
            if r.status_code in (403, 404):
                return None
            r.raise_for_status()
            return int(r.headers["Content-Length"])
        except requests.RequestException as e:
            print(f"  HEAD retry {i + 1}: {e}", flush=True)
            time.sleep(5 * 2 ** i)
    raise RuntimeError(f"HEAD failed for {url}")


def download(url: str, path: str | os.PathLike, expect_bytes: int | None = None, tries: int = 5) -> None:
    """Stream a file to disk (via a .part file), retrying with exponential backoff. Verifies the byte count when known."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    for i in range(tries):
        try:
            with requests.get(url, headers=UA, stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(part, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            got = part.stat().st_size
            if expect_bytes is not None and got != expect_bytes:
                raise IOError(f"size mismatch: got {got}, expected {expect_bytes}")
            part.replace(path)
            return
        except (requests.RequestException, IOError) as e:
            wait = 10 * 2 ** i
            print(f"  download retry {i + 1}/{tries} in {wait}s: {e}", flush=True)
            time.sleep(wait)
    raise RuntimeError(f"download failed: {url}")


def update_manifest(folder: Path, key: str, entry: dict) -> None:
    """Record one saved file in <folder>/manifest.json (URL, bytes, SHA-256, accessed)."""
    mf = folder / "manifest.json"
    m = json.loads(mf.read_text()) if mf.exists() else {}
    m[key] = entry
    mf.write_text(json.dumps(m, indent=1, sort_keys=True))


def load_manifest(folder: Path) -> dict:
    mf = folder / "manifest.json"
    return json.loads(mf.read_text()) if mf.exists() else {}


def today() -> str:
    return date.today().isoformat()


def odisha_districts():
    """The 30 Census-2011 districts (GeoDataFrame, EPSG:4326) with a `district` column."""
    import geopandas as gpd
    if not DISTRICTS.exists():
        raise SystemExit(f"{DISTRICTS} not found: run python src/fetch_boundaries.py first")
    d = gpd.read_file(DISTRICTS)[["DISTRICT", "geometry"]].rename(columns={"DISTRICT": "district"})
    assert len(d) == 30, len(d)
    return d.to_crs(4326)


def odisha_outline():
    """Union of the 30 districts (shapely geometry, lon/lat)."""
    return odisha_districts().geometry.union_all()
