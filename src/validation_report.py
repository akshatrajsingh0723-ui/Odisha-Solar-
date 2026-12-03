"""Summarise the hand-check labels into app/data/validation_summary.json, which the Methods tab shows.

  python src/validation_report.py
  python src/validation_report.py --checked-on 2026-12-07     # date to record for a layer whose labels changed

Per layer ("roofs", and "farms" once docs/validation/farm_sample.csv exists), following docs/TEAM_PLAN.md section 4:
  n             labelled rows: the target label (roofs: label_is_building, farms: label_open_land) is filled in
  n_yes         labelled rows whose target label is "yes"
  precision     n_yes / n. "unsure" counts as not correct, which is the conservative reading. null while n == 0
  wilson_95     Wilson score 95% interval for that precision, [low, high]. null while n == 0
  label_counts  count of every allowed value of every label column, over the labelled rows
  status        not_started / in_progress / complete. An in-progress result is an interim one.
  checked_on    the date this layer's labels were recorded: today (or --checked-on) when the layer's sample CSV changed,
                otherwise kept from the previous summary, so re-running the report (for example after an OSM refresh)
                does not re-date old labels. null while n == 0
Roofs also get `panels_on_unmapped_roofs`: of the sampled roofs that are real buildings and have NO solar mapped in
OpenStreetMap (the app's known_solar_osm flag, default settings), how many show panels on imagery. Panels installed after
the imagery date cannot show, and "unclear" counts as no, so the true share is probably higher; a checker who mistakes a
water tank or dark sheet for panels could move it either way. The interval covers sampling error only.
The summary holds nothing computed from device B's files, so it stays valid when B's layer is integrated. Whether the
farm sample is still in the shipped layer is checked by tests/test_validation.py on the integrated app.

Rules for the labels (the report stops with a list of problems otherwise):
- the file is in sample_id order (not sorted or filtered), and every label column uses an allowed value;
- imagery, imagery_date and checker are filled in for every labelled row;
- imagery_date is a real, past date written YYYY, YYYY-MM or YYYY-MM-DD, or "unknown";
- imagery must be top-down. An imagery value naming Street View, a photo sphere, Mapillary or KartaView is rejected
  (the report cannot check which view was really used);
- rows are labelled in sample_id order with no gaps. The ids follow the random draw, so the first k rows are themselves a
  random sample and an unfinished file still gives a fair interim result.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import date, datetime

import pandas as pd

from validation_common import (FARM_CSV, FARM_LABELS, FARM_TARGET, ROOF_CSV, ROOF_LABELS, ROOF_TARGET, ROOT,
                               SAMPLE_META, SEED, SUMMARY_JSON, file_sha256, read_sample)

Z95 = 1.959963984540054          # two-sided 95% normal quantile
DATE_RE = re.compile(r"^(\d{4}(-\d{2}(-\d{2})?)?|unknown)$")
GROUND_LEVEL_RE = re.compile(r"street\s*-?\s*view|photo\s*sphere|mapillary|kartaview", re.I)


def wilson(k: int, n: int, z: float = Z95) -> tuple[float | None, float | None]:
    """Wilson score interval for a binomial proportion k/n (Wilson 1927). Well-behaved at k = 0 and k = n,
    unlike the normal ('Wald') interval, which matters for samples of 30-50."""
    if n <= 0:
        return None, None
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def imagery_date_ok(s: str, today: date | None = None) -> bool:
    """YYYY, YYYY-MM or YYYY-MM-DD that exists and is not in the future, or 'unknown'."""
    if not DATE_RE.match(s):
        return False
    if s == "unknown":
        return True
    try:
        d = datetime.strptime(s, {4: "%Y", 7: "%Y-%m", 10: "%Y-%m-%d"}[len(s)]).date()
    except ValueError:                       # 2024-13, 2024-02-31, 2024-31-03 (day and month swapped)
        return False
    return d <= (today or date.today())


def check_rows(df: pd.DataFrame, labels: dict, target: str, name: str) -> list[str]:
    """Problems in the labelled rows of one sample CSV (empty list if none)."""
    problems = []
    for col in list(labels) + ["imagery", "imagery_date", "checker"]:
        if col not in df.columns:
            problems.append(f"{name}: column {col} is missing")
    if problems:
        return problems
    ids = df["sample_id"].tolist()
    if ids != sorted(ids) or len(set(ids)) != len(ids):
        return [f"{name}: rows are not in sample_id order (was the file sorted or filtered?). Sort it back by sample_id, "
                "then label from the first unlabelled row down"]
    first_gap = None
    for _, r in df.iterrows():
        sid = r["sample_id"]
        for col, allowed in labels.items():
            if r[col] and r[col] not in allowed:
                problems.append(f"{name} {sid}: {col} = {r[col]!r}; allowed: {', '.join(allowed)}")
        if not r[target]:
            if any(r[c] for c in labels):
                problems.append(f"{name} {sid}: other labels are filled but {target} is empty")
            first_gap = first_gap or sid
            continue
        if first_gap:
            problems.append(f"{name} {sid}: labelled although {first_gap} is not. Label in sample_id order and write "
                            "'unsure' / 'unclear' for a doubtful row instead of skipping it")
        for col in labels:
            if not r[col]:
                problems.append(f"{name} {sid}: {target} is filled but {col} is empty")
        for col in ("imagery", "imagery_date", "checker"):
            if not r[col]:
                problems.append(f"{name} {sid}: {col} is empty (record it for every labelled row)")
        if r["imagery_date"] and not imagery_date_ok(r["imagery_date"]):
            problems.append(f"{name} {sid}: imagery_date {r['imagery_date']!r} is not a real past date written YYYY, "
                            "YYYY-MM or YYYY-MM-DD (year first), or unknown")
        if GROUND_LEVEL_RE.search(r["imagery"]):
            problems.append(f"{name} {sid}: imagery {r['imagery']!r} names a ground-level source (Street View, photo "
                            "sphere, Mapillary or KartaView); label from top-down satellite or aerial imagery only")
    return problems


def summarise_layer(df: pd.DataFrame, labels: dict, target: str) -> dict:
    """n, n_yes, precision, Wilson interval and label counts over the labelled rows of one sample."""
    lab = df[df[target] != ""]
    n, n_yes = int(len(lab)), int((lab[target] == "yes").sum())
    lo, hi = wilson(n_yes, n)
    dates = sorted(d for d in lab["imagery_date"] if d and d != "unknown")
    return {
        "status": "not_started" if n == 0 else ("complete" if n == len(df) else "in_progress"),
        "n_drawn": int(len(df)),
        "n": n,
        "n_yes": n_yes,
        "precision": n_yes / n if n else None,
        "wilson_95": [lo, hi],
        "label_counts": {col: {v: int((lab[col] == v).sum()) for v in allowed} for col, allowed in labels.items()},
        "imagery_sources": {k: int(v) for k, v in lab["imagery"].value_counts().sort_index().items()},
        "imagery_dates": [dates[0], dates[-1]] if dates else None,
        "imagery_date_unknown": int((lab["imagery_date"] == "unknown").sum()),
        "checkers": int(lab["checker"].nunique()),
    }


def roof_osm_check(sample: pd.DataFrame, population: pd.DataFrame) -> dict:
    """How often a sampled real building with no OSM solar nearby shows panels on imagery."""
    key = ["district", "lat", "lon", "area_in_meters"]
    s = sample.copy()
    for c in ["lat", "lon", "area_in_meters"]:
        s[c] = s[c].astype(float)
    m = s.merge(population[key + ["known_solar_osm"]], on=key, how="left", validate="one_to_one")
    if m["known_solar_osm"].isna().any():
        bad = m.loc[m["known_solar_osm"].isna(), "sample_id"].tolist()
        raise ValueError(f"sample rows {bad} are not in the current large-roof list: app/data/big_roofs.csv changed "
                         "since the draw (see docs/validation/sample_meta.json)")
    lab = m[(m[ROOF_TARGET] == "yes")]
    unmapped = lab[~lab["known_solar_osm"].astype(bool)]
    n, k = int(len(unmapped)), int((unmapped["label_panels_visible"] == "yes").sum())
    lo, hi = wilson(k, n)
    mapped = lab[lab["known_solar_osm"].astype(bool)]
    return {
        "definition": "sampled roofs labelled as real buildings with known_solar_osm == False (default settings); "
                      "share with label_panels_visible == 'yes' ('unclear' counts as no)",
        "n": n, "n_yes": k, "n_unclear": int((unmapped["label_panels_visible"] == "unclear").sum()),
        "share": k / n if n else None, "wilson_95": [lo, hi],
        "mapped_buildings_in_sample": int(len(mapped)),
        "mapped_with_panels_visible": int((mapped["label_panels_visible"] == "yes").sum()),
        "population_flagged_known_solar": int(population["known_solar_osm"].sum()),
        "population_size": int(len(population)),
    }


def build_summary(checked_on: str | None = None, previous: dict | None = None) -> dict:
    """Everything that goes into validation_summary.json, computed from the sample CSVs on disk.
    `previous` is the summary already on disk: a layer whose sample CSV is unchanged keeps its checked_on date."""
    import sample_validation  # loads the app model; only needed for the OSM cross-check

    sample_meta = json.loads(SAMPLE_META.read_text(encoding="utf-8")) if SAMPLE_META.exists() else {}
    new_date = checked_on or date.today().isoformat()

    def layer_date(name: str, n: int, sha: str) -> str | None:
        if not n:
            return None
        old = (previous or {}).get(name)
        if isinstance(old, dict) and old.get("sample_sha256") == sha and old.get("checked_on"):
            return old["checked_on"]
        return new_date

    out = {"seed": SEED, "method": "Simple random samples drawn with src/sample_validation.py; labels made by "
                                   "looking at imagery (no imagery copied). precision = n_yes / n; 'unsure' counts as "
                                   "not correct. Interval: Wilson score, 95%."}
    problems = []
    roofs = read_sample(ROOF_CSV)
    problems += check_rows(roofs, ROOF_LABELS, ROOF_TARGET, "roof_sample.csv")
    farms = read_sample(FARM_CSV) if FARM_CSV.exists() else None
    if farms is not None:
        problems += check_rows(farms, FARM_LABELS, FARM_TARGET, "farm_sample.csv")
    if problems:
        raise ValueError("Fix these label problems first:\n  " + "\n  ".join(problems))

    r = summarise_layer(roofs, ROOF_LABELS, ROOF_TARGET)
    sha = file_sha256(ROOF_CSV)
    out["roofs"] = {
        "layer": "Large-roof list (Rooftop sites tab), default settings",
        "question": "Is the listed outline a real building?",
        **r,
        "checked_on": layer_date("roofs", r["n"], sha),
        "population_size": sample_meta.get("roofs", {}).get("population_size"),
        "sample_file": "docs/validation/roof_sample.csv",
        "sample_sha256": sha,
        "panels_on_unmapped_roofs": roof_osm_check(roofs, sample_validation.roof_population()),
    }
    if farms is not None:
        f = summarise_layer(farms, FARM_LABELS, FARM_TARGET)
        sha = file_sha256(FARM_CSV)
        out["farms"] = {
            "layer": "Solar farm screening patches, land_basis 'open' (interim build of the farm layer)",
            "question": "Is the patch truly open land?",
            **f,
            "checked_on": layer_date("farms", f["n"], sha),
            "population_size": sample_meta.get("farms", {}).get("population_size"),
            "source_sha256": sample_meta.get("farms", {}).get("source_sha256"),
            "sample_file": "docs/validation/farm_sample.csv",
            "sample_sha256": sha,
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--checked-on", help="date to record for a layer whose labels changed, YYYY-MM-DD (default: today)")
    args = ap.parse_args()
    if args.checked_on:
        try:
            ok = (re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.checked_on)
                  and date.fromisoformat(args.checked_on) <= date.today())
        except ValueError:
            ok = False
        if not ok:
            sys.exit("--checked-on must be a real date, YYYY-MM-DD, not in the future")
    previous = None
    if SUMMARY_JSON.exists():
        try:
            previous = json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))
        except ValueError:
            previous = None
    try:
        summary = build_summary(args.checked_on, previous)
    except ValueError as e:
        sys.exit(str(e))
    SUMMARY_JSON.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {SUMMARY_JSON.relative_to(ROOT)}")
    for layer in ("roofs", "farms"):
        if layer in summary:
            s = summary[layer]
            if s["n"]:
                tag = "" if s["status"] == "complete" else " INTERIM"
                print(f"  {layer}{tag}: {s['n_yes']}/{s['n']} yes, precision {s['precision']:.0%} "
                      f"(Wilson 95% {s['wilson_95'][0]:.0%}-{s['wilson_95'][1]:.0%}); {s['n_drawn'] - s['n']} unlabelled")
            else:
                print(f"  {layer}: no labelled rows yet ({s['n_drawn']} drawn)")
    o = summary["roofs"]["panels_on_unmapped_roofs"]
    if o["n"]:
        print(f"  roofs with no OSM solar but panels visible: {o['n_yes']}/{o['n']} ({o['share']:.0%})")


if __name__ == "__main__":
    main()
