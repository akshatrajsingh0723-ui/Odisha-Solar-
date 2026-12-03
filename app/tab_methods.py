"""Methods & data tab: formulas, limitations, plausibility check, sources and licences.
Owned by device C after hand-off (see docs/TEAM_PLAN.md). Receives every live parameter, so the text always matches the sliders."""
from __future__ import annotations

import pandas as pd
import streamlit as st


def render(data: dict, df: pd.DataFrame, summary: dict, recon: dict, params: dict, farm_params: dict | None = None) -> None:
    meta = data["meta"]
    min_area, min_conf = params["min_area_m2"], params["min_confidence"]
    usable, m2kwp, pr = params["usable_fraction"], params["m2_per_kwp"], params["performance_ratio"]
    st.markdown(f"""
### How the numbers are made
1. **Candidate rooftops** = building footprints ≥ {min_area} m² (Google V3 confidence ≥ {min_conf:.2f}; Microsoft footprints kept).
2. **Technical potential (MW)** = candidate roof area × usable share ({usable:.2f}) ÷ {m2kwp:.1f} m² per kWp.
3. **Annual generation (GWh)** = potential × GHI × 365 × performance ratio ({pr:.2f}). Uses horizontal irradiance, so tilt gain is ignored (conservative).
4. **Installed** = PM Surya Ghar installations and capacity per district.
5. **Penetration** = installed MW ÷ potential MW. **Converted** = installs ÷ applications.
6. **Expected installs** = log-log fit of installs on candidate rooftops across districts. **Gap** = actual ÷ expected − 1.
7. **Priority score** = 100 × weighted mean of percentile ranks (gap vs expected ↓, penetration ↓, conversion ↓, untapped MW ↑).
8. **Suggestions** (heuristics): converted < 55% → clear pipeline; penetration below median and untapped above median → generate demand;
   gap < −30% → investigate barriers; average system < 1.9 kW → small-system packages; footprint density < 25% of median → data check.

### Known limitations (read before quoting numbers)
- **Potential is an upper bound.** Footprints include all building types, and roof material (concrete vs thatch or tin) is not in the data yet. Census 2011 roof-material tables are the next data addition.
- Footprints are machine-detected (Google V3 2023, Microsoft 2024) and contain errors; Census-2011 district boundaries differ slightly from today's.
- NASA POWER is coarse (roughly 50-100 km grid cells), so solar resource barely differs between districts; it scales generation, not ranking.
- District adoption numbers are from a third-party tracker. Its state total is plausible (check below); its district split is not independently verified.
- No household-level, meter or DISCOM network data are used. Nothing is simulated.

### Plausibility check: third-party tracker vs official figure (state level only)
Official: **{recon['official_installs']:,}** installations on {recon['official_date']} (Lok Sabha). Tracker's first reading:
**{recon['tracker_first_installs']:,}** on {recon['tracker_first_date']}. That implies **{recon['implied_rate_per_day']:,.0f} installs/day**
in between, close to the tracker's own observed rate of **{recon['tracker_rate_per_day']:,.0f}/day** afterwards
(ratio {recon['rate_ratio']:.2f}). The **state total** is therefore plausible. This check says nothing about the **district split**,
which no official source we found publishes; treat district figures as unverified third-party data.

### Sources
| Data | Source | Licence |
|---|---|---|
| Building footprints ({meta['buildings']['buildings_in_odisha']:,} in Odisha) | {meta['buildings']['source']} | {meta['buildings']['licence']} |
| District boundaries | {meta['boundaries']['source']} | {meta['boundaries']['licence']} |
| Solar resource | {meta['solar']['source']} | NASA POWER terms |
| Official state adoption | {meta['official_state']['source']} | Public record |
| District adoption | [{meta['tracker']['source']}]({meta['tracker']['url']}), snapshot {meta['tracker']['as_on']} | Third-party |

Raw files carry SHA-256 hashes in `DATA.md` so every number can be traced back to a saved original.
""")
    st.caption("Background photo: rooftop solar PV system, San Pasqual, California (illustration only, not Odisha). "
               "Photo by Laksh Muchhal, U.S. Department of Energy, public domain, via Wikimedia Commons.")
    st.caption("Footprint data: Google-Microsoft Open Buildings combined by VIDA (ODbL). Contains Google Open Buildings and "
               "Microsoft Global ML Building Footprints. Solar data: NASA Langley Research Center POWER Project.")
