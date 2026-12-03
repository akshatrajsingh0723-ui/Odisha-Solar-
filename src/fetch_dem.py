"""Download Copernicus DEM GLO-90 tiles (COG_30 on AWS: 3 arc-second, about 90 m) covering Odisha.

Licence: the Copernicus DEM GLO-90 licence (allows reproduction, distribution and derived products, with a required notice
and a liability disclaimer; exact text and the hashed licence document are recorded in docs/handoff/B_data_rows.md and shown
in the farm tab). Note that Copernicus DEM is a surface model (DSM): it includes trees and buildings.

Tiles are 1 x 1 degree, named by their lower-left corner (Copernicus_DSM_COG_30_N20_00_E085_00_DEM). The script lists every tile
whose box intersects the Odisha outline buffered by 0.05 degrees (so slopes at the border have neighbours), asks the bucket
whether it exists (sea tiles do not), downloads it, checks the byte count and writes .sha256 files and manifest.json.

Usage: python src/fetch_dem.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).parent))
from farm_common import RAW, download, head_size, odisha_outline, today, update_manifest, write_sha256  # noqa: E402

OUT = RAW / "dem"
BUCKET = "https://copernicus-dem-90m.s3.eu-central-1.amazonaws.com"


def tile_id(lat0: int, lon0: int) -> str:
    ns = f"{'N' if lat0 >= 0 else 'S'}{abs(lat0):02d}_00"
    ew = f"{'E' if lon0 >= 0 else 'W'}{abs(lon0):03d}_00"
    return f"Copernicus_DSM_COG_30_{ns}_{ew}_DEM"


def odisha_tiles() -> list[str]:
    shape = odisha_outline().buffer(0.05)
    xmin, ymin, xmax, ymax = shape.bounds
    return [tile_id(lat0, lon0)
            for lat0 in range(math.floor(ymin), math.ceil(ymax))
            for lon0 in range(math.floor(xmin), math.ceil(xmax))
            if box(lon0, lat0, lon0 + 1, lat0 + 1).intersects(shape)]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = odisha_tiles()
    print(len(wanted), "1-degree tiles intersect Odisha", flush=True)
    missing = []
    for t in wanted:
        url = f"{BUCKET}/{t}/{t}.tif"
        size = head_size(url)
        if size is None:
            missing.append(t)
            print(f"{t}: not in bucket (sea)", flush=True)
            continue
        path = OUT / f"{t}.tif"
        if path.exists() and path.stat().st_size == size and Path(f"{path}.sha256").exists():
            continue
        print(f"{t}: downloading {size / 1e6:.1f} MB", flush=True)
        download(url, path, expect_bytes=size)
        digest = write_sha256(path)
        update_manifest(OUT, path.name, {"url": url, "bytes": size, "sha256": digest, "accessed": today()})
    update_manifest(OUT, "_not_in_bucket", {"tiles": missing, "checked": today()})
    print("done:", len(wanted) - len(missing), "tiles in", OUT, "; not in bucket:", len(missing))


if __name__ == "__main__":
    main()
