// Runs the website's whole-district view (site/js/analysis.js analyseDistrict) in Node for every district.
// Usage: node tests/site_district.mjs   prints {district: summary}. Called by tests/test_site_parity.py, which compares the
// totals with site/data/districts.json (written by Python from app/model.py and app/farms.py).
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const { prepare, analyseDistrict } = await import(pathToFileURL(join(root, "site", "js", "analysis.js")).href);
const read = (f) => JSON.parse(readFileSync(join(root, "site", "data", f), "utf-8"));
const D = prepare({ meta: read("meta.json"), cells: read("cells.json"), roofs: read("roofs.json"), farms: read("farms.json"),
                    solar: read("solar.json"), subs: read("subs.json"), districts: read("districts.geojson") });
const out = {};
for (const name of D.names) {
  const a = analyseDistrict(D, name);
  out[name] = { ok: a.ok, candidates: a.roofs.candidates, home: a.roofs.home, potential_mw: a.roofs.potential_mw,
                potential_gwh: a.roofs.potential_gwh, big: a.big.length, big_free: a.big_free,
                farm_patches: a.farm.patches, farm_patches_all: a.farm.patches_any, farm_ha: a.farm.area_ha,
                farm_mw: a.farm.mw, farm_gwh: a.farm.gwh, osm_panels: a.osm_panels, osm_plants: a.osm_plants,
                n_cells: a.cells.length };
}
out.__bad = analyseDistrict(D, "Atlantis");
process.stdout.write(JSON.stringify(out));
