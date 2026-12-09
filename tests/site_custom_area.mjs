// Runs the custom-solar-area maths of the website (site/js/analysis.js) in Node.
// Usage: node tests/site_custom_area.mjs <cases.json>   cases: {rings: [[[lat, lon], ...], ...], pairs: [[i, j], ...], district}
// prints {areas, selfx, overlaps, solar}. Called by tests/test_site_parity.py.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const A = await import(pathToFileURL(join(root, "site", "js", "analysis.js")).href);
const read = (f) => JSON.parse(readFileSync(join(root, "site", "data", f), "utf-8"));
const D = A.prepare({ meta: read("meta.json"), cells: read("cells.json"), roofs: read("roofs.json"), farms: read("farms.json"),
                      solar: read("solar.json"), subs: read("subs.json"), districts: read("districts.geojson") });
const c = JSON.parse(readFileSync(process.argv[2], "utf-8"));
process.stdout.write(JSON.stringify({
  areas: c.rings.map((r) => A.polygonAreaM2(r)),
  selfx: c.rings.map((r) => A.ringSelfIntersects(r)),
  overlaps: c.pairs.map(([i, j]) => A.ringsOverlap(c.rings[i], c.rings[j])),
  solar: A.customSolar(D, c.district, 100000),
  outside: A.customSolar(D, "Atlantis", 100000),
  module: A.MODULE,
}));
