---
marp: true
paginate: true
title: Odisha Rooftop Solar Opportunity Explorer
---

<!-- Slide template. Every figure is a double-brace placeholder filled by pitch/pitch_numbers.py from the app; see NUMBERS.md.
     Marp format: slides are separated by lines with three dashes; HTML comments are speaker notes. -->

# Odisha Rooftop Solar Opportunity Explorer

**Where should rooftop solar adoption be accelerated, district by district and roof by roof?**

Odisha Energy Innovathon 2027 · draft · numbers from app {{base_id}}, tracker as on {{tracker_as_on}}, generated {{numbers_date}}

<!-- Say: we built a decision tool for OREDA and the DISCOMs from public data only, and we check on random samples how often
     its site lists are right (results on the validation slide). -->

---

## The problem

- PM Surya Ghar has put **{{installs_lakh}}** rooftop systems ({{installed_mw}}) on Odisha's roofs by {{tracker_as_on}} (third-party tracker).
- That is only **{{penetration_pct}}** of an upper-bound technical rooftop potential of **{{potential_gw}}**.
- Applications exceed installations by **{{pending_lakh}}** (third-party tracker). This is not a verified backlog: the gap moved between {{pending_range_7d}}, and no free source shows which applications are live, rejected or withdrawn.
- Adoption is uneven: {{most_under_districts}} have **{{most_under_range}} fewer installs** than districts with a similar building stock (district split from the third-party tracker, not independently verified).
- OREDA and the DISCOMs have to choose **where** to put awareness camps, installer capacity and pipeline clearing.

<!-- Potential is an upper bound: all roof types are included. Say that now, not only on the limitations slide.
     Do not call the applications gap a queue of pending installations. -->

---

## The data, and why it can be trusted

| What | Source | Licence |
|---|---|---|
| {{footprints_crore}} building footprints | Google-Microsoft Open Buildings (VIDA) | ODbL v1.0 |
| Official adoption: {{official_installs}} installs on {{official_as_on}} | Lok Sabha USQ 1698 (MNRE annexure) | Public record |
| District adoption, {{tracker_as_on}} | Solentra tracker (third-party, labelled as such) | No licence stated |
| Solar resource | NASA POWER | NASA POWER terms |
| {{osm_features}} mapped solar features | OpenStreetMap | ODbL v1.0 |
| Census-2011 district boundaries (modified: Odisha subset, simplified) | [DataMeet](https://github.com/datameet/maps) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

- Every source in the table has a row in DATA.md with its source and licence. The official annexure, the tracker page and the OpenStreetMap snapshot are pinned by **SHA-256**; the footprint files are checked by byte size against the source listing. Hashes and access dates for the rest are an open item.
- The physical assumptions, filters and priority weights are **sliders**. Fixed choices (the {{grid_deg}}° grid, the {{big_top_n}} largest roofs per district, the suggestion thresholds) are listed in the Methods tab. Nothing is simulated.
- Cross-check: rolling the official count forward implies {{implied_rate}} installs/day; the tracker's own rate is {{tracker_rate}}/day
  (ratio {{rate_ratio}}). The state total is plausible. The **district split is not independently verified**, and we say so in the app.

---

## District priority

- Score = weighted percentile ranks of four signals: the gap against a building-stock baseline, low penetration, low conversion, and untapped MW. The weights are sliders.
- **Top-10:** {{top10}}.
- **It is not just "biggest first":** only {{top10_overlap}} of our top 10 are also in the top 10 by number of roofs, and the rank correlation with building count is {{spearman_size}}.
- **Lowest conversion of applications to installs:** {{lowest_conversion}}. These are the first places to check where applications stall; the data cannot say at which step, or rule out drop-outs.
- Being honest: building stock explains only part of adoption (R² {{fit_r2}}). Checked leave-one-out, a typical district's installs land within a factor of {{loo_factor}} of the baseline; the four districts on the previous slide miss it by {{most_under_factor}}. Gaps are **leads to investigate, not verdicts**.
- All district adoption figures here come from the third-party tracker ({{tracker_as_on}}).

---

## Rooftop site finder: homes vs large roofs

- {{candidates_lakh}} candidate roofs on a grid of cells {{grid_km}} across ({{grid_cells}} cells).
- **Homes:** {{home_share}} of them are home-size (under {{home_max}} m²) and hold {{home_area_share}} of the roof area.
  → The densest clusters are where one camp or vendor visit reaches the most households.
- **Large roofs:** Odisha has {{big_roofs_all}} candidate roofs of at least {{big_min}} m² (about {{big_roofs_all_mwp}}, upper bound).
  The app lists the {{big_top_n}} largest per district ({{districts_at_cap}} districts reach that cap): {{big_roofs_listed}} roofs, about {{big_roofs_mwp}}, with coordinates and map links.
  → Likely schools, offices, hospitals and sheds, but the data has no building type: check each one on imagery first.
- OpenStreetMap marks only **{{big_roofs_flagged}}** of the listed roofs as already having solar (within {{osm_match_m}}). **"No solar mapped" is not "no panels".**

---

## Solar farm screening (a separate layer)

- {{farm_summary}}
- Open land from ESA WorldCover land cover on a one-hectare grid, with slope (Copernicus DEM) and distance to OpenStreetMap substations. Cropland counts **only as agrivoltaic (stilt)**: the PM-KUSUM guidelines (2019 text) allow agricultural land only in stilt fashion.
- PM-KUSUM plant size and substation distance are used as **benchmarks only**: MNRE has set a closing date for completions under the scheme, and its successor is still a proposal. Patches are **not** PM-KUSUM sites.
- Farm MW is **never added** to rooftop potential.
- Land cover cannot show ownership, grazing commons, legal forest status or Fifth Schedule areas. These are **candidates, not sites**.

<!-- Sources for the PM-KUSUM statements: DATA.md, evidence documents (PM-KUSUM guidelines, comprehensive guidelines, MNRE office
     memoranda), saved and hashed by src/farm_sources.py. -->

---

## Validation: is a listed site what it seems?

- Random samples (seed {{seed}}): {{val_samples}}. We record labels only and copy no imagery.
- **Large roofs:** {{val_roofs}}.
- **Roofs with no solar mapped in OSM:** {{val_osm}}.
- **Farm patches:** {{val_farms}}.
- The intervals are {{ci_level}} Wilson score intervals, and "unsure" counts as wrong. This measures precision; it does not count the sites the data misses.

<!-- If results are pending or interim on the day, say so plainly. Never quote a number that is not in NUMBERS.md. -->

---

## Limitations: we state them first

- Potential is an **upper bound**: roof material, shading and structural strength are not in the data.
- District adoption comes from a **third-party tracker**. Only the state total is cross-checked against the official figure.
- Footprints are machine-detected, so a large outline can be several buildings or one factory shed. The large-roof list is a capped shortlist.
- OpenStreetMap solar is very incomplete: {{osm_features}} features against {{installs_lakh}} installations, and {{osm_top_district_generators}} mapped generators sit in one spot in {{osm_top_district}}.
- The validation samples are small: {{halfwidth_txt}}.
- Farm patches show land cover only; ownership and legal status are unknown.

---

## What OREDA and the DISCOMs can do with it

- **Find where applications stall** in the districts with the lowest conversion, {{lowest_conversion}} (third-party tracker figures): ask the DISCOM which step holds them (feasibility, inspection, net-metering, vendor, loan), then clear that step.
- **Generate demand** in the high-priority districts: run camps in the densest home-size clusters (Rooftop sites tab, CSV export).
- **Institutional drive:** use the large-roof list with map links for government buildings, schools and sheds, after an imagery check.
- **Solar farm shortlist:** use farm patches near substations as a list for land verification on the ground.
- The ranking updates live when an assumption changes, and every number on these slides has a source row in NUMBERS.md and DATA.md.

---

## Next steps

- **Census 2011 roof-material tables** per district: turn the upper bound into a realistic potential, and tell a barrier apart from unsuitable roofs.
- **A panel detector trained on licensed imagery**: replace the incomplete OSM flag with measured "already solar" roofs, and validate it the same way.
- Official district adoption data from MNRE or OREDA to replace the third-party split, and DISCOM feeder and transformer data for grid hosting capacity.
- Label more sites to narrow the intervals, and take a fresh tracker snapshot before deployment.
