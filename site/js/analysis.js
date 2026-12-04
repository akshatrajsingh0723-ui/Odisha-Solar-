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

/** OSM-mapped solar within rKm of a point: {panels, plants}. */
export function solarNear(D, lat, lon, rKm) {
  let panels = 0, plants = 0;
  for (const s of D.solar) if (haversineKm(lat, lon, s.lat, s.lon) <= rKm) s.kind === "plant" ? plants++ : panels++;
  return { panels, plants };
}
