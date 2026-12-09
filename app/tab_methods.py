"""Methods & data tab: formulas, rooftop site finder method, hand-check validation, solar farm method (when device B's tab
is present), limitations, plausibility check, sources and licences. Owned by device C (see docs/TEAM_PLAN.md).

It receives every live parameter, so the text always matches the sliders. Every number is read from app/data or computed
from it; nothing is typed in by hand. Optional files are read only if they exist:
  app/data/validation_summary.json  device C (src/validation_report.py)
  app/data/farm_meta.json           device B
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

import model

DATA_DIR = Path(__file__).parent / "data"
VALIDATION_SUMMARY = DATA_DIR / "validation_summary.json"
FARM_META = DATA_DIR / "farm_meta.json"

# Solar farm method, limitations and notices: device B's text (docs/handoff/B_data_rows.md sections 3 and 4).
FARM_METHOD = '**Solar farm screening (ground-mounted).** A separate layer that looks for open land where a ground-mounted plant could stand. Odisha is cut into 1-ha cells (100 m, Albers equal-area projection). Each 10 m ESA WorldCover 2021 pixel is counted in the cell that contains its centre. A cell is *open* when shrubland, grassland and bare ground make up at least 50 % of it and tree cover, built-up, water, wetland and mangrove less than 50 %; the agrivoltaic basis also counts cropland. Cells inside an OpenStreetMap river, reservoir or lake are dropped, because WorldCover shows dry river beds and reservoir margins as bare ground or grass, and cells steeper than 20 % are dropped too. Open cells are joined into patches (8-connected; patches over 2,500 ha are cut along a 5 km grid). For each patch: eligible area (open pixels only), land-cover shares, mean and 90th-percentile slope from the Copernicus DEM GLO-90, and the distance from its nearest cell to an OSM substation, an OSM power line and an existing solar plant, plus a flag if it touches an OSM protected area. Patches of at least 20 ha are kept (3 MB file budget). The sidebar then filters by cropland share (open basis, default at most 10 % of the patch\'s pixels: a policy choice so that candidate sites are not farmland), area, slope (default 5 %: NREL 2024 "Limited" regime; NISE 2025 uses ≤ 10° for India), substation distance (default 5 km: PM-KUSUM 2024 "preferably within five km"), protected areas and distance from existing plants. Indicative capacity = area ÷ 1.62 ha per MW (MNRE, PIB 20 Jul 2023: four acres per MW); generation uses the same formula as rooftops. Farm MW is never added to rooftop potential.'
FARM_LIMITS = '**Land cover is not land availability.** It cannot show ownership, current use (grazing commons, fallow), legally designated forest without trees, or Fifth Schedule status. Patches are screening candidates, not sites. WorldCover\'s grassland class "may also contain uncultivated cropland" and it counts mines and waste dumps as bare ground (PUM v2.0, Table 3), so large patches in the Talcher and Ib Valley coalfields, near ports or on sand-mining leases need a lease-map check. WorldCover accuracy is 76.7 ± 0.5 % globally and 82.1 ± 1.0 % for Asia; there is no Odisha figure. The DEM is a surface model, so tree lines and villages raise the slope. OSM maps only 4 substations at 33 kV or less in Odisha, so distances to PM-KUSUM-type (33/11 kV) substations are upper bounds, and substations or lines in neighbouring states are not included. OSM protected areas and reserved forests are incomplete. Patches under 20 ha (48.8 % of the open land) are not in the app, including most PM-KUSUM-size parcels. For the agrivoltaic basis most rows are 5 km grid squares cut from one continuous farmland area. PM-KUSUM figures are benchmarks only: MNRE\'s OM of 25 Nov 2026 allows no completion beyond 31.03.2027, and PM KUSUM 2.0 is a proposal. The `open+crop` basis is **agrivoltaic (stilt) only** (PM-KUSUM 2019 guidelines: agricultural land "in stilt fashion"; the 2024 guidelines describe Component A plants as "Ground/ Stilt Mounted" on farmers\' land).'
FARM_NOTICES = 'Land cover: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium (CC BY 4.0). Zanaga, D. et al., 2022. ESA WorldCover 10 m 2021 v200. doi:10.5281/zenodo.7254221. Slope: produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM™-90. Substations, power lines, water, protected areas, solar plants: © OpenStreetMap contributors, ODbL 1.0 (https://www.openstreetmap.org/copyright). Neither ESA nor the Copernicus programme endorses this tool.'
KM_PER_DEG = model.M_PER_DEG_LAT / 1000
DATAMEET_URL = "https://github.com/datameet/maps"
CC_BY_URL = "https://creativecommons.org/licenses/by/4.0/"
OSM_COPYRIGHT_URL = "https://www.openstreetmap.org/copyright"


def _read_json(path: Path) -> dict | None:
    """The parsed file, or None if it is missing, unreadable or not a JSON object."""
    if not path.exists():
        return None
    try:
        out = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return out if isinstance(out, dict) else None


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _pct(x) -> str:
    return f"{100 * x:.0f}%" if _num(x) else "n/a"


def _interval(ci) -> str:
    if not isinstance(ci, (list, tuple)) or len(ci) != 2 or not all(_num(v) for v in ci):
        return "n/a"
    return f"{100 * ci[0]:.0f}-{100 * ci[1]:.0f}%"


def _counts(d) -> str:
    if not isinstance(d, dict):
        return "none"
    return ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in d.items() if v) or "none"


def _cell(x) -> str:
    """Text for one Markdown table cell: whitespace flattened and '|' escaped."""
    return "" if x is None else " ".join(str(x).split()).replace("|", "\\|")


def _district_method(params: dict) -> None:
    min_area, min_conf = params["min_area_m2"], params["min_confidence"]
    usable, m2kwp, pr = params["usable_fraction"], params["m2_per_kwp"], params["performance_ratio"]
    st.markdown(f"""
### How the district numbers are made
1. **Candidate rooftops** = building footprints ≥ {min_area} m² (Google V3 confidence ≥ {min_conf:.2f}; Microsoft footprints kept).
2. **Technical potential (MW)** = candidate roof area × usable share ({usable:.2f}) ÷ {m2kwp:.1f} m² per kWp.
3. **Annual generation (GWh)** = potential × GHI × 365 × performance ratio ({pr:.2f}). Uses horizontal irradiance, so tilt gain is ignored (conservative).
4. **Installed** = PM Surya Ghar installations and capacity per district.
5. **Penetration** = installed MW ÷ potential MW. **Converted** = installs ÷ applications.
6. **Expected installs** = log-log fit of installs on candidate rooftops across districts. **Gap** = actual ÷ expected − 1.
7. **Priority score** = 100 × weighted mean of percentile ranks (gap vs expected ↓, penetration ↓, conversion ↓, untapped MW ↑).
8. **Suggestions** (heuristics): converted < 55% → clear pipeline; penetration below median and untapped above median → generate demand;
   gap < −30% → investigate barriers; average system < 1.9 kW → small-system packages; footprint density < 25% of median → data check.
""")


def _rooftop_method(data: dict, params: dict) -> None:
    meta = data["meta"]
    gm, osm = meta["rooftop_grid"], meta["osm_solar"]
    p = model.Params(**params)
    roofs = model.big_roofs(data, p)
    rem = model.big_roof_removals(data, p)
    shed_txt = (f"Outlines at most **{p.shed_max_width_m:g} m wide and at least {p.shed_min_length_ratio:g} times longer than wide** "
                f"are left off: **{rem['long_shed']:,} of {rem['before']:,}** with the current settings."
                if p.shed_min_length_ratio > 0 else "**The rule is off in the sidebar**, so no outline is dropped for its shape.")
    raw_n = data["big_roofs"].groupby("district").size()
    capped = raw_n[raw_n >= gm["top_n"]].index
    thin = sorted(raw_n[raw_n < gm["top_n"]].index)
    cut = data["big_roofs"][data["big_roofs"]["district"].isin(capped)].groupby("district")["area_in_meters"].min()
    cut_txt = (f" at the {gm['top_n']}th-largest outline ({cut.min():,.0f}-{cut.max():,.0f} m², depending on the district)"
               if len(cut) else "")
    thin_txt = f"Only {len(thin)} districts ({', '.join(thin)}) have fewer than {gm['top_n']} such outlines in all." if thin else ""
    classes = ", ".join(model.GRID_AREA_LOW)
    st.markdown(f"""
### Rooftop site finder (Rooftop sites tab)
1. **Grid.** Each footprint goes into a {gm['grid_deg']}° grid cell (about {gm['grid_deg'] * KM_PER_DEG:.1f} km north-south)
   by the centre of its outline box, and into a district by the same point-in-polygon rule as the district table.
   The same filters apply (≥ {p.min_area_m2} m², confidence ≥ {p.min_confidence:.2f} or a Microsoft footprint),
   so a district's cells add up exactly to its district total. The test suite checks this for several filter settings.
2. **Home-size vs larger roofs.** Candidate roofs under {p.home_max_m2} m² are counted as home-size (assumed to be one household).
   The rest are larger roofs: shops, schools, offices, sheds, or several houses detected as one outline.
   The grid stores size classes ({classes} m²), so the split can only be set at a class edge.
3. **Cell potential** = roof area in the cell × usable share ({p.usable_fraction:.2f}) ÷ {p.m2_per_kwp:.1f} m² per kWp.
   Generation uses the district's GHI and the performance ratio ({p.performance_ratio:.2f}), as in the district model.
4. **Large-roof list (capped).** The pipeline keeps, per district, only the {gm['top_n']} largest single outlines of at least
   {gm['big_min_m2']:,} m². {len(capped)} districts reach that limit, so their list ends{cut_txt}; smaller large roofs
   there are not listed. {thin_txt} The app then applies the size and confidence filters to the kept list:
   **{len(roofs):,} roofs in {roofs['district'].nunique()} districts** with the current settings, after steps 5 and 6.
   The list is a shortlist, not a count of all large roofs. System size = roof area × usable share ÷ m² per kWp.
5. **Greenhouse / farm-shed shape rule (a rule of thumb, not validated).** On satellite imagery many large outlines are
   polytunnel greenhouses, shade-net houses or poultry sheds, whose plastic, net or light sheet roofs cannot take panels. No open
   dataset marks them in Odisha (OpenStreetMap tags almost none), so the app uses their shape: they are long and narrow. Each
   outline is read as a rectangle from its box and its area (exact for a rectangle, rough for L-shaped outlines). {shed_txt}
   The rule also drops some real roofs (long school, hostel or factory blocks) and misses square polyhouses and shade-net
   houses. Its precision has not been measured.
6. **Roofs hidden by hand.** A person can hide a listed roof after checking it on satellite imagery (map website, Rooftop
   analysis: click an orange dot). The hides are saved with the checker, the imagery and the reason in
   `app/data/{model.ROOF_EXCLUSIONS_FILE}`: **{rem['hidden_by_hand']:,} more roofs** hidden now. This is the only way to
   remove the greenhouses the shape rule misses.
7. **"Solar mapped in OSM" flag.** A listed roof is flagged when an OpenStreetMap solar feature lies within {p.osm_match_m:.0f} m
   of its outline box ({int(roofs['known_solar_osm'].sum()):,} of the {len(roofs):,} listed roofs now). OpenStreetMap holds
   {osm['features']:,} solar features in Odisha (snapshot {osm['as_on']}), against {meta['tracker']['installs']:,} PM Surya Ghar
   installations (third-party tracker, {meta['tracker']['as_on']}). **"No solar mapped in OSM" does not mean "no panels":**
   the flag only marks the few sites volunteers have mapped.
""")


def _layer_result(s: dict, noun: str, correct: str) -> str:
    """One sentence with the measured precision of a validation layer, or its status if nothing is labelled yet."""
    n, drawn = s.get("n"), s.get("n_drawn")
    if not n:
        state = "Labelling has not started yet" if s.get("status") == "not_started" else "Labelling is in progress"
        return f"{drawn if _num(drawn) else 'A sample of'} {noun} drawn at random (seed 2026). {state}, so no result is shown yet."
    src = ", ".join(f"{k} ({v})" for k, v in (s.get("imagery_sources") or {}).items()) or "not recorded"
    dates, unk = s.get("imagery_dates"), s.get("imagery_date_unknown")
    when = f"; imagery dated {dates[0]} to {dates[1]}" if isinstance(dates, list) and len(dates) == 2 else ""
    if _num(unk) and unk > 0:
        when += (f" ({unk} of {n} rows have no recorded imagery date)" if when
                 else f"; no imagery date recorded for {unk} of {n} rows")
    interim = f"Interim result ({n} of {drawn} drawn {noun} labelled so far): " if s.get("status") == "in_progress" else ""
    return (f"{interim}**{s['n_yes']} of {n} checked {noun} are {correct}: precision {_pct(s.get('precision'))} "
            f"(95% Wilson interval {_interval(s.get('wilson_95'))}).** 'Unsure' counts as not {correct}. "
            f"Labels recorded by {s.get('checked_on') or 'n/a'}, {s.get('checkers', 'n/a')} checker(s); imagery: {src}{when}.")


def _validation(farm_shown: bool) -> dict:
    """Render the validation block. Returns what was shown, so limitations and sources can match it."""
    shown = {"roofs_labelled": False, "farms": False}
    st.markdown("### Validation: how often is a listed site what it seems?")
    if not VALIDATION_SUMMARY.exists():
        st.info("Hand-check results are not available yet (app/data/validation_summary.json is missing).")
        return shown
    v = _read_json(VALIDATION_SUMMARY)
    if v is None or not isinstance(v.get("roofs"), dict):
        st.warning("app/data/validation_summary.json could not be read or has no 'roofs' entry; re-run src/validation_report.py.")
        return shown
    out: list[str] = []          # built in full first, so a malformed file renders nothing half-done
    try:
        r = v["roofs"]
        pop = r.get("population_size")
        pop_txt = f"{pop:,} roofs" if _num(pop) else "the list"
        out.append(
            f"**Large roofs.** A simple random sample from the large-roof list with default settings ({pop_txt}), "
            "checked one by one on top-down imagery: is the outline a real building, what is the roof type, are panels visible? "
            + _layer_result(r, "roofs", "real buildings"))
        roofs_labelled = bool(r.get("n"))
        if roofs_labelled:
            lc = r.get("label_counts") or {}
            out.append(f"Roof types seen: {_counts(lc.get('label_roof_type'))}. "
                       f"Panels visible: {_counts(lc.get('label_panels_visible'))}.")
            o = r.get("panels_on_unmapped_roofs") or {}
            if o.get("n"):
                flagged, popn = o.get("population_flagged_known_solar"), o.get("population_size")
                d = model.Params()
                compare = (f" For comparison, only {flagged:,} of the {popn:,} roofs on the default-settings list (the one "
                           f"sampled; OSM solar within {d.osm_match_m:.0f} m) carry the OSM flag."
                           if _num(flagged) and _num(popn) else "")
                out.append(
                    f"**Panels on roofs with no solar mapped in OSM:** {o['n_yes']} of {o['n']} sampled real buildings with "
                    f"no solar mapped show panels on imagery ({_pct(o.get('share'))}, 95% interval {_interval(o.get('wilson_95'))}). "
                    "Imagery older than an installation cannot show its panels, and 'unclear' counts as no, so the true share "
                    "is probably higher; a checker mistake (a water tank or dark sheet read as panels) could move it either way."
                    + compare)
        farms_labelled = False
        f = v.get("farms")
        if farm_shown and isinstance(f, dict):
            farms_labelled = bool(f.get("n"))
            tense = "was" if farms_labelled else "will be"
            out.append("**Solar farm patches** ('open' land basis). " + _layer_result(f, "patches", "open land")
                       + f" The sample was drawn from the shipped solar farm layer; land use {tense} judged "
                         "from imagery only.")
    except (KeyError, TypeError, IndexError, AttributeError, ValueError):
        st.warning("app/data/validation_summary.json has an unexpected layout; re-run src/validation_report.py.")
        return {"roofs_labelled": False, "farms": False}
    for text in out:
        st.markdown(text)
    shown = {"roofs_labelled": roofs_labelled, "farms": farms_labelled}
    if shown["roofs_labelled"]:
        st.caption("Precision is the share of listed sites that are what the app says they are. It is not recall: sites the "
                   "data misses are not measured. The interval covers sampling error only, not checker error. Labels were made "
                   "by looking at imagery; no imagery is copied into the app. "
                   "Reproduce: python src/sample_validation.py check, then python src/validation_report.py.")
    else:
        st.caption("Labels will be recorded by looking at top-down imagery; no imagery will be copied into the app. "
                   "Reproduce the sample: python src/sample_validation.py check.")
    return shown


def _farm_method(farm_params: dict) -> None:
    fm = _read_json(FARM_META)
    st.markdown("### Solar farm screening (Solar farm screening tab)")
    st.markdown(FARM_METHOD)
    if fm:
        thr = fm.get("pipeline_thresholds")
        n = fm.get("n_patches")
        st.markdown(f"Pipeline build {_cell(fm.get('built', 'n/a'))}: cell size {_cell(fm.get('cell_m', 'n/a'))} m, projection "
                    f"{_cell(fm.get('projection', 'n/a'))}; patches per basis: {_counts(n) if isinstance(n, dict) else _cell(n)}.")
        if isinstance(thr, dict) and thr:
            st.markdown("Pipeline thresholds: " + "; ".join(f"{_cell(k)} = {_cell(v)}" for k, v in thr.items()) + ".")
    if isinstance(farm_params, dict) and farm_params:
        st.markdown("Current sidebar settings: " + "; ".join(f"{_cell(k)} = {_cell(v)}" for k, v in farm_params.items()) + ".")
    st.warning(FARM_LIMITS, icon="⚠️")
    st.caption(FARM_NOTICES)


def _sources(data: dict, farm_shown: bool, roofs_labelled: bool) -> None:
    meta = data["meta"]
    osm = meta["osm_solar"]
    rows = [
        (f"Building footprints ({meta['buildings']['buildings_in_odisha']:,} in Odisha)", _cell(meta['buildings']['source']),
         _cell(meta['buildings']['licence'])),
        ("Rooftop grid and large-roof list (derived)", "The same footprints on a "
         f"{meta['rooftop_grid']['grid_deg']}° grid, and the largest roofs per district", _cell(meta['rooftop_grid']['licence'])),
        (f"Solar features mapped in OpenStreetMap ({osm['features']:,}; not a count of installations)",
         f"OpenStreetMap via Overpass API, snapshot {osm['as_on']}", f"[{_cell(osm['licence'])}]({OSM_COPYRIGHT_URL})"),
        ("District boundaries", f"[{_cell(meta['boundaries']['source'])}]({DATAMEET_URL}); modified: Odisha subset, simplified",
         f"[{_cell(meta['boundaries']['licence'])}]({CC_BY_URL})"),
        ("Solar resource", _cell(meta['solar']['source']), "NASA POWER terms"),
        ("Official state adoption", _cell(meta['official_state']['source']), "Public record"),
        ("District adoption", f"[{_cell(meta['tracker']['source'])}]({meta['tracker']['url']}), snapshot {meta['tracker']['as_on']}",
         "Third-party, no licence stated"),
    ]
    if roofs_labelled:
        rows.append(("Validation labels", "The team's own hand-checks on imagery (labels only)", "Team's own work"))
    fm = _read_json(FARM_META) if farm_shown else None
    if fm and isinstance(fm.get("sources"), dict):
        for name, s in fm["sources"].items():
            if isinstance(s, dict):
                url = s.get("url")
                if isinstance(url, str) and url.startswith(("http://", "https://")):
                    where = f"[{_cell(url)}]({url.strip()})"
                else:
                    where = _cell(s.get("snapshot") or "see DATA.md")
                rows.append((f"Farm screening: {_cell(name)}", where, _cell(s.get("licence") or "see DATA.md")))
    table = "\n".join(f"| {a} | {b} | {c} |" for a, b, c in rows)
    st.markdown(f"""
### Sources
| Data | Source | Licence |
|---|---|---|
{table}

Each source has a row in `DATA.md`. The Lok Sabha annexure, the tracker snapshot and the OpenStreetMap snapshot are pinned
by SHA-256; the footprint files are checked by byte size against the source listing; the boundary files are checked by script
(exactly 30 Odisha districts); the NASA POWER responses are saved as the API returns them, with no further check.
The boundaries and NASA POWER files are not hashed yet.
""")


def render(data: dict, df: pd.DataFrame, summary: dict, recon: dict, params: dict, farm_params: dict | None = None) -> None:
    farm_shown = farm_params is not None
    _district_method(params)
    _rooftop_method(data, params)
    shown = _validation(farm_shown)
    if farm_shown:
        _farm_method(farm_params)

    st.markdown("""
### Site analysis (Site analysis tab)
Pick a point (tap the map, search one of the OpenStreetMap place names in Odisha, or type coordinates) and a radius of 1 to 25 km.
The analysis re-cuts the layers above for that circle, with the same sidebar settings: grid cells whose **centre** lies inside
(so the area is approximate), the listed large roofs, solar features mapped in OpenStreetMap, solar farm patches whose centre lies
inside (a separate figure, never added to rooftop MW) and the nearest substation mapped in OpenStreetMap. Points outside Odisha are
refused. Place search runs in the browser on a saved list (© OpenStreetMap contributors, ODbL), so no geocoding service is called.
""")

    if shown["roofs_labelled"]:
        scope = ("covers the large-roof list and a sample of 'open' solar farm patches (not home-size roofs, the grid counts "
                 "or 'open+crop' patches)") if shown["farms"] else "covers the large-roof list only (not home-size roofs or the grid counts)"
        val_limit = f"**Validation is small and {scope}.** It measures precision, not missed sites."
    else:
        val_limit = "**Hand-check validation of the large-roof list is not done yet**, so no precision figure is available."
    farm_limit = ("\n- **Solar farm patches are screening candidates, not sites.** Land cover cannot show ownership, current use, "
                  "legally designated forest without trees, or Fifth Schedule status.") if farm_shown else ""
    st.markdown(f"""
### Known limitations (read before quoting numbers)
- **Potential is an upper bound.** Footprints include all building types, and roof material (concrete vs thatch or tin) is not in the data yet. Census 2011 roof-material tables are the next data addition.
- Footprints are machine-detected (Google V3 2023, Microsoft 2024) and contain errors; Census-2011 district boundaries differ slightly from today's.
- **Rooftop site finder:** an outline is not a usable roof. Shading, tilt, roof material and structural strength are unknown, and a very large outline can be several buildings or a factory shed detected as one. The large-roof list is capped per district. Greenhouses and farm sheds are removed only by a shape rule of thumb and by hand, so some remain on the list.
- **The OSM flag misses most installations:** {data['meta']['osm_solar']['features']:,} mapped solar features against {data['meta']['tracker']['installs']:,} installations. Check any site on imagery or in person before outreach.
- {val_limit}{farm_limit}
- NASA POWER is coarse (roughly 50-100 km grid cells), so solar resource barely differs between districts; it scales generation, not ranking.
- District adoption numbers are from a third-party tracker. Its state total is plausible (check below); its district split is not independently verified.
- No household-level, meter or DISCOM network data are used. Nothing is simulated.

### Plausibility check: third-party tracker vs official figure (state level only)
Official: **{recon['official_installs']:,}** installations on {recon['official_date']} (Lok Sabha). Tracker's first reading:
**{recon['tracker_first_installs']:,}** on {recon['tracker_first_date']}. That implies **{recon['implied_rate_per_day']:,.0f} installs/day**
in between, close to the tracker's own observed rate of **{recon['tracker_rate_per_day']:,.0f}/day** afterwards
(ratio {recon['rate_ratio']:.2f}). The **state total** is therefore plausible. This check says nothing about the **district split**,
which no official source we found publishes; treat district figures as unverified third-party data.
""")
    _sources(data, farm_shown, shown["roofs_labelled"])
    st.caption("Background photo: rooftop solar PV system, San Pasqual, California (illustration only, not Odisha). "
               "Photo by Laksh Muchhal, U.S. Department of Energy, public domain, via Wikimedia Commons.")
    st.caption("Footprint data: Google-Microsoft Open Buildings combined by VIDA (ODbL). Contains Google Open Buildings and "
               "Microsoft Global ML Building Footprints. Solar features: © OpenStreetMap contributors (ODbL). "
               "District boundaries: DataMeet India community (CC BY 4.0), modified. "
               "Solar data: NASA Langley Research Center POWER Project. Basemap © OpenStreetMap contributors, © CARTO.")
