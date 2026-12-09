"""The large-roof dataset with only the roofs the app lists now: app/data/big_roofs_listed.csv.

    python src/export_listed_roofs.py          # write it
    python src/export_listed_roofs.py --check  # exit 1 if the file on disk is not what this script would write

Same format as app/data/big_roofs.csv: the header and every kept line are copied byte for byte, in the original order, so
the columns, number formatting and line endings cannot change. Only rows are left out. A row is kept when it is on the
large-roof list with the DEFAULT settings (app/model.py big_roofs(data, Params())): at least 500 m2, Google confidence
>= 0.70 or a Microsoft footprint, not a long, narrow greenhouse / farm-shed shape, and not hidden by hand in
app/data/roof_exclusions.csv. Nothing is added, moved or rounded.

Derived from Google-Microsoft Open Buildings by VIDA, so the file is ODbL v1.0 like big_roofs.csv.
Run it again after app/data/roof_exclusions.csv or the default Params change (tests/test_roof_filter.py checks it).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import model  # noqa: E402

SOURCE = ROOT / "app" / "data" / "big_roofs.csv"
OUT = ROOT / "app" / "data" / "big_roofs_listed.csv"


def build(data: dict | None = None) -> bytes:
    data = model.load_data() if data is None else data
    raw = SOURCE.read_bytes().splitlines(keepends=True)
    rows = data["big_roofs"]
    if len(raw) != len(rows) + 1:
        raise ValueError(f"{SOURCE.name}: {len(raw) - 1} data lines but {len(rows)} parsed rows (quoted line breaks?)")
    keys = model.roof_key(rows["district"], rows["lat"], rows["lon"], rows["area_in_meters"])
    if keys.duplicated().any():
        raise ValueError(f"{SOURCE.name}: two rows share district, position and area")
    listed = model.big_roofs(data, model.Params())
    keep = set(model.roof_key(listed["district"], listed["lat"], listed["lon"], listed["area_in_meters"]))
    lines = [raw[0]] + [line for line, k in zip(raw[1:], keys) if k in keep]
    if len(lines) - 1 != len(listed):
        raise ValueError(f"kept {len(lines) - 1} lines for {len(listed)} listed roofs")
    return b"".join(lines)


def main() -> None:
    out = build()
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_bytes() == out
        print(f"{OUT.relative_to(ROOT)} {'is up to date' if same else 'is STALE: run python src/export_listed_roofs.py'}")
        sys.exit(0 if same else 1)
    OUT.write_bytes(out)
    src, new = pd.read_csv(SOURCE), pd.read_csv(OUT)
    print(f"wrote {OUT.relative_to(ROOT)}: {len(new):,} of {len(src):,} rows, columns {list(new.columns)}")


if __name__ == "__main__":
    main()
