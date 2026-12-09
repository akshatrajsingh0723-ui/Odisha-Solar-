"""Every number in the pitch, computed from the app's own data and model with the default sidebar settings.

  python pitch/pitch_numbers.py
    reads  pitch/slides_template.md (text with {{key}} placeholders)
    writes pitch/slides.md      the slides with the numbers filled in (do not edit by hand; edit the template)
           pitch/NUMBERS.md     where each number comes from
           pitch/numbers.json   the same, machine-readable

It stops if the template uses an unknown or malformed placeholder, or if it contains a digit that does not come from a
placeholder (apart from the few names listed in LITERAL_OK). So no number can be typed into the pitch by hand.
Run it again on the integrated app (fresh base from device A, with device B's farm layer) before the final pitch.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "src"))
import model  # noqa: E402
from validation_report import wilson  # noqa: E402

PITCH = ROOT / "pitch"
TEMPLATE, SLIDES, NUMBERS_MD, NUMBERS_JSON = (PITCH / "slides_template.md", PITCH / "slides.md",
                                              PITCH / "NUMBERS.md", PITCH / "numbers.json")
PLACEHOLDER = re.compile(r"\{\{\s*([a-z0-9_]+)\s*\}\}")
# Digits allowed in the template text because they are names, not figures.
LITERAL_OK = [r"Innovathon 2027", r"Census[- ]2011", r"[Tt]op[- ]10\b", r"USQ 1698", r"CC BY 4\.0", r"ODbL v1\.0",
              r"SHA-256", r"\(2019 text\)", r"creativecommons\.org/licenses/by/4\.0/?"]
# Files whose content feeds the numbers (device C's own app files, such as the Methods tab, do not).
NUMBER_INPUTS = re.compile(r"^app/(model\.py|farms\.py|data/(?!DATA-LICENCES\.md$|validation_summary\.json$).+)$")


def indian(n: float) -> str:
    """Whole number with Indian digit grouping: 308404 -> 3,08,404."""
    s = str(int(round(n)))
    sign, s = ("-", s[1:]) if s.startswith("-") else ("", s)
    if len(s) <= 3:
        return sign + s
    head, tail, parts = s[:-3], s[-3:], []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return sign + ",".join(([head] if head else []) + parts + [tail])


def lakh(n: float) -> str:
    return f"{n / 1e5:.2f} lakh"


def crore(n: float) -> str:
    return f"{n / 1e7:.2f} crore"


def day(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d %b %Y").lstrip("0")


def norm_sha(path: Path) -> str:
    """Same rule as tools/team_handoff.py: CRLF and LF count as the same content in text files."""
    data = path.read_bytes()
    if b"\0" not in data[:8192]:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def build_label() -> tuple[str, list[str]]:
    """Which app build the numbers come from: git commit if this is device A's repository, else the base id plus a note of
    any model/data file that differs from the base manifest."""
    manifest = json.loads((ROOT / "docs/team_base_manifest.json").read_text(encoding="utf-8"))
    base, files = manifest["base_id"], manifest["files"]
    on_disk = set()
    for dirpath, dirnames, filenames in os.walk(ROOT / "app"):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        on_disk |= {Path(dirpath, f).relative_to(ROOT).as_posix() for f in filenames}
    paths = sorted(p for p in on_disk | set(files) if NUMBER_INPUTS.match(p))
    changed = [p for p in paths if p not in files or p not in on_disk or norm_sha(ROOT / p) != files[p]]
    head, dirty = "", []
    try:
        def git(*a):
            return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        if Path(git("rev-parse", "--show-toplevel").strip()).resolve() == ROOT.resolve():   # never a parent repo's commit
            head = git("rev-parse", "--short", "HEAD").strip()
            status = git("status", "--porcelain", "--untracked-files=all", "--", "app")
            dirty = sorted({p for p in (ln[3:].split(" -> ")[-1].strip('"') for ln in status.splitlines())
                            if NUMBER_INPUTS.match(p)})
    except (OSError, subprocess.CalledProcessError):
        head = ""
    if head:
        return (f"commit {head} (base {base})" if not dirty
                else f"commit {head} + {len(dirty)} uncommitted model/data file(s) (base {base})"), dirty
    return (f"base {base}" if not changed else f"base {base} + {len(changed)} changed model/data file(s)"), changed


class Registry:
    def __init__(self):
        self.items: dict[str, dict] = {}

    def add(self, key: str, shown: str, value, source: str, how: str) -> None:
        if key in self.items:
            raise KeyError(f"duplicate key {key}")
        self.items[key] = {"shown": shown, "value": value, "source": source, "how": how}


def build() -> Registry:
    R = Registry()
    data = model.load_data()
    p = model.Params()
    df, s = model.compute(data, p)
    recon = model.reconciliation(data)
    meta = data["meta"]
    t, o = meta["tracker"], meta["official_state"]
    COMPUTE = "app/model.py compute() with default Params (the app's default sidebar)"
    if p.adoption_basis != "tracker":
        raise SystemExit("the slides are worded for the tracker basis (dates, 'third-party tracker'); "
                         f"reword the template before using adoption_basis={p.adoption_basis!r}")
    basis = "third-party tracker"
    if round(s["installs"]) != t["installs"]:
        raise SystemExit(f"installs {s['installs']} != meta.json tracker.installs {t['installs']}")
    sizing = f"roof area x usable share {p.usable_fraction:.2f} / {p.m2_per_kwp:g} m2 per kWp"

    label, changed = build_label()
    R.add("numbers_date", day(date.today().isoformat()), date.today().isoformat(), "pitch/pitch_numbers.py", "date this file was generated")
    R.add("base_id", label, {"changed_or_uncommitted_model_or_data_files": changed}, "docs/team_base_manifest.json + hash "
          "check of app/model.py and app/data (git HEAD and uncommitted changes where this is a git checkout)",
          "the app build the numbers come from")
    R.add("adoption_basis", p.adoption_basis, p.adoption_basis, "app/model.py Params.adoption_basis", "adoption data basis")
    # ---- adoption
    R.add("installs_lakh", lakh(s["installs"]), s["installs"], f"{COMPUTE}; app/data/adoption.csv ({basis})",
          "sum of district installs; equals meta.json tracker.installs")
    R.add("tracker_as_on", day(t["as_on"]), t["as_on"], "app/data/meta.json tracker.as_on", "tracker snapshot date")
    R.add("installed_mw", f"{s['installed_mw']:,.1f} MW", s["installed_mw"], COMPUTE, "sum of district capacity_mw")
    R.add("pending_lakh", lakh(s["pending"]), s["pending"], COMPUTE, "sum over districts of max(applications - installs, 0)")
    daily = data["daily"].sort_values("date").tail(7)
    gap = daily["applications"] - daily["installs"]
    R.add("pending_range_7d", f"{gap.min() / 1e5:.2f}-{gap.max() / 1e5:.2f} lakh over the last {len(daily)} daily readings",
          [int(gap.min()), int(gap.max())], "app/data/tracker_daily.csv (third-party tracker)",
          "min and max of applications - installs over the last readings, state level")
    R.add("potential_gw", f"{s['potential_mw'] / 1000:,.1f} GW", s["potential_mw"], COMPUTE, f"candidate {sizing}, summed (upper bound)")
    R.add("penetration_pct", f"{s['penetration_pct']:.1f}%", s["penetration_pct"], COMPUTE, "installed MW / potential MW")
    under = df.nsmallest(4, "adoption_gap_pct")
    R.add("most_under_districts", ", ".join(under["district"]), under["district"].tolist(), COMPUTE,
          "the 4 districts with the most negative adoption_gap_pct")
    R.add("most_under_range", f"{-under['adoption_gap_pct'].max():.0f}-{-under['adoption_gap_pct'].min():.0f}%",
          under["adoption_gap_pct"].round(1).tolist(), COMPUTE, "range of -adoption_gap_pct over those 4 districts")
    factor = under["expected_installs"] / under["installs"]
    R.add("most_under_factor", f"{factor.min():.1f}-{factor.max():.1f}×", factor.round(2).tolist(), COMPUTE,
          "expected_installs / installs for those 4 districts")
    conv = df.nsmallest(2, "conversion_pct")
    R.add("lowest_conversion", " and ".join(f"{d} ({c:.0f}%)" for d, c in zip(conv["district"], conv["conversion_pct"])),
          conv[["district", "conversion_pct"]].round(1).values.tolist(), COMPUTE, "2 lowest installs / applications")
    # ---- data and trust
    R.add("footprints_crore", crore(meta["buildings"]["buildings_in_odisha"]), meta["buildings"]["buildings_in_odisha"],
          "app/data/meta.json buildings.buildings_in_odisha (= sum of building_bins.csv, tested)", "footprints inside the 30 districts")
    R.add("n_districts", str(len(df)), len(df), COMPUTE, "districts in the model")
    R.add("official_installs", indian(o["installs"]), o["installs"], "app/data/meta.json official_state (Lok Sabha USQ 1698 annexure, hashed)",
          "official Odisha installations")
    R.add("official_as_on", day(o["as_on"]), o["as_on"], "app/data/meta.json official_state.as_on", "official figure date")
    R.add("implied_rate", f"{recon['implied_rate_per_day']:,.0f}", recon["implied_rate_per_day"], "app/model.py reconciliation()",
          "(tracker first reading - official count) / days between")
    R.add("tracker_rate", f"{recon['tracker_rate_per_day']:,.0f}", recon["tracker_rate_per_day"], "app/model.py reconciliation()",
          "tracker's own installs per day, first to last reading")
    R.add("rate_ratio", f"{recon['rate_ratio']:.2f}", recon["rate_ratio"], "app/model.py reconciliation()", "implied / observed rate")
    osm = meta["osm_solar"]
    R.add("osm_features", indian(osm["features"]), osm["features"], "app/data/meta.json osm_solar.features (snapshot hashed in DATA.md)",
          "OpenStreetMap solar features in Odisha")
    R.add("osm_as_on", day(osm["as_on"]), osm["as_on"], "app/data/meta.json osm_solar.as_on", "OSM snapshot date")
    gens = data["osm_solar"][data["osm_solar"]["power"] == "generator"]
    top_d = gens["district"].value_counts()
    R.add("osm_top_district_generators", f"{top_d.iloc[0]} of {len(gens)}", [int(top_d.iloc[0]), len(gens)],
          "app/data/osm_solar.csv", f"generators in the district with the most ({top_d.index[0]})")
    R.add("osm_top_district", top_d.index[0], top_d.index[0], "app/data/osm_solar.csv", "district with the most mapped generators")
    # ---- district priority
    top10 = df.nsmallest(10, "priority_rank")["district"].tolist()
    R.add("top10", ", ".join(top10), top10, COMPUTE, "priority_rank 1-10")
    R.add("top10_overlap", str(s["top10_overlap_with_naive"]), s["top10_overlap_with_naive"], COMPUTE,
          "districts in both our top 10 and the 10 with most candidate roofs")
    R.add("spearman_size", f"{s['spearman_score_vs_buildings']:.2f}", s["spearman_score_vs_buildings"], COMPUTE,
          "rank correlation of priority score with candidate roofs")
    R.add("fit_r2", f"{s['fit']['r2']:.2f}", s["fit"]["r2"], COMPUTE, "R² of the log-log installs vs candidate roofs fit")
    loo = s["fit"]["loo_median_abs_pct_error"]
    R.add("loo_error", f"{loo:.0f}%", loo, COMPUTE, "leave-one-out median absolute error of that fit, expm1(|log residual|)")
    R.add("loo_factor", f"{1 + loo / 100:.2f}×", 1 + loo / 100, COMPUTE, "the same error as a factor either way: 1 + loo_error")
    # ---- rooftop site finder
    cells = model.rooftop_cells(data, p)
    g = model._grid_filter(data["grid"], p)
    gm = meta["rooftop_grid"]
    ROOF = "app/model.py rooftop_cells() with default Params; app/data/rooftop_grid.parquet"
    R.add("candidates_lakh", lakh(cells["candidates"].sum()), int(cells["candidates"].sum()), ROOF, "candidate roofs (equals the district model)")
    R.add("grid_cells", indian(cells["cell_id"].nunique()), int(cells["cell_id"].nunique()), ROOF, "distinct grid cells with a candidate roof")
    R.add("grid_deg", f"{gm['grid_deg']}", gm["grid_deg"], "app/data/meta.json rooftop_grid.grid_deg", "grid cell size in degrees")
    R.add("grid_km", f"about {gm['grid_deg'] * model.M_PER_DEG_LAT / 1000:.1f} km", gm["grid_deg"], "app/data/meta.json rooftop_grid.grid_deg",
          "cell size north-south")
    R.add("home_max", indian(p.home_max_m2), p.home_max_m2, "app/model.py Params.home_max_m2", "home-size threshold (m²)")
    R.add("home_share", f"{cells['home_roofs'].sum() / cells['candidates'].sum() * 100:.1f}%",
          float(cells["home_roofs"].sum() / cells["candidates"].sum()), ROOF, "home-size roofs / candidate roofs")
    R.add("home_area_share", f"{g.loc[g['home'], 'area_m2'].sum() / g['area_m2'].sum() * 100:.1f}%",
          float(g.loc[g["home"], "area_m2"].sum() / g["area_m2"].sum()), ROOF, "home-size roof area / candidate roof area")
    roofs = model.big_roofs(data, p)
    BIG = "app/model.py big_roofs() with default Params; app/data/big_roofs.csv"
    R.add("big_min", indian(p.big_roof_min_m2), p.big_roof_min_m2, "app/model.py Params.big_roof_min_m2", "large-roof threshold (m²)")
    R.add("big_top_n", indian(gm["top_n"]), gm["top_n"], "app/data/meta.json rooftop_grid.top_n (src/process_rooftop_grid.py)",
          "the pipeline keeps only this many largest roofs per district")
    raw_n = data["big_roofs"].groupby("district").size()
    R.add("districts_at_cap", f"{int((raw_n >= gm['top_n']).sum())} of {len(df)}", int((raw_n >= gm["top_n"]).sum()),
          "app/data/big_roofs.csv", "districts whose kept list reaches the cap")
    R.add("big_roofs_listed", indian(len(roofs)), len(roofs), BIG,
          "roofs on the capped large-roof list that pass the default size and confidence filters and the greenhouse / "
          "farm-shed shape rule, minus roofs hidden by hand, all districts")
    rem = model.big_roof_removals(data, p)
    R.add("big_roofs_long_sheds", indian(rem["long_shed"]), rem["long_shed"], "app/model.py big_roof_removals() with default Params",
          f"outlines left off as likely greenhouses / farm sheds: at most {p.shed_max_width_m:g} m wide and at least "
          f"{p.shed_min_length_ratio:g} x longer than wide (a shape rule of thumb, not validated), of {rem['before']:,}")
    R.add("big_roofs_hidden_by_hand", indian(rem["hidden_by_hand"]), rem["hidden_by_hand"], "app/data/roof_exclusions.csv",
          "further listed roofs hidden by a person after checking them on satellite imagery")
    R.add("big_roofs_mwp", f"{roofs['system_kwp'].sum() / 1000:,.0f} MWp", float(roofs["system_kwp"].sum()), BIG,
          f"sum of system_kwp ({sizing}) over the listed roofs")
    if model.AREA_BIN_LOW.get(">=500") != p.big_roof_min_m2:
        raise SystemExit("big_roof_min_m2 no longer matches the >=500 bin of building_bins.csv; update big_roofs_all")
    b = data["bins"]
    conf_low = b["conf_bin"].map(model.CONF_BIN_LOW)
    big_all = b[(b["area_bin"] == ">=500") & (conf_low.isna() | (conf_low >= p.min_confidence - 1e-9))]
    R.add("big_roofs_all", indian(big_all["count"].sum()), int(big_all["count"].sum()),
          "app/data/building_bins.csv (same filter as model.candidate_buildings)", "all candidate roofs >= 500 m² in Odisha")
    R.add("big_roofs_all_mwp", f"{big_all['area_m2'].sum() * p.usable_fraction / p.m2_per_kwp / 1000:,.0f} MWp",
          float(big_all["area_m2"].sum() * p.usable_fraction / p.m2_per_kwp / 1000), "app/data/building_bins.csv",
          f"{sizing} over all candidate roofs >= 500 m² (upper bound)")
    R.add("big_roofs_flagged", indian(roofs["known_solar_osm"].sum()), int(roofs["known_solar_osm"].sum()), BIG,
          f"listed roofs with OSM solar within {p.osm_match_m:.0f} m (known_solar_osm)")
    R.add("osm_match_m", f"{p.osm_match_m:.0f} m", p.osm_match_m, "app/model.py Params.osm_match_m", "OSM match distance")
    # ---- validation
    _validation(R)
    # ---- farm layer (device B), only when it is in the app
    _farms(R, data, p)
    return R


def _validation(R: Registry) -> None:
    from validation_common import N_PATCHES, N_ROOFS, SEED, SUMMARY_JSON
    SRC = "app/data/validation_summary.json (src/validation_report.py, from docs/validation/*.csv)"
    v = json.loads(SUMMARY_JSON.read_text(encoding="utf-8")) if SUMMARY_JSON.exists() else {}
    R.add("seed", str(SEED), SEED, "src/validation_common.py SEED", "random seed of the samples")
    R.add("ci_level", "95%", 0.95, "src/validation_report.py Z95", "confidence level of the Wilson intervals")

    def ci(x):
        return f"{x[0] * 100:.0f}-{x[1] * 100:.0f}%"

    def interim(layer: dict, noun: str) -> str:
        return "" if layer.get("status") == "complete" else f" (interim: {layer['n']} of {layer.get('n_drawn')} {noun} labelled so far)"

    def state(layer: dict) -> str:
        return "not started yet" if layer.get("status") == "not_started" else "in progress"

    r, f = v.get("roofs", {}), v.get("farms", {})
    o = r.get("panels_on_unmapped_roofs", {})
    # what the sample is and how far labelling has got
    if r.get("n"):
        roofs_txt = (f"{r['n']} large roofs checked by eye on imagery" if r.get("status") == "complete"
                     else f"{r['n']} of {r.get('n_drawn')} large roofs checked by eye on imagery so far")
    else:
        pop = r.get("population_size")
        roofs_txt = (f"{r.get('n_drawn', N_ROOFS)} large roofs drawn at random from {indian(pop) if pop else 'the list'}, "
                     f"hand-labelling on imagery {state(r)}")
    if f.get("n"):
        farms_txt = f"{f['n']} of {f.get('n_drawn')} open-land patches checked"
    elif f:
        farms_txt = f"{f.get('n_drawn', N_PATCHES)} open-land patches drawn, labelling {state(f)}"
    else:
        farms_txt = f"a sample of {N_PATCHES} open-land patches will be drawn from the farm layer"
    R.add("val_samples", f"{roofs_txt}; {farms_txt}", {"roofs_n": r.get("n"), "farms_n": f.get("n")}, SRC, "sample sizes and labelling status")
    if r.get("n"):
        shown = (f"{r['n_yes']} of {r['n']} sampled roofs are real buildings: precision {r['precision'] * 100:.0f}% "
                 f"(95% interval {ci(r['wilson_95'])}){interim(r, 'roofs')}")
    else:
        shown = f"result pending (labelling {state(r)})"
    R.add("val_roofs", shown, {k: r.get(k) for k in ("status", "n", "n_yes", "precision", "wilson_95", "checked_on")}, SRC,
          "roofs layer: n_yes / n with Wilson 95% interval ('unsure' counts as not a building)")
    if o.get("n"):
        shown = (f"{o['n_yes']} of {o['n']} sampled real buildings with no OSM solar show panels on imagery "
                 f"({o['share'] * 100:.0f}%, 95% interval {ci(o['wilson_95'])}){interim(r, 'roofs')}")
    else:
        shown = "pending (needs the roof labels)"
    R.add("val_osm", shown, {k: o.get(k) for k in ("n", "n_yes", "share", "wilson_95")}, SRC,
          "roofs labelled real buildings with known_solar_osm False: share with panels visible")
    if f.get("n"):
        shown = (f"{f['n_yes']} of {f['n']} sampled patches are open land: precision {f['precision'] * 100:.0f}% "
                 f"(95% interval {ci(f['wilson_95'])}){interim(f, 'patches')}")
    else:
        shown = "result pending"
    R.add("val_farms", shown, {k: f.get(k) for k in ("status", "n", "n_yes", "precision", "wilson_95", "checked_on")}, SRC,
          "farm layer ('open' basis): n_yes / n with Wilson 95% interval")
    shown_cis = [x["wilson_95"] for x in (r, o, f) if x.get("n") and x.get("wilson_95") and x["wilson_95"][0] is not None]
    if shown_cis:
        hw = max((hi - lo) / 2 for lo, hi in shown_cis)
        txt = f"the widest interval shown is ±{hw * 100:.0f} percentage points"
    else:
        lo, hi = wilson(N_ROOFS // 2, N_ROOFS)
        hw = (hi - lo) / 2
        txt = f"with {N_ROOFS} roofs an interval can be as wide as ±{hw * 100:.0f} percentage points"
    R.add("halfwidth_txt", txt, hw, "src/validation_report.py wilson()", "widest half-width of the intervals shown, "
          "or the worst case for the roof sample (at 50% precision) before any are shown")


def _farms(R: Registry, data: dict, p) -> None:
    """Farm numbers from device B's module, used exactly as the app uses it. Only a missing module means 'pending';
    any other error stops the script, so the final pitch cannot silently ship without farm numbers."""
    try:
        import farms  # app/farms.py (device B)
    except ModuleNotFoundError as e:
        if e.name != "farms":
            raise
        R.add("farm_summary", "Numbers come from the solar farm layer once it is integrated into the app.", None,
              "not available here (app/farms.py absent)", "patches, hectares and MW passing the default farm screen")
        return
    fp = farms.FarmParams()
    res = farms.screen(farms.load_farm_data()["patches"], fp, data["solar"], p.performance_ratio)
    res = res[0] if isinstance(res, tuple) else res
    basis = getattr(fp, "land_basis", None)
    crop_cap = getattr(fp, "max_crop_share_pct", None)
    where = {"open": "open land (shrub, grass, bare)" + (f" with at most {crop_cap:g} % cropland" if crop_cap is not None else ""),
             "open+crop": "open land plus cropland (cropland: agrivoltaic, stilt, only)"}.get(basis)
    if where is None:
        raise SystemExit(f"unexpected FarmParams.land_basis {basis!r}: label it before quoting farm numbers")
    shown = (f"With the default sidebar settings, {indian(len(res))} candidate patches of {where} pass the screen: "
             f"{indian(res['area_ha'].sum())} ha, about {res['capacity_mw'].sum():,.0f} MW at "
             f"{fp.ha_per_mw} ha per MW (an assumption slider).")
    R.add("farm_summary", shown, {"land_basis": basis, "patches": int(len(res)), "area_ha": float(res["area_ha"].sum()),
                                  "capacity_mw": float(res["capacity_mw"].sum())},
          f"app/farms.py screen() with default FarmParams (land_basis {basis}); app/data/farm_patches.csv",
          "patches, hectares and MW passing the default farm screen")


def read_template() -> str:
    return TEMPLATE.read_text(encoding="utf-8-sig")


def render(R: Registry) -> str:
    text = read_template()
    unknown = sorted({k for k in PLACEHOLDER.findall(text) if k not in R.items})
    if unknown:
        sys.exit(f"unknown placeholder(s) in {TEMPLATE.name}: {', '.join(unknown)}")
    bare = PLACEHOLDER.sub("", text)
    braces = [(i + 1, line.strip()) for i, line in enumerate(bare.splitlines()) if "{" in line or "}" in line]
    if braces:
        sys.exit("malformed placeholder(s) in the template (keys are {{lower_case_digits_underscores}}):\n"
                 + "\n".join(f"  line {n}: {l}" for n, l in braces))
    for pat in LITERAL_OK:
        bare = re.sub(pat, "", bare)
    stray = [(i + 1, line.strip()) for i, line in enumerate(bare.splitlines()) if re.search(r"[0-9]", line)]
    if stray:
        sys.exit("digits typed into the template (use a {{placeholder}} so the number comes from the app):\n"
                 + "\n".join(f"  line {n}: {l}" for n, l in stray))
    return PLACEHOLDER.sub(lambda m: R.items[m.group(1)]["shown"], text)


def write(R: Registry, slides: str) -> None:
    note = "<!-- GENERATED by pitch/pitch_numbers.py from pitch/slides_template.md. Edit the template, not this file. -->\n"
    # Marp needs its front matter (between the first two '---' lines) at the very top, so the note goes after it.
    m = re.match(r"(---\n.*?\n---\n)", slides, flags=re.S)
    SLIDES.write_text(slides[:m.end()] + note + slides[m.end():] if m else note + slides, encoding="utf-8")
    used = set(PLACEHOLDER.findall(read_template()))
    rows = "\n".join(f"| `{k}` | {i['shown']} | {i['source']} | {i['how']}{' (not on a slide)' if k not in used else ''} |"
                     for k, i in R.items.items())
    NUMBERS_MD.write_text(f"""# Where every number in the pitch comes from

Generated by `python pitch/pitch_numbers.py` on {date.today().isoformat()} from app {R.items['base_id']['shown']},
default sidebar settings (`app/model.py` → `Params()`), adoption basis "{R.items['adoption_basis']['shown']}". Do not edit by hand.
The slides (`pitch/slides.md`) are filled from this table, and the script refuses any digit typed into the slide template,
so every figure on a slide is one of the rows below. Source files, licences and (where recorded) hashes: `DATA.md`.

**Re-run on the integrated app before presenting**, because numbers change when device A refreshes the tracker or adds device B's layer.

| Key | As shown | Source | How it is computed |
|---|---|---|---|
{rows}
""", encoding="utf-8")
    NUMBERS_JSON.write_text(json.dumps({k: {"shown": i["shown"], "value": i["value"], "source": i["source"], "how": i["how"]}
                                        for k, i in R.items.items()}, indent=1, default=str) + "\n", encoding="utf-8")


def main() -> None:
    R = build()
    slides = render(R)
    write(R, slides)
    print(f"wrote {SLIDES.relative_to(ROOT)}, {NUMBERS_MD.relative_to(ROOT)}, {NUMBERS_JSON.relative_to(ROOT)} "
          f"({len(R.items)} numbers); numbers from app {R.items['base_id']['shown']}")
    for k in ("val_samples", "val_roofs", "val_farms", "farm_summary"):
        print(f"  {k}: {R.items[k]['shown']}")
    if any("pending" in R.items[k]["shown"] or "interim" in R.items[k]["shown"] for k in ("val_roofs", "val_farms")):
        print("  WARNING: validation results are pending or interim; say so plainly if presenting now.")


if __name__ == "__main__":
    main()
