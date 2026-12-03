"""Provenance for the solar farm screening layer: dataset licences and the primary documents behind every default.

SOURCES   licence, attribution and notice text for the three datasets (copied into app/data/farm_meta.json by build_farm_data.py)
EVIDENCE  primary documents (URL, saved file under data/raw/docs/, SHA-256, access date) with short verbatim quotes and where
          they are. Every number that the farm tab uses as a default or a benchmark is quoted here.

Check:  python src/farm_sources.py           re-hash every saved document and confirm each quote is in its text
        python src/farm_sources.py --fetch   first download documents that are missing (HTML pages change, so a fresh copy
                                             of a web page may hash differently; the PDFs should match)
Quotes marked "visual" come from scanned pages without a text layer; they were read off the page images and cannot be
machine-checked. Copyright: only short factual quotes are kept; the documents themselves are not redistributed (data/raw
never travels).
"""
from __future__ import annotations

import html
import re
import sys
import unicodedata
from pathlib import Path

DOCS = Path("data/raw/docs")
ACCESSED = "2026-12-04"

SOURCES = {
    "worldcover": {
        "name": "ESA WorldCover 10 m 2021 v200",
        "url": "https://doi.org/10.5281/zenodo.7254221",
        "tiles_url": "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/",
        "licence": "CC BY 4.0",
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by "
                       "ESA WorldCover consortium",
        "citation": "Zanaga, D., Van De Kerchove, R., Daems, D., De Keersmaecker, W., Brockmann, C., Kirches, G., Wevers, J., "
                    "Cartus, O., Santoro, M., Fritz, S., Lesiv, M., Herold, M., Tsendbazar, N.E., Xu, P., Ramoino, F., Arino, O., "
                    "2022. ESA WorldCover 10 m 2021 v200. doi:10.5281/zenodo.7254221.",
        "modification": "10 m classes counted per 100 m equal-area cell, cells joined into patches; no pixel values are redistributed.",
        "accuracy": "Overall accuracy 76.7 ± 0.5 % globally and 82.1 ± 1.0 % for Asia (Product User Manual v2.0, section 6); "
                    "no Odisha-specific figure.",
    },
    "dem": {
        "name": "Copernicus DEM GLO-90 (COG_30 tiles, AWS Open Data, 2021 release)",
        "url": "https://registry.opendata.aws/copernicus-dem/",
        "licence": "Licence for COP-DEM-GLO-90-F Global 90m Full, Free & Open (ESA; CCM data access licence issued 21/02/2025, pp.19-21)",
        "licence_url": "https://dataspace.copernicus.eu/sites/default/files/media/files/2025-06/copernicus_contributing_mission_data_access_v2_cop_dem_licenses.pdf",
        # Art. 6(b), verbatim (licence PDF p.20): required where the data have been adapted or modified
        "notice": "produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 "
                  "provided under COPERNICUS by the European Union and ESA; all rights reserved",
        # Art. 6(c), verbatim (licence PDF p.20): must be added in a licence or legal notice covering the distribution
        "disclaimer": "The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability "
                      "for any use of the Copernicus WorldDEM™-90.",
        "trademarks": "Copernicus is a trade mark owned by the European Union, WorldDEM™ is a trade mark owned by Airbus Defence "
                      "and Space GmbH.",
        "note": "A Digital Surface Model: includes buildings, infrastructure and vegetation, so slope near tree lines and villages "
                "is the slope of the canopy or roofs. The INFO/eula_F.pdf inside each AWS tile folder is the GLO-30-R / EEA-10-R "
                "licence, not GLO-90-F (recorded as a mismatch; the GLO-90-F licence governs GLO-90).",
    },
    "osm": {
        "name": "OpenStreetMap",
        "licence": "ODbL 1.0",
        "licence_url": "https://opendatacommons.org/licenses/odbl/1-0/",
        "attribution": "© OpenStreetMap contributors",
        "copyright_url": "https://www.openstreetmap.org/copyright",
        "service": "Overpass API, overpass-api.de (FOSSGIS): four one-off queries saved to dated files; the operator's terms "
                   "prohibit mass downloading, so refresh rarely or use a regional extract instead.",
    },
    "farm_csv": {
        "licence": "ODbL 1.0 (the patches are shaped and flagged with OpenStreetMap data)",
        "contains": "Adapted data from ESA WorldCover 2021 (CC BY 4.0; attribution above) and Copernicus DEM GLO-90 (notice and "
                    "disclaimer above); OpenStreetMap substations, power lines, water, protected areas and solar plants (ODbL 1.0).",
        "columns": {
            "worldcover": ["lat", "lon", "xmin", "ymin", "xmax", "ymax", "area_ha", "footprint_ha", "share_shrub_pct",
                           "share_grass_pct", "share_bare_pct", "share_crop_pct", "share_excluded_pct"],
            "copernicus_dem": ["slope_mean_pct", "slope_p90_pct"],
            "openstreetmap": ["dist_substation_km", "substation_kv", "dist_line_km", "in_protected", "dist_solar_plant_km"],
            "datameet_census_2011_boundaries": ["district"],
        },
        "caveat": "Reading of the licences, not legal advice: CC BY 4.0 s.3(a)(4) lets adapted material carry another licence "
                  "that does not stop recipients complying with CC BY; ODbL s.4.4(d) forbids adding incompatible contents. "
                  "OSMF has not ruled on this combination.",
    },
}


def q(text: str, where: str, supports: str, visual: bool = False) -> dict:
    return {"text": text, "location": where, "supports": supports, **({"visual": True} if visual else {})}


EVIDENCE = [
    {"key": "pm_kusum_2024", "title": "Comprehensive guidelines for implementation of PM-KUSUM Scheme (MNRE Order 32/645/2017-SPV, 17.01.2024)",
     "publisher": "MNRE", "date": "2024-01-17",
     "url": "https://apipmk.mnre.gov.in/api/Master_Document_Landing/SliderImage?docid=115&docspid=41",
     "file": "pmkusum_comprehensive_guidelines_2024-01-17_2026-12-04.pdf",
     "sha256": "0993f5b01b355958f34089a9975986a454441be93ff9c3204973a44ce8c2d694",
     "quotes": [
         q("These consolidated guidelines subsume all the previously issued amendments from time to time.", "PDF p.2, s.3",
           "the 2024 text is the operative one"),
         q("Decentralized Ground/ Stilt Mounted Grid Connected Solar or other Renewable Energy based Power Plants by farmers on "
           "their land", "PDF p.3, s.4.1(i)", "how the 2024 text describes Component A plants (no land-type list in the text layer)"),
         q("of capacity of 500 kW to 2 MW will be setup by Renewable Power Generator (RPG).", "PDF p.3, s.4.1(ii)",
           "Component A plant size 0.5-2 MW"),
         q("The REPP will be preferably installed within five km radius of the sub-stations", "PDF p.3, s.4.1(iii)",
           "default max_substation_km = 5 (a preference, not a rule)"),
         q("Considering the land required for 1 MW is around 4-5 acres", "PDF p.20, s.6.4.2(iv)(b)",
           "second MNRE land-per-MW figure (1.62-2.02 ha/MW), slider range"),
         q("33/11 kV or 66/11 kV or 110/11 kV sub-station in rural areas", "PDF p.3, s.4.3(i)",
           "the scheme's substations are distribution substations, which OSM rarely maps"),
     ]},
    {"key": "pm_kusum_2019", "title": "Guidelines for Implementation of PM KUSUM Scheme (MNRE OM F.No. 32/645/2017-SPV Division, 22.07.2019)",
     "publisher": "MNRE", "date": "2019-07-22", "url": "https://pmkusum.mnre.gov.in/assets/pdf/KUSUMguidelines.pdf",
     "file": "pmkusum_guidelines_2019_2026-12-04.pdf",
     "sha256": "bfb90a7e328bbba1de09722e449198cae6d7778209fb8bb8e968efef3ac4c699", "quotes": [
         q("The REPP under the scheme would be implemented primarily on Barren / uncultivable land.", "PDF p.4, s.3.I",
           "barren land first (2019 text, superseded in 2024)"),
         q("Agricultural land is also permitted under the scheme provided that solar plants are installed in stilt fashion",
           "PDF p.4, s.3.I", "label open+crop 'agrivoltaic (stilt) only' (2019 text; the 2024 text speaks of 'Ground/ Stilt Mounted' plants)"),
     ]},
    {"key": "pm_kusum_om_2026_03_28", "title": "MNRE OM F.No. 32/645/2017-SPV Division, 28 March 2026: extension of timeline (scanned)",
     "publisher": "MNRE", "date": "2026-03-28",
     "url": "https://apipmk.mnre.gov.in/api/Master_Document_Landing/SliderImage?docid=199&docspid=41",
     "file": "pmkusum_om_extension_timeline_2026-03-28_2026-12-04.jpg", "sha256": "2fd3685d37a898f972304f9fa9266357b802c14594e366813e81ee126a97e39e", "quotes": [
         q("For the completion of the PM KUSUM projects where PPAs/NTPs are signed/issued on or before 31.12.2025 only, it is "
           "decided to provide the extension of timelines till 31.03.2027.", "para 4", "the current scheme takes no new sites",
           visual=True),
         q("the committed liabilities of PM KUSUM will be subsumed under the new scheme, PM KUSUM 2.0, which is in the proposal stage.",
           "para 2", "PM KUSUM 2.0 terms are not yet known", visual=True),
     ]},
    {"key": "pm_kusum_om_2026_11_25", "title": "MNRE OM F.No. 32/54/2018-SPV Division, 25 November 2026: CFA release and financial closure (scanned)",
     "publisher": "MNRE", "date": "2026-11-25",
     "url": "https://apipmk.mnre.gov.in/api/Master_Document_Landing/SliderImage?docid=215&docspid=41",
     "file": "pmkusum_om_cfa_fls_and_financial_closure_2026-11-25_2026-12-04.pdf", "sha256": "be0e13617840467e06e896bf2e94e3b64fe4d12057f69c650784e7a656730f59", "quotes": [
         q("No further extension of the timeline for completion of projects under PM-KUSUM shall be granted beyond 31.03.2027.",
           "PDF p.2, para 3", "PM-KUSUM figures are benchmarks, not an open route", visual=True),
     ]},
    {"key": "pib_2023_land_per_mw", "title": "PIB release 1941142, 20 Jul 2023: MNRE written reply in Lok Sabha",
     "publisher": "PIB / MNRE", "date": "2023-07-20", "url": "https://www.pib.gov.in/PressReleasePage.aspx?PRID=1941142&reg=48&lang=2",
     "file": "pib_mnre_land_per_mw_prid1941142_2026-12-04.html", "sha256": "453ce4e45df058fd566ce1711f15e4f4d660ba418ff90839a5cdb2eeba579f73", "quotes": [
         q("an average of four acres of land is required to set up 1 MW capacity", "press release, 4th paragraph",
           "default ha_per_mw = 1.62 (4 acres x 0.4047 ha)"),
         q("allot barren land free of all encumbrances and not falling under zones such forest, coastal etc.",
           "press release, 7th paragraph", "barren land outside forest and coastal zones is the stated target"),
     ]},
    {"key": "mnre_solar_park_2014", "title": "MNRE No. 30/26/2014-15/NSM, 12 Dec 2014: Scheme for Development of Solar Parks and Ultra Mega Solar Power Projects",
     "publisher": "MNRE", "date": "2014-12-12", "url": "https://mnre.gov.in/static/uploads/2025/08/2c34a0445a0597414a1fb20a879e3913.pdf",
     "file": "mnre_solar_park_scheme_2014-12-12_2026-12-04.pdf", "sha256": "b92e9265cfaa0614239749c9a95a53ed1012996a56a9202d83dd8b1479d3442c", "quotes": [
         q("The park must have at least 5 Acres per MW", "PDF p.7, Annexure s.4",
           "upper end of the land-per-MW slider (2.02 ha/MW; parks of 500 MW and above)"),
     ]},
    {"key": "nrel_2024_supply_curves", "title": "NREL/TP-6A20-87843 (Jan 2024): Solar Photovoltaics and Land-Based Wind Technical Potential and Supply Curves for the Contiguous United States",
     "publisher": "NREL", "date": "2024-01", "url": "https://docs.nlr.gov/docs/fy24osti/87843.pdf",
     "file": "nrel_tp-6a20-87843_2024_solar_supply_curve_2026-12-04.pdf", "sha256": "bbc635b3c6f1fb9333242885251fc8ee027aab87569de016a5fdd4e0701e2d71", "quotes": [
         q("Category Data Set Open Reference Limited Source", "PDF p.20, Table 4 header", "column order of the slope row"),
         q("Terrain Slope exclusion >10% >5%", "PDF p.21, Table 4",
           "default max_slope_pct = 5 (Limited regime); 10 % in the Reference regime"),
     ]},
    {"key": "nrel_2012_technical_potentials", "title": "NREL/TP-6A20-51946 (2012), Lopez et al.: U.S. Renewable Energy Technical Potentials: A GIS-Based Analysis",
     "publisher": "NREL", "date": "2012-07", "url": "https://docs.nlr.gov/docs/fy12osti/51946.pdf",
     "file": "nrel_tp-6a20-51946_lopez_2012_re_technical_potentials_2026-12-04.pdf", "sha256": "37c00312660e4b8a45dbdfbeb3e823229d25ee154c2ae0a9d6b59eaf4a7689a1", "quotes": [
         q("eliminate all areas with slopes greater than or equal to 3%", "PDF p.11", "3 % for rural utility-scale PV"),
     ]},
    {"key": "irena_2021_mauritania", "title": "IRENA (2021): Utility-scale solar and wind areas: Mauritania",
     "publisher": "IRENA", "date": "2021-06",
     "url": "https://www.irena.org/-/media/Files/IRENA/Agency/Publication/2021/Jun/IRENA_utility_solar_wind_Mauritania_2021.pdf",
     "file": "irena_utility_solar_wind_zoning_mauritania_2021_2026-12-04.pdf", "sha256": "b3ecfa7af2b57c7c6146dccc8e44ed20d7b2ccb1743bad81554acd161dad1d31", "quotes": [
         q("should have slope values that are below 11%", "PDF p.10, s.2.1", "11 % for utility PV (IRENA, citing Noorollahi et al. 2016)"),
     ]},
    {"key": "nise_2025_ground_mounted", "title": "NISE (MNRE), Solar PV Potential of India (Ground Mounted), September 2025",
     "publisher": "National Institute of Solar Energy", "date": "2025-09",
     "url": "https://cdnbbsr.s3waas.gov.in/s3716e1b8c6cd17b771da77391355749f3/uploads/2025/09/1759223689.pdf",
     "file": "nise_solar_pv_potential_india_ground_mounted_2025_2026-12-04.pdf", "sha256": "45dc6eeeeeccec07cde6731f855c640abf57fd3a6b46a463f800421753ba904e", "quotes": [
         q("For India, a threshold of slope ≤10° has been adopted.", "PDF p.40", "Indian slope limit: 10 degrees = 17.6 %"),
         q("While flatter terrain (<5°) is ideal", "PDF p.40", "5 degrees = 8.7 %"),
         q("road and substation networks from OSM", "PDF p.40", "NISE also uses OSM substations"),
         q("For this assessment, sites within 10 km of a substation were considered feasible.", "PDF p.50",
           "NISE substation distance 10 km"),
         q("the calculation of SPV capacity takes into account the shadow-free area available for deployment", "PDF p.59",
           "NISE MWp use row spacing (about 0.8 ha/MWp derived for Odisha), so compare areas, not MW"),
         q("25 Odisha 16442.52 1108.22 139.47", "PDF p.60, Table 5 (header on p.59)",
           "benchmark: Odisha feasible wasteland 1,108.22 km2 (method differs; compare area, not MW)"),
     ]},
    {"key": "worldcover_pum", "title": "ESA WorldCover Product User Manual v2.0 (2022-10-24)", "publisher": "ESA WorldCover consortium",
     "date": "2022-10-24", "url": "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PUM_V2.0.pdf",
     "file": "worldcover_pum_v2.0_2026-12-04.pdf", "sha256": "4301a3d95260d88bd4315f43ccf2a12ef74ad391109b9f36e22b6e51d8490107",
     "quotes": [
         q("The WorldCover product is provided free of charge, without restriction of use.", "p.19, s.5.1", "licence CC BY 4.0"),
         q("Publications, models and data products that make use of these datasets must include proper acknowledgement",
           "p.19, s.5.1", "cite the dataset"),
         q("It may also contain uncultivated cropland areas", "p.15, Table 3, class 30",
           "grassland patches can be fallow fields"),
         q("Waste dump deposits and extraction sites are considered as bare.", "p.15, Table 3, class 50",
           "mines and dumps appear as bare open land"),
         q("global overall accuracy of the WorldCover 2021 v200 product is 76.7±0.5", "p.24, s.6", "accuracy caveat"),
         q("Asia 82.1 +/- 1.0", "p.25, table of continental accuracy", "Asia-level accuracy; no Odisha figure exists"),
     ]},
    {"key": "copernicus_glo90_licence", "title": "Licence for COP-DEM-GLO-90-F Global 90m Full, Free & Open (in the CCM data access licence, issued 21/02/2025)",
     "publisher": "ESA", "date": "2025-02-21", "url": SOURCES["dem"]["licence_url"],
     "file": "copernicus_ccm_esa_user_licence_v2_incl_glo90_licence_2026-12-04.pdf", "sha256": "bb4a01dcd7f61acefa81c9ccd76af975e12096158169acf0d7b5c44c26c8701f", "quotes": [
         q("(a) reproduction; (b) distribution; (c) communication to the General Public;", "p.20, Art. 4", "derived products allowed"),
         q("The use rights granted under this licence are free of charge to the User.", "p.20, Art. 5", "free"),
         q("produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided "
           "under COPERNICUS by the European Union and ESA; all rights reserved", "p.20, Art. 6(b)", "notice shown in the tab"),
         q("The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use "
           "of the Copernicus WorldDEM™-90", "p.20, Art. 6(c)", "disclaimer shown in the tab and the download"),
     ]},
    {"key": "copernicus_dem_handbook", "title": "Copernicus DEM Product Handbook v6.1 (09 Oct 2026)", "publisher": "Airbus / ESA",
     "date": "2026-10-09",
     "url": "https://dataspace.copernicus.eu/sites/default/files/media/files/2026-10/geo1988-copernicusdem-spe-002_producthandbook_i6.1.pdf",
     "file": "copernicus_dem_product_handbook_i6.1_2026-12-04.pdf", "sha256": "344f7fb07628a2f8a44d712141245bb54af35dff76ca73cc1f5497616f1614ca", "quotes": [
         q("The Copernicus DEM is a Digital Surface Model (DSM) which represents the surface of the Earth including buildings, "
           "infrastructure and vegetation.", "p.8", "slope is surface slope, not terrain slope"),
     ]},
    {"key": "osm_copyright", "title": "OpenStreetMap: Copyright and License", "publisher": "OpenStreetMap Foundation", "date": "",
     "url": "https://www.openstreetmap.org/copyright", "file": "osm_copyright_2026-12-04.html", "sha256": "befaa25d123c858fbdc267d68b556c2f7913ba7ce67d3f17dee220c4c7100d3c", "quotes": [
         q("If you alter or build upon our data, you may distribute the result only under the same license.",
           "section 'OpenStreetMap licensing'", "farm_patches.csv is released under ODbL 1.0"),
     ]},
    {"key": "fossgis_overpass_terms", "title": "FOSSGIS OSM server usage policy (covers overpass-api.de)", "publisher": "FOSSGIS e.V.",
     "date": "2026-11-24", "url": "https://www.fossgis.de/arbeitsgruppen/osm-server/nutzungsbedingungen/",
     "file": "fossgis_osm_server_usage_policy_2026-12-04.html", "sha256": "3f5f1a11393289f5c2391a40ebe8ea853877b6fab9691c9050459a022ba9ddcf", "quotes": [
         q("Mass downloading of data is prohibited.", "English version", "only a few one-off queries were made"),
     ]},
    {"key": "odisha_re_policy_2022", "title": "Odisha Renewable Energy Policy 2022 (Odisha Gazette Extraordinary No. 3354, 30 Nov 2022)",
     "publisher": "Energy Department, Government of Odisha", "date": "2022-11-30",
     "url": "https://energy.odisha.gov.in/sites/default/files/2023-01/3354-Energy%20dept..pdf",
     "file": "odisha_re_policy_2022_gazette_2026-12-04.pdf", "sha256": "2ddcfdd1c4900a53a8a205eb7c0bd38d3b7e1ec71cd58a05774e371e4b51a7a6", "quotes": [
         q("shall be allotted for the RE projects on priority at the rates specified in the IPR.", "PDF p.8, Part B s.11",
           "government and IDCO land-bank parcels are the state's first route; the app cannot see ownership"),
         q("The land used for development of grid connected RE projects shall be deemed to be converted for Non-Agricultural use.",
           "PDF p.9, Part B s.11", "context for the agrivoltaic basis"),
         q("It is proposed to promote solar parks having minimum capacity of 25 MW", "PDF p.16, s.16.1",
           "solar parks of at least 25 MW (about 40-51 ha at 4-5 acres per MW)"),
     ]},
]


# ---------------- checking ----------------
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", html.unescape(s))
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("­", "")
    return re.sub(r"\s+", " ", s).strip()


def doc_text(path: Path) -> str:
    if path.suffix == ".pdf":
        import pypdf
        return _norm(" ".join((p.extract_text() or "") for p in pypdf.PdfReader(str(path)).pages))
    if path.suffix in (".html", ".htm", ".json", ".txt", ".xml"):
        raw = path.read_text(encoding="utf-8", errors="replace")
        raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
        return _norm(re.sub(r"<[^>]+>", " ", raw))
    return ""


def check(fetch: bool = False) -> list[str]:
    """Re-hash each document and look for each quote (whitespace-insensitive). Returns a list of problems."""
    from farm_common import download, sha256
    problems = []
    for e in EVIDENCE:
        path = DOCS / e["file"]
        if not path.exists():
            if not fetch:
                problems.append(f"{e['key']}: {path} missing (run with --fetch)")
                continue
            download(e["url"], path)
        digest = sha256(path)
        if e["sha256"] and digest != e["sha256"]:
            problems.append(f"{e['key']}: sha256 {digest} != recorded {e['sha256']}")
        text = doc_text(path)
        for qq in e["quotes"]:
            if qq.get("visual"):
                continue
            if _norm(qq["text"]) not in text and _norm(qq["text"]).replace(" ", "") not in text.replace(" ", ""):
                problems.append(f"{e['key']}: quote not found: {qq['text'][:70]!r}")
    return problems


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    probs = check(fetch="--fetch" in sys.argv)
    n = sum(len(e["quotes"]) for e in EVIDENCE)
    nv = sum(1 for e in EVIDENCE for qq in e["quotes"] if qq.get("visual"))
    print(f"{len(EVIDENCE)} documents, {n} quotes ({nv} visual, read off scanned pages)")
    print("\n".join(probs) if probs else "all hashes and machine-readable quotes check out")
    sys.exit(1 if probs else 0)
