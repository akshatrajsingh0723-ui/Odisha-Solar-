# Rooftop Solar Adoption Acceleration Platform
**Odisha Energy Innovathon 2027** · planning README (v0.1, 2026-11-28)

> Status: planning. The official problem statement and judging rubric have **not** been seen yet
> (no public page found). Everything below is built from public reports and must be re-checked
> against the official brief. Items marked **[VERIFY]** are unconfirmed numbers or rules.

---

## 1. What this actually means (plain language)

Putting solar panels on your roof lets you make your own electricity and cut your power bill.
The government (PM Surya Ghar scheme) pays part of the cost, and Odisha adds its own top-up.

The problem statement asks: **"how do we get more homes to actually go solar, faster?"**

A household has to get through a long chain before panels are working:

```
hear about it -> trust it -> work out size/cost/savings -> arrange money -> pick an installer
   -> install -> DISCOM inspection -> net-metering (meter that counts exported power) -> panels earning
```

People quit at every step. "Acceleration" means finding where they quit and fixing that step.

## 2. What the problem really is in Odisha

Odisha is **not** at the "nobody knows about solar" stage. Reports say it has passed 3 lakh
rooftop systems and beaten its 2027 target early ([Ommcom News](https://ommcomnews.com/odisha-news/odisha-surpasses-2027-target-with-over-3-lakh-rooftop-solar-installations/),
[NationPress](https://www.nationpress.com/national/odisha-crosses-3-lakh-rooftop-solar-mark)). Other
sources give 1.5-1.74 lakh, likely older snapshots **[VERIFY current count on the PM Surya Ghar portal]**.

So the realistic gaps are narrower. Each one below is reported in the press or a policy brief,
but none is measured with data we hold yet:

| Gap | Evidence | Plain meaning |
|---|---|---|
| Trust & install quality | [OrissaPOST](https://www.orissapost.com/rooftop-solar-push-needs-more-than-subsidies/), [BusinessBytes](https://www.thebusinessbytes.com/post/is-odishas-rooftop-solar-revolution-leaving-consumers-in-the-dark) | Complaints of slow work, bad cabling, weak after-sales support |
| Nobody reports output | same | Official statements say installs, not how much power systems actually make |
| Net-metering / billing confusion | OrissaPOST, [NISER brief](https://dstcpr.niser.ac.in/documents/publications/2025/policybrief/Policy%20Brief-5.pdf) | "How will my bill work? Who maintains it?" |
| Low-bill households | NISER brief | If your bill is already small, solar saves little, so there is little reason to switch |
| Stuck applications | DISCOMs run inspection & net metering | Cases wait with no one seeing where |

Who can act on this: the four Tata Power-run DISCOMs (TPCODL, TPWODL, TPNODL, TPSODL), OREDA, the
state energy department. They have already launched a 1 kW scheme under a *utility-led aggregation*
model ([Powerline](https://powerline.net.in/2025/09/03/odisha-discoms-launch-affordable-1-kw-rooftop-solar-scheme/))
and waived the net-metering fee in TPCODL's area ([OdishaBytes](https://odishabytes.com/tpcodl-waives-processing-fees-for-installing-rooftop-solar-systems-in-central-odisha/)).

**Subsidy** (reported, conflicting across sources): central up to ~Rs 78,000 for 3 kW, state top-up
up to ~Rs 60,000 **[VERIFY on official PM Surya Ghar and OREDA notices before hard-coding]**.

## 3. What we propose to build (plain language)

A generic "solar calculator" already exists many times over. We should not build only that.

**Core idea: an Adoption Funnel + Trust platform with a performance check.**

1. **For households**: a simple app (English / Odia / Hindi) that
   - shows *honest* savings with a range ("Rs X-Y per year"), not one magic number,
   - explains subsidy, loan EMI and net metering in plain words,
   - tracks the application status step by step ("inspection pending 9 days"),
   - after installation, tells them if their system is producing what it should.
2. **For the DISCOM / OREDA**: a dashboard that shows
   - which applications are stuck, where, and for how long,
   - which installers or areas get the most complaints / underperforming systems,
   - which districts or consumer groups are most likely to adopt next (targeting the 1 kW scheme).

Why this beats a calculator: it targets the documented gaps (trust, quality, stuck cases), and it has
a buyer (the DISCOMs). Success metric candidates (pick one with the organisers):
- share of applications stuck > N days (before vs after),
- accuracy of the savings estimate vs real bills,
- accuracy of detecting underperforming systems.

> Challenge to answer in the pitch: *Who exactly is the user, what do they do today, and why is ours
> measurably better than the PM Surya Ghar portal plus a phone call to the DISCOM?* AI/ML is a tool,
> not the novelty.

## 4. Technical approach

```
 Data sources ---> ingestion/cleaning ---> feature store (Postgres/DuckDB)
                                              |
        +-------------------+-----------------+--------------------+
        |                   |                                      |
 Savings engine      Funnel analytics + ML                 Performance check
 (physics+tariff)    (stuck-case / propensity)            (expected vs actual)
        |                   |                                      |
        +---------- FastAPI backend ---------------+---------------+
                                |
              React or Streamlit: household app + DISCOM dashboard (Odia/Hindi/English)
```

Suggested stack: Python, FastAPI, Postgres (or DuckDB for the hackathon), pvlib, scikit-learn /
LightGBM, lifelines, GeoPandas, Streamlit (fastest) or React + Leaflet map.

### 4.1 Savings engine (not ML first, physics first)
`annual kWh = system kW x irradiance-based yield x performance ratio (~0.75-0.8) [VERIFY]`
then apply the household's tariff slab -> bill saved; subtract loan EMI -> net monthly benefit;
report a range from irradiance variation, roof shading and tariff changes.
Use **pvlib** with NASA POWER / PVGIS data. This is the baseline everything else must beat.

### 4.2 ML techniques (each only where it earns its place)

| Task | Technique | Baseline to beat | Why this one |
|---|---|---|---|
| Time until an application is completed / stuck | **Survival analysis** (Kaplan-Meier, Cox, or gradient-boosted survival) | Median time per DISCOM | Handles applications that are still pending (censored data) |
| Which district / consumer segment will adopt | **Gradient boosting** (LightGBM/XGBoost) + SHAP | Logistic regression; "same as last year" | Tabular data, small samples, explainable to officials |
| Underperforming system detection | **pvlib expected output + residual model**, anomaly rules (CUSUM / Isolation Forest) | Simple "actual < 80% of expected" threshold | Physics gives the expectation; ML only learns the leftover pattern |
| Complaint / feedback classification (Odia, Hindi, English) | **Multilingual embeddings** (MuRIL / IndicBERT / multilingual-e5) + classifier, or LLM zero-shot | Keyword rules | Complaints are free text in several languages |
| Usable roof area (optional, stretch) | **Segmentation** (U-Net or SAM) on satellite imagery, or footprint x shading factor | Footprint x fixed 0.3-0.5 factor [VERIFY] | Only if time allows; heavy and hard to validate |

Rules we commit to:
- **Split by district, not randomly.** Random splits leak neighbourhood information and inflate scores.
- **Check for target leakage**, e.g. features that only exist after approval.
- Report **failure cases**: shaded roofs, rented homes, apartments, monsoon months, missing data.
- If we use synthetic data, label it as synthetic everywhere. Never present it as real results.

## 5. Data: what we need, where from

Confirmed in research = we saw it exists. Everything else is from general knowledge: **check licence,
coverage, and format before depending on it.**

| Data | Why | Where from | Notes |
|---|---|---|---|
| Sunlight (GHI/DNI) | Savings and expected generation | [NREL India 10 km](https://catalog.data.gov/dataset/india-direct-normal-global-horizontal-irradiance-solar-resources) (confirmed, CC BY 4.0, 2002-2011, coarse); NASA POWER API; PVGIS; Global Solar Atlas | Satellite data is coarse for single roofs |
| Installation counts by district | Targeting, funnel context | PM Surya Ghar portal, OREDA, Lok Sabha / Rajya Sabha answers | Check how granular it is |
| Subsidy and net-metering rules | Rules engine | PM Surya Ghar portal, OREDA, OSERC orders, DISCOM sites | Rules change; version them |
| Electricity tariffs | Bill savings | OSERC tariff orders, DISCOM websites | Slab tables, may need manual entry |
| Roof / building footprints | Roof area estimate | Google Open Buildings, Microsoft footprints, OpenStreetMap | Footprint is not usable roof area |
| Demand proxies | Targeting | Census, NFHS, VIIRS night lights | District-level only |
| Application funnel data | Stuck-case model | **Ask the organisers / DISCOMs** for sample or anonymised data | Most valuable, and probably unavailable |
| Generation / meter readings | Performance check | Organisers, pilot households, or a small hand-collected sample | If none: simulate with pvlib and label as synthetic |
| Complaints | Trust analysis | News, social media, surveys we run | No known official dataset |

Privacy: do not store names, addresses or consumer numbers without need. Use anonymised IDs and
aggregate to district level wherever possible.

## 6. Plan

| Phase | What | Output |
|---|---|---|
| 0. Discovery (3 h) | Get official brief and rubric. Ask what data is provided. Talk to 3-5 people (installed, not installed, installer). Pick ONE failure point | One-line problem + one success metric |
| 1. Data + engine (7 h) | Savings engine with pvlib, subsidy/tariff rules, load district data | Working API + test cases against real bills |
| 2. Prototype (14 h) | Household app + DISCOM dashboard + funnel tracker (real or synthetic data, labelled) | Clickable end-to-end demo |
| 3. Evaluate (12 h) | Baselines, district-wise split, error vs real bills, failure analysis | A results table with honest limits |
| 4. Pitch (rest) | Problem, user, alternatives, edge, measured result, limits, next steps | Deck + demo |

Suggested split for a team of four: (1) data & physics engine, (2) ML & evaluation, (3) backend & API,
(4) frontend & pitch. Adjust to who we actually have.

## 7. Open questions (answer first)

1. What does the official problem statement say, and how is it judged?
2. What data will the organisers provide, if any?
3. Is the target user a household, a housing society, a small business, or the DISCOM?
4. Which one barrier do we fix, backed by evidence and not a guess?
5. How will we measure success, and against what baseline?
6. What is the current real installation count and subsidy structure?

## 8. Sources

- [Ommcom News: Odisha surpasses 2027 target](https://ommcomnews.com/odisha-news/odisha-surpasses-2027-target-with-over-3-lakh-rooftop-solar-installations/)
- [NationPress: Odisha crosses 3 lakh](https://www.nationpress.com/national/odisha-crosses-3-lakh-rooftop-solar-mark)
- [Deccan Chronicle: Odisha 7th nationally](https://www.deccanchronicle.com/nation/in-other-news/odisha-climbs-to-7th-nationally-in-rooftop-solar-installations-1980677)
- [OrissaPOST: Rooftop solar push needs more than subsidies](https://www.orissapost.com/rooftop-solar-push-needs-more-than-subsidies/)
- [BusinessBytes: Is Odisha's rooftop solar revolution leaving consumers in the dark?](https://www.thebusinessbytes.com/post/is-odishas-rooftop-solar-revolution-leaving-consumers-in-the-dark)
- [NISER policy brief 5](https://dstcpr.niser.ac.in/documents/publications/2025/policybrief/Policy%20Brief-5.pdf)
- [Powerline: Odisha DISCOMs 1 kW scheme](https://powerline.net.in/2025/09/03/odisha-discoms-launch-affordable-1-kw-rooftop-solar-scheme/)
- [OdishaBytes: TPCODL fee waiver](https://odishabytes.com/tpcodl-waives-processing-fees-for-installing-rooftop-solar-systems-in-central-odisha/)
- [IEEFA: residential rooftop solar under PM Surya Ghar](https://ieefa.org/resources/residential-rooftop-solar-grows-under-pm-surya-ghar-yojana-gaps-persist)
- [NREL India GHI/DNI (data.gov)](https://catalog.data.gov/dataset/india-direct-normal-global-horizontal-irradiance-solar-resources)
- [NITI Frontier Tech: digital workflows for rooftop solar](https://frontiertech.niti.gov.in/story/how-digital-workflows-and-data-intelligence-are-accelerating-indias-rooftop-solar-shift/)
