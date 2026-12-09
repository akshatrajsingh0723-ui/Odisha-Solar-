// Area analysis for the map website. No DOM code: the browser (app.js) and Node (tests/site_parity.mjs) both import it.
//
// Every per-roof, per-patch and per-district number in site/data/ was written by the app's tested Python
// (src/build_site.py -> app/model.py, app/farms.py, default assumptions). This module only keeps what lies inside a
// circle and adds it up, the same way app/site_analysis.py:analyse_area does. tests/test_site_parity.py checks that the
// two agree for many points.

export const EARTH_R_KM = 6371.0088;          // app/site_analysis.py
const RAD = Math.PI / 180;

export function haversineKm(lat0, lon0, lat, lon) {
  const la0 = lat0 * RAD, la = lat * RAD;
  const a = Math.sin((la - la0) / 2) ** 2 + Math.cos(la0) * Math.cos(la) * Math.sin((lon * RAD - lon0 * RAD) / 2) ** 2;
  return 2 * EARTH_R_KM * Math.asin(Math.sqrt(Math.min(Math.max(a, 0), 1)));
}

// ---------- point in polygon (even-odd ray casting, as site_analysis._ring_contains) ----------
function ringContains(ring, x, y) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}
function polygonContains(poly, x, y) {
  if (!ringContains(poly[0], x, y)) return false;
  for (let h = 1; h < poly.length; h++) if (ringContains(poly[h], x, y)) return false;
  return true;
}
function polysOf(geometry) { return geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates; }

/** Is the point inside a GeoJSON Polygon or MultiPolygon (holes respected)? */
export function geometryContains(geometry, lat, lon) {
  return polysOf(geometry).some((poly) => polygonContains(poly, lon, lat));
}

/** Census-2011 district containing the point, or null outside Odisha (same simplified boundaries as the app). */
export function locateDistrict(geojson, lat, lon) {
  for (const f of geojson.features) {
    for (const poly of polysOf(f.geometry)) {
      const ring = poly[0];
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (const [x, y] of ring) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
      if (!(x0 <= lon && lon <= x1 && y0 <= lat && lat <= y1)) continue;
      if (polygonContains(poly, lon, lat)) return f.properties.district;
    }
  }
  return null;
}

/** Turn the raw JSON files into arrays the analysis can scan quickly. raw: {meta, cells, roofs, farms, solar, subs, districts}. */
export function prepare(raw) {
  const m = raw.meta, g = m.grid, P = m.params, F = m.farm_params;
  const ghi = m.ghi;                                    // by district index
  const c = raw.cells, n = c.id.length;
  const cells = { n, id: Int32Array.from(c.id), d: Uint8Array.from(c.d), cand: Int32Array.from(c.n), home: Int32Array.from(c.h),
                  area: Float64Array.from(c.a), harea: Float64Array.from(c.ha), lat: new Float64Array(n), lon: new Float64Array(n) };
  for (let i = 0; i < n; i++) {
    const id = cells.id[i];
    // cell centre exactly as site_analysis.cells_in_circle computes it: origin + (index + 0.5) * size
    cells.lon[i] = g.lon0 + ((id % 1000) + 0.5) * g.grid_deg;
    cells.lat[i] = g.lat0 + (Math.floor(id / 1000) + 0.5) * g.grid_deg;
  }
  const rows = (t) => t.rows.map((r) => Object.fromEntries(t.cols.map((k, i) => [k, r[i]])));
  return { meta: m, P, F, ghi, grid: g, names: m.districts, cells,
           roofs: rows(raw.roofs), farms: rows(raw.farms), solar: rows(raw.solar), subs: rows(raw.subs),
           geojson: raw.districts };
}

const kwpOf = (P, m2) => m2 * P.usable_fraction / P.m2_per_kwp;                 // model.rooftop_cells / big_roofs
const yieldOf = (P, ghi) => ghi * 365 * P.performance_ratio;                    // kWh per kWp per year (model.compute)

/**
 * Everything the data say about the circle. Returns {ok:false, reason} outside Odisha or for a bad radius.
 * Rooftop and farm numbers are kept separate and never added together.
 */
export function analyseArea(D, lat, lon, rKm) {
  lat = +lat; lon = +lon; rKm = +rKm;
  if (![lat, lon, rKm].every(Number.isFinite) || Math.abs(lat) > 90 || Math.abs(lon) > 180)
    return { ok: false, reason: "Those coordinates are not valid latitude and longitude." };
  if (rKm < 0.5 || rKm > D.meta.max_radius_km)
    return { ok: false, reason: `The radius must be between 0.5 and ${D.meta.max_radius_km} km.` };
  const district = locateDistrict(D.geojson, lat, lon);
  if (district === null)
    return { ok: false, reason: "This point is outside Odisha. The data cover Odisha's 30 districts only." };
  const P = D.P, F = D.F, di = D.names.indexOf(district), ghi = D.ghi[di];

  // rooftop grid cells whose centre is inside the circle (one row per cell and district)
  const dLat = rKm / 111.32 + D.grid.grid_deg, dLon = rKm / (111.32 * Math.max(Math.cos(lat * RAD), 0.1)) + D.grid.grid_deg;
  const C = D.cells, cells = [], inDist = new Set();
  const roofs = { candidates: 0, home: 0, larger: 0, roof_area_m2: 0, home_area_m2: 0, potential_kwp: 0, potential_mwh: 0 };
  for (let i = 0; i < C.n; i++) {
    if (Math.abs(C.lat[i] - lat) > dLat || Math.abs(C.lon[i] - lon) > dLon) continue;
    const dist = haversineKm(lat, lon, C.lat[i], C.lon[i]);
    if (dist > rKm) continue;
    const kwp = kwpOf(P, C.area[i]), mwh = kwp * D.ghi[C.d[i]] * 365 * P.performance_ratio / 1000;
    roofs.candidates += C.cand[i]; roofs.home += C.home[i]; roofs.larger += C.cand[i] - C.home[i];
    roofs.roof_area_m2 += C.area[i]; roofs.home_area_m2 += C.harea[i]; roofs.potential_kwp += kwp; roofs.potential_mwh += mwh;
    inDist.add(D.names[C.d[i]]);
    cells.push({ id: C.id[i], d: C.d[i], lat: C.lat[i], lon: C.lon[i], cand: C.cand[i], home: C.home[i], area: C.area[i], kwp, mwh, dist });
  }
  roofs.potential_mw = roofs.potential_kwp / 1000;
  roofs.potential_gwh = roofs.potential_mwh / 1000;

  // a typical home-size roof here, and the system it could hold (district sunshine, default assumptions)
  const avgHome = roofs.home ? roofs.home_area_m2 / roofs.home : null;
  const homeKw = avgHome === null ? null : kwpOf(P, avgHome);
  const home = { avg_roof_m2: avgHome, system_kw: homeKw, kwh_year: homeKw === null ? null : homeKw * yieldOf(P, ghi) };

  const within = (rows) => rows.map((r) => ({ ...r, dist: haversineKm(lat, lon, r.lat, r.lon) })).filter((r) => r.dist <= rKm);
  const big = within(D.roofs).sort((a, b) => b.a - a.a)
    .map((b) => ({ ...b, kwp: kwpOf(P, b.a), mwh: kwpOf(P, b.a) * D.ghi[b.d] * 365 * P.performance_ratio / 1000 }));
  const osm = within(D.solar);

  // farm patches of the default land basis whose centre is inside; "ok" = passes the default screening
  const farmsAll = within(D.farms).sort((a, b) => b.ha - a.ha).map((f) => {
    const mw = f.ha / F.ha_per_mw;
    return { ...f, mw, gwh: mw * D.ghi[f.d] * 365 * P.performance_ratio / 1000 };
  });
  const farmsOk = farmsAll.filter((f) => f.ok);
  const sum = (rows, k) => rows.reduce((s, r) => s + r[k], 0);
  const farm = { patches_any: farmsAll.length, area_any_ha: sum(farmsAll, "ha"), patches: farmsOk.length,
                 area_ha: sum(farmsOk, "ha"), mw: sum(farmsOk, "mw"), gwh: sum(farmsOk, "gwh") };

  let substation = null;
  for (const s of D.subs) {
    const d = haversineKm(lat, lon, s.lat, s.lon);
    if (!substation || d < substation.dist_km) substation = { dist_km: d, name: s.name, kv: s.kv, lat: s.lat, lon: s.lon };
  }
  return { ok: true, lat, lon, r_km: rKm, district, district_index: di, districts_in_circle: [...inDist].sort(),
           circle_km2: Math.PI * rKm ** 2, ghi, yield_kwh_per_kwp: yieldOf(P, ghi),
           roofs, home, cells, big, big_free: big.filter((b) => !b.k).length, osm,
           farm, farms: farmsOk, farms_all: farmsAll, substation };
}

/**
 * Everything the data hold for one whole district (double-click on the map): its rooftop grid cells, listed large roofs,
 * open-land farm patches and mapped solar. Per-item numbers are worked out exactly as in analyseArea. The totals equal
 * the district's row in districts.json (written by Python); tests/test_site_parity.py checks that for all 30 districts.
 * Rooftop and farm numbers are kept separate and never added together.
 */
export function analyseDistrict(D, district) {
  const di = D.names.indexOf(district);
  if (di < 0) return { ok: false, reason: `${district} is not one of Odisha's 30 districts.` };
  const P = D.P, F = D.F, ghi = D.ghi[di], C = D.cells, cells = [];
  const roofs = { candidates: 0, home: 0, larger: 0, roof_area_m2: 0, home_area_m2: 0, potential_kwp: 0, potential_mwh: 0 };
  for (let i = 0; i < C.n; i++) {
    if (C.d[i] !== di) continue;
    const kwp = kwpOf(P, C.area[i]), mwh = kwp * ghi * 365 * P.performance_ratio / 1000;
    roofs.candidates += C.cand[i]; roofs.home += C.home[i]; roofs.larger += C.cand[i] - C.home[i];
    roofs.roof_area_m2 += C.area[i]; roofs.home_area_m2 += C.harea[i]; roofs.potential_kwp += kwp; roofs.potential_mwh += mwh;
    cells.push({ id: C.id[i], d: di, lat: C.lat[i], lon: C.lon[i], cand: C.cand[i], home: C.home[i], area: C.area[i], kwp, mwh });
  }
  roofs.potential_mw = roofs.potential_kwp / 1000;
  roofs.potential_gwh = roofs.potential_mwh / 1000;
  const avgHome = roofs.home ? roofs.home_area_m2 / roofs.home : null;
  const homeKw = avgHome === null ? null : kwpOf(P, avgHome);
  const home = { avg_roof_m2: avgHome, system_kw: homeKw, kwh_year: homeKw === null ? null : homeKw * yieldOf(P, ghi) };

  const big = D.roofs.filter((b) => b.d === di).sort((a, b) => b.a - a.a)
    .map((b) => ({ ...b, kwp: kwpOf(P, b.a), mwh: kwpOf(P, b.a) * ghi * 365 * P.performance_ratio / 1000 }));
  const osm = D.solar.filter((s) => s.d === di);
  const farmsAll = D.farms.filter((f) => f.d === di).sort((a, b) => b.ha - a.ha).map((f) => {
    const mw = f.ha / F.ha_per_mw;
    return { ...f, mw, gwh: mw * ghi * 365 * P.performance_ratio / 1000 };
  });
  const farmsOk = farmsAll.filter((f) => f.ok);
  const sum = (rows, k) => rows.reduce((s, r) => s + r[k], 0);
  const farm = { patches_any: farmsAll.length, area_any_ha: sum(farmsAll, "ha"), patches: farmsOk.length,
                 area_ha: sum(farmsOk, "ha"), mw: sum(farmsOk, "mw"), gwh: sum(farmsOk, "gwh") };
  return { ok: true, district, district_index: di, ghi, yield_kwh_per_kwp: yieldOf(P, ghi),
           roofs, home, cells, big, big_free: big.filter((b) => !b.k).length,
           osm, osm_panels: osm.filter((s) => s.kind !== "plant").length, osm_plants: osm.filter((s) => s.kind === "plant").length,
           farm, farms: farmsOk, farms_all: farmsAll };
}

// ---------- custom solar area (shapes the user draws on the map) ----------

/** Area of a polygon on the sphere in m² (spherical excess, mean Earth radius as haversineKm). ring: [[lat, lon], ...], open. */
export function polygonAreaM2(ring) {
  let s = 0;
  for (let i = 0, n = ring.length; i < n; i++) {
    const [la1, lo1] = ring[i], [la2, lo2] = ring[(i + 1) % n];
    s += (lo2 - lo1) * RAD * (2 + Math.sin(la1 * RAD) + Math.sin(la2 * RAD));
  }
  return Math.abs(s * (EARTH_R_KM * 1000) ** 2 / 2);
}

const orient = (a, b, c) => Math.sign((b[1] - a[1]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[1] - a[1]));
/** Do segments p1-p2 and q1-q2 cross (touching at an end does not count)? Points are [lat, lon]. */
function segmentsCross(p1, p2, q1, q2) {
  const o1 = orient(p1, p2, q1), o2 = orient(p1, p2, q2), o3 = orient(q1, q2, p1), o4 = orient(q1, q2, p2);
  return o1 * o2 < 0 && o3 * o4 < 0;
}
/** A free shape whose edges cross itself has no meaningful area. */
export function ringSelfIntersects(ring) {
  const n = ring.length;
  for (let i = 0; i < n; i++) {
    for (let j = i + 2; j < n; j++) {
      if (i === 0 && j === n - 1) continue;   // neighbours through the closing edge
      if (segmentsCross(ring[i], ring[(i + 1) % n], ring[j], ring[(j + 1) % n])) return true;
    }
  }
  return false;
}
const ringHas = (ring, [lat, lon]) => ringContains(ring.map(([la, lo]) => [lo, la]), lon, lat);
/** Do two drawn shapes share any land? (Overlapping land would be counted twice.) */
export function ringsOverlap(a, b) {
  for (let i = 0; i < a.length; i++)
    for (let j = 0; j < b.length; j++)
      if (segmentsCross(a[i], a[(i + 1) % a.length], b[j], b[(j + 1) % b.length])) return true;
  return ringHas(b, a[0]) || ringHas(a, b[0]);
}

/**
 * The module used to turn capacity into panel area: 540 Wp, 2.278 m x 1.134 m. Same module as the 6 Dec 2026 home-solar data
 * (homes_meta.json -> layout_sources: Vikram Solar PARADEA 540-565 Wp DCR datasheet). An assumption shown to the user.
 */
export const MODULE = { wp: 540, length_m: 2.278, width_m: 1.134 };
/**
 * A drawn piece of land as a ground-mounted solar plant, with the farm screening's own assumptions: capacity from the land
 * (F.ha_per_mw, MNRE), yearly kWh from the district's sunshine (NASA POWER) x 365 x performance ratio, as farm patches.
 */
export function customSolar(D, district, areaM2) {
  const di = D.names.indexOf(district);
  if (di < 0) return { ok: false, reason: "This shape is outside Odisha." };
  const ha = areaM2 / 1e4, mw = ha / D.F.ha_per_mw, kwp = mw * 1000, y = yieldOf(D.P, D.ghi[di]);
  const modules = Math.floor(kwp * 1000 / MODULE.wp);
  return { ok: true, district, area_m2: areaM2, ha, mw, kwp, modules, panel_m2: modules * MODULE.length_m * MODULE.width_m,
           yield_kwh_per_kwp: y, kwh_year: kwp * y };
}

/** OSM-mapped solar within rKm of a point: {panels, plants}. */
export function solarNear(D, lat, lon, rKm) {
  let panels = 0, plants = 0;
  for (const s of D.solar) if (haversineKm(lat, lon, s.lat, s.lon) <= rKm) s.kind === "plant" ? plants++ : panels++;
  return { panels, plants };
}
