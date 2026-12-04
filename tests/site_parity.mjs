// Runs the website's analysis (site/js/analysis.js) in Node on the published site/data/ files.
// Usage: node tests/site_parity.mjs <points.json>   points: [[lat, lon, r_km], ...]   prints a JSON array of summaries.
// Called by tests/test_site_parity.py, which compares the output with app/site_analysis.py.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const { prepare, analyseArea } = await import(pathToFileURL(join(root, "site", "js", "analysis.js")).href);
const read = (f) => JSON.parse(readFileSync(join(root, "site", "data", f), "utf-8"));
const D = prepare({ meta: read("meta.json"), cells: read("cells.json"), roofs: read("roofs.json"), farms: read("farms.json"),
                    solar: read("solar.json"), subs: read("subs.json"), districts: read("districts.geojson") });
const points = JSON.parse(readFileSync(process.argv[2], "utf-8"));
const out = points.map(([lat, lon, r]) => {
  const a = analyseArea(D, lat, lon, r);
  if (!a.ok) return { ok: false, reason: a.reason };
  return { ok: true, district: a.district, districts_in_circle: a.districts_in_circle, ghi: a.ghi, yield: a.yield_kwh_per_kwp,
           n_cells: a.cells.length, roofs: a.roofs, home: a.home, big: a.big.length, big_free: a.big_free,
           big_kwp: a.big.reduce((s, b) => s + b.kwp, 0), osm: a.osm.length, farm: a.farm,
           substation_km: a.substation ? a.substation.dist_km : null };
});
process.stdout.write(JSON.stringify(out));
