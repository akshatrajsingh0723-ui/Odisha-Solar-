"""Record SHA-256, size and file timestamp for raw inputs that are too large or too many to keep in git.

    python src/hash_inputs.py      # writes docs/input_sha256.txt

Covers the 16 VIDA footprint files, the DataMeet boundary files and the 30 NASA POWER JSONs. The timestamp is the file's
modification time on the machine that downloaded it (a proxy for the access date, not a fetch log).
"""
import hashlib
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = [
    ("VIDA building footprints (ODbL)", "data/raw/buildings/vida", "*.parquet"),
    ("DataMeet Census-2011 district boundaries (CC BY 4.0)", "data/raw/boundaries", "2011_Dist.*"),
    ("NASA POWER climatology API responses", "data/raw/nasa_power", "*.json"),
]
OUT = ROOT / "docs" / "input_sha256.txt"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    lines = [f"# SHA-256  bytes  file-modified (UTC)  path. Written by src/hash_inputs.py on "
             f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC.",
             "# Timestamps are file modification times on device A: a proxy for the download date, not a fetch log."]
    for title, folder, pattern in GROUPS:
        files = sorted((ROOT / folder).glob(pattern))
        if not files:
            raise SystemExit(f"no files for {folder}/{pattern}: run src/fetch_data.py first")
        lines += ["", f"## {title}: {len(files)} files"]
        for p in files:
            mtime = datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
            lines.append(f"{sha256(p)}  {p.stat().st_size:>11}  {mtime}  {p.relative_to(ROOT).as_posix()}")
            print(lines[-1][:24], p.name, flush=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
