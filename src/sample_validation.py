"""Draw the hand-check validation samples (seed 2026) and write the label templates in docs/validation/.

  python src/sample_validation.py roofs    # 50 roofs from the large-roof list -> docs/validation/roof_sample.csv
  python src/sample_validation.py farms    # 30 "open" patches from app/data/farm_patches.csv (copy)
                                           #   (saved as data/processed/farm_patches_for_sampling.csv; it never travels)
                                           #   -> docs/validation/farm_sample.csv
  python src/sample_validation.py check    # re-draw both and confirm the CSVs on disk are exactly that draw

Design (docs/TEAM_PLAN.md section 4):
- Roof population = model.big_roofs(data, model.Params(), hand_hidden=False), i.e. the large-roof list as the app shows
  it with default sidebar settings (roofs >= 500 m2 among the 300 largest per district, Google confidence >= 0.70 or a
  Microsoft footprint with no score, minus the greenhouse / farm-shed shape rule), but BEFORE the roofs hidden by hand in
  app/data/roof_exclusions.csv: a hand hide is itself an imagery check, and hiding a sampled roof later must not change
  the population. Patch population = rows with land_basis == "open".
- Simple random sample without replacement. Each population is first put in a fixed order (roofs: district, lat, lon,
  area; patches: patch_id), so the draw does not depend on how pandas breaks ties when sorting.
- numpy.random.RandomState(2026): NumPy's legacy generator, whose stream is frozen across NumPy versions (NEP 19),
  so anyone can reproduce the same rows later. Sample ids follow the draw order (R01 is the first roof drawn).
- A template that already holds labels is never overwritten.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from datetime import date

import numpy as np
import pandas as pd

from validation_common import (BIG_ROOFS_CSV, FARM_COLUMNS, FARM_CSV, FARM_FILLED, FARM_ID_COLUMNS, FARM_SOURCE,
                               N_PATCHES, N_ROOFS, ROOF_COLUMNS, ROOF_CSV, ROOF_FILLED, ROOF_ID_COLUMNS, ROOT,
                               SAMPLE_META, SEED, file_sha256, read_sample)

sys.path.insert(0, str(ROOT / "app"))
import model  # noqa: E402

# Columns device B's farm_patches.csv must have for sampling (TEAM_PLAN section 3).
FARM_SOURCE_NEEDS = ["patch_id", "district", "lat", "lon", "area_ha", "land_basis"]


def draw_indices(population_size: int, k: int, seed: int = SEED) -> np.ndarray:
    """Positions of k items drawn without replacement, in draw order."""
    if population_size < k:
        raise ValueError(f"population has {population_size} rows, fewer than the {k} to draw")
    return np.random.RandomState(seed).choice(population_size, size=k, replace=False)


def roof_population(data: dict | None = None) -> pd.DataFrame:
    """The large-roof list with default app settings (shape rule applied, hand hides not), in a fixed order."""
    data = model.load_data() if data is None else data
    roofs = model.big_roofs(data, model.Params(), hand_hidden=False)
    return roofs.sort_values(["district", "lat", "lon", "area_in_meters"], kind="mergesort").reset_index(drop=True)


def patch_population(path=FARM_SOURCE) -> pd.DataFrame:
    """Farm patches with land_basis == "open", ordered by patch_id."""
    p = pd.read_csv(path)
    missing = [c for c in FARM_SOURCE_NEEDS if c not in p.columns]
    if missing:
        raise ValueError(f"{path} lacks contract columns {missing} (docs/TEAM_PLAN.md section 3)")
    if not p["patch_id"].is_unique:
        raise ValueError(f"{path}: patch_id is not unique")
    p = p[p["land_basis"] == "open"]
    return p.sort_values("patch_id", kind="mergesort").reset_index(drop=True)


def patches_in_layer(sample: pd.DataFrame, layer: pd.DataFrame) -> list[str]:
    """sample_ids of sampled patches that are NOT in a farm layer ('open' basis). Matched by district, centroid (5 dp)
    and area within 0.01 ha, because patch_id is only stable within one build."""
    layer = layer[layer["land_basis"] == "open"]
    area = {(d, round(float(la), 5), round(float(lo), 5)): float(a)
            for d, la, lo, a in zip(layer["district"], layer["lat"], layer["lon"], layer["area_ha"])}
    missing = []
    for _, r in sample.iterrows():
        k = (r["district"], round(float(r["lat"]), 5), round(float(r["lon"]), 5))
        if k not in area or abs(area[k] - float(r["area_ha"])) > 0.01:
            missing.append(r["sample_id"])
    return missing


def _template(rows: pd.DataFrame, prefix: str, id_cols: list[str], all_cols: list[str]) -> pd.DataFrame:
    out = rows[id_cols[1:]].reset_index(drop=True).copy()
    out.insert(0, "sample_id", [f"{prefix}{i:02d}" for i in range(1, len(out) + 1)])
    for c in all_cols[len(id_cols):]:
        out[c] = ""
    return out[all_cols]


def roof_template(data: dict | None = None) -> pd.DataFrame:
    pop = roof_population(data)
    return _template(pop.iloc[draw_indices(len(pop), N_ROOFS)], "R", ROOF_ID_COLUMNS, ROOF_COLUMNS)


def farm_template(path=FARM_SOURCE) -> pd.DataFrame:
    pop = patch_population(path)
    return _template(pop.iloc[draw_indices(len(pop), N_PATCHES)], "F", FARM_ID_COLUMNS, FARM_COLUMNS)


NUMERIC_ID_COLUMNS = {"lat", "lon", "area_in_meters", "area_ha", "patch_id"}


def as_written(df: pd.DataFrame) -> pd.DataFrame:
    """The frame exactly as read back from the CSV that write_template() produces (all strings)."""
    return read_sample(io.StringIO(df.to_csv(index=False, lineterminator="\n")))


def matches_on_disk(template: pd.DataFrame, path, id_cols: list[str]) -> bool:
    """True if the CSV at path holds exactly this draw (same ids, same rows, same order).
    Numbers are compared as numbers, so a spreadsheet that saves 600.0 as 600 does not break the match."""
    if not path.exists():
        return False
    disk, mine = read_sample(path), as_written(template)
    if list(disk.columns[:len(id_cols)]) != id_cols or len(disk) != len(mine):
        return False
    for c in id_cols:
        if c in NUMERIC_ID_COLUMNS:
            a = pd.to_numeric(disk[c], errors="coerce").to_numpy(float)
            b = pd.to_numeric(mine[c], errors="coerce").to_numpy(float)
            if np.isnan(a).any() or not np.allclose(a, b, rtol=0, atol=1e-6):
                return False
        elif not disk[c].equals(mine[c]):
            return False
    return True


def write_template(template: pd.DataFrame, path, id_cols: list[str], filled_cols: list[str]) -> bool:
    """Write the template unless the file already holds this draw. Refuse to replace a file that has labels."""
    if matches_on_disk(template, path, id_cols):
        print(f"{path.relative_to(ROOT)} already holds this draw; nothing written.")
        return False
    if path.exists():
        disk = read_sample(path)
        touched = [c for c in filled_cols if c in disk.columns and (disk[c] != "").any()]
        if touched:
            sys.exit(f"{path.relative_to(ROOT)} holds labels ({', '.join(touched)}) but is not this seed-{SEED} draw. "
                     "The source data probably changed. Move the file away yourself before drawing again; "
                     "nothing was overwritten.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(template.to_csv(index=False, lineterminator="\n"), encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)} ({len(template)} rows)")
    return True


def _update_meta(section: str, info: dict) -> None:
    meta = json.loads(SAMPLE_META.read_text(encoding="utf-8")) if SAMPLE_META.exists() else {}
    meta["seed"] = SEED
    meta["generator"] = "numpy.random.RandomState(seed).choice(population_size, size=k, replace=False)"
    meta[section] = info
    SAMPLE_META.write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")


def cmd_roofs(_args) -> None:
    data = model.load_data()
    p = model.Params()
    pop = roof_population(data)
    if write_template(roof_template(data), ROOF_CSV, ROOF_ID_COLUMNS, ROOF_FILLED):
        _update_meta("roofs", {
            "n": N_ROOFS, "population_size": int(len(pop)),
            "population": "model.big_roofs(data, model.Params(), hand_hidden=False): app/data/big_roofs.csv rows with "
                          f"area_in_meters >= {p.big_roof_min_m2} and (confidence >= {p.min_confidence} or no confidence, "
                          f"i.e. Microsoft), minus outlines at most {p.shed_max_width_m:g} m wide and at least "
                          f"{p.shed_min_length_ratio:g} times longer than wide (greenhouse / farm-shed shape rule); "
                          "roofs hidden by hand are NOT removed",
            "order_before_draw": ["district", "lat", "lon", "area_in_meters"],
            "source": "app/data/big_roofs.csv", "source_sha256": file_sha256(BIG_ROOFS_CSV),
            "params": {"big_roof_min_m2": p.big_roof_min_m2, "min_confidence": p.min_confidence,
                       "shed_max_width_m": p.shed_max_width_m, "shed_min_length_ratio": p.shed_min_length_ratio},
            "drawn_on": date.today().isoformat(),
        })


def cmd_farms(_args) -> None:
    if not FARM_SOURCE.exists():
        sys.exit(f"{FARM_SOURCE.relative_to(ROOT)} not found. Copy app/data/farm_patches.csv there first.")
    pop = patch_population()
    if write_template(farm_template(), FARM_CSV, FARM_ID_COLUMNS, FARM_FILLED):
        _update_meta("farms", {
            "n": N_PATCHES, "population_size": int(len(pop)),
            "population": "app/data/farm_patches.csv rows with land_basis == 'open' (shipped build, 2026-12-04)",
            "order_before_draw": ["patch_id"],
            "source": "data/processed/farm_patches_for_sampling.csv (byte copy of app/data/farm_patches.csv)",
            "source_sha256": file_sha256(FARM_SOURCE),
            "drawn_on": date.today().isoformat(),
        })


def cmd_check(_args) -> None:
    ok = True
    good = matches_on_disk(roof_template(), ROOF_CSV, ROOF_ID_COLUMNS)
    print(f"roofs: {ROOF_CSV.relative_to(ROOT)} {'matches' if good else 'does NOT match'} the seed-{SEED} draw")
    ok &= good
    if FARM_SOURCE.exists():
        good = matches_on_disk(farm_template(), FARM_CSV, FARM_ID_COLUMNS)
        print(f"farms: {FARM_CSV.relative_to(ROOT)} {'matches' if good else 'does NOT match'} the seed-{SEED} draw")
        ok &= good
    else:
        print(f"farms: {FARM_SOURCE.relative_to(ROOT)} not present here, so the patch draw cannot be repeated")
    sys.exit(0 if ok else 1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("roofs").set_defaults(fn=cmd_roofs)
    sub.add_parser("farms").set_defaults(fn=cmd_farms)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
