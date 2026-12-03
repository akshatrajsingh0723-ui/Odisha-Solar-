"""Download the ESA WorldCover 10 m 2021 v200 land-cover tiles that touch Odisha.  Licence: CC BY 4.0.

Attribution: "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium"
(see docs/handoff/B_data_rows.md for the licence evidence and the hashed Product User Manual).

Tiles are 3 x 3 degrees, named by their lower-left corner (e.g. N18E084). The script lists every 3-degree tile whose box intersects
the Odisha outline (Census-2011 districts, buffered by 0.02 degrees), asks the bucket whether it exists (sea tiles do not),
then downloads it, checks the byte count against the bucket and writes a .sha256 file and data/raw/worldcover/manifest.json.

Usage: python src/fetch_worldcover.py      (files already saved with the right size are kept; about 560 MB in total)
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).parent))
from farm_common import RAW, download, head_size, odisha_outline, today, update_manifest, write_sha256  # noqa: E402

OUT = RAW / "worldcover"
BUCKET = "https://esa-worldcover.s3.eu-central-1.amazonaws.com"
TILE_URL = BUCKET + "/v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"
DOCS = {"WorldCover_PUM_V2.0.pdf": BUCKET + "/v200/2021/docs/WorldCover_PUM_V2.0.pdf"}


def tile_name(lat0: int, lon0: int) -> str:
    return f"{'N' if lat0 >= 0 else 'S'}{abs(lat0):02d}{'E' if lon0 >= 0 else 'W'}{abs(lon0):03d}"


def odisha_tiles() -> list[str]:
    shape = odisha_outline().buffer(0.02)
    xmin, ymin, xmax, ymax = shape.bounds
    tiles = []
    for lat0 in range(3 * math.floor(ymin / 3), math.ceil(ymax), 3):
        for lon0 in range(3 * math.floor(xmin / 3), math.ceil(xmax), 3):
            if box(lon0, lat0, lon0 + 3, lat0 + 3).intersects(shape):
                tiles.append(tile_name(lat0, lon0))
    return tiles


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = odisha_tiles()
    print("3-degree tiles intersecting Odisha:", ", ".join(wanted), flush=True)
    files = {**{f"ESA_WorldCover_10m_2021_v200_{t}_Map.tif": TILE_URL.format(tile=t) for t in wanted}, **DOCS}
    missing = []
    for name, url in files.items():
        size = head_size(url)
        if size is None:
            missing.append(name)
            print(f"{name}: not in bucket (sea tile)", flush=True)
            continue
        path = OUT / name
        if path.exists() and path.stat().st_size == size and Path(f"{path}.sha256").exists():
            print(f"{name}: already saved ({size / 1e6:.0f} MB)", flush=True)
            continue
        print(f"{name}: downloading {size / 1e6:.0f} MB", flush=True)
        download(url, path, expect_bytes=size)
        digest = write_sha256(path)
        update_manifest(OUT, name, {"url": url, "bytes": size, "sha256": digest, "accessed": today()})
        print(f"  sha256 {digest}", flush=True)
    update_manifest(OUT, "_not_in_bucket", {"tiles": missing, "checked": today()})
    print("done:", len(files) - len(missing), "files in", OUT)


if __name__ == "__main__":
    main()
