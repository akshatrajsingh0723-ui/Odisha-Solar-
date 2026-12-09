// Odisha Solar Map: the page. Data: site/data/ (src/build_site.py). Sums inside a circle: analysis.js (tested against Python).
import { prepare, analyseArea, analyseDistrict, locateDistrict, geometryContains, polygonAreaM2, ringSelfIntersects, ringsOverlap, customSolar, MODULE } from "./analysis.js";
import { initReview, toCSV, download } from "./review.js";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nf = (d = 0) => new Intl.NumberFormat("en-IN", { maximumFractionDigits: d, minimumFractionDigits: 0 });
const num = (x, d = 0) => (x === null || x === undefined || !Number.isFinite(+x) ? "–" : nf(d).format(+x));
const pct = (x, d = 1) => (x === null || x === undefined ? "–" : `${num(x, d)}%`);
/** Energy in kWh, in Indian units (lakh = 1e5, crore = 1e7). */
function kwh(x) {
  if (!Number.isFinite(x)) return "–";
  if (x >= 1e7) return `${num(x / 1e7, 2)} crore kWh`;
  if (x >= 1e5) return `${num(x / 1e5, 2)} lakh kWh`;
  return `${num(x, 0)} kWh`;
}
const dateTxt = (iso) => (iso ? new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "");
const wide = () => window.innerWidth > 760;

const BOUNDS = [[17.75, 81.35], [22.6, 87.55]];
const CLICK_DELAY = 260;                       // ms: a double-click must not also drop a pin
const state = { base: null, D: null, heavy: null, pin: null, radius: 5, mode: null, result: null, selected: null, sheet: null,
                clickTimer: null, touched: false, review: false, dview: null, dviewToken: 0, draw: null, custom: null };

// ---------------------------------------------------------------- theme
const savedTheme = (() => { try { return localStorage.getItem("osm-theme"); } catch { return null; } })();
if (savedTheme === "light") document.documentElement.dataset.theme = "light";
$("t-theme").addEventListener("click", () => {
  const t = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("osm-theme", t); } catch { /* private mode */ }
  restyleDistricts();
});
const cssVar = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

// ---------------------------------------------------------------- map (SVG layers only: a canvas would block hover on the layers below it)
const map = L.map("map", { zoomControl: false, doubleClickZoom: false, minZoom: 6, maxZoom: 18, zoomSnap: 0.25, wheelPxPerZoomLevel: 90,
                           maxBounds: [[14.5, 78], [25.5, 91]], maxBoundsViscosity: 0.8 });
map.fitBounds(BOUNDS, { padding: [10, 10] });
L.control.zoom({ position: "bottomright" }).addTo(map);
map.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener">Leaflet</a>');
for (const [name, z] of [["districts", 410], ["analysis", 430], ["solar", 450], ["cities", 460], ["pin", 640]]) map.createPane(name).style.zIndex = z;

const OSM_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors';
// OpenStreetMap's standard tiles (tile usage policy: attribution, no bulk download), darkened with a CSS filter in the dark theme.
// CARTO's raster basemaps now answer "API key required", so they are not used.
const baseMap = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, className: "base-osm", attribution: OSM_ATTR });
const baseSat = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
  { maxZoom: 19, attribution: "Imagery &copy; Esri, Maxar, Earthstar Geographics and the GIS user community" });
baseMap.addTo(map);
map.attributionControl.addAttribution("Data: OpenStreetMap (ODbL) · Google-Microsoft Open Buildings by VIDA (ODbL) · ESA WorldCover 2021 (CC BY 4.0) · Copernicus DEM · NASA POWER · DataMeet (CC BY 4.0)");

// ---------------------------------------------------------------- small UI helpers
let toastTimer = null;
function toast(msg, ms = 3200) {
  const t = $("toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("show"), ms);
}
function firstUse() { if (!state.touched) { state.touched = true; $("hint").classList.add("gone"); } }
const tip = () => ({ className: "tip", direction: "top", offset: [0, -6], opacity: 1 });

function openSheet(kind, kicker, title, html) {
  // one panel at a time: a new panel ends the drawing tool and the district view unless it belongs to them
  if (kind !== "custom" && (state.draw || state.custom)) { endDraw(false); clearCustom(); }
  if (kind !== "district" && kind !== "custom" && state.dview) clearDistrictView();
  setLayers(false);
  $("sheet").classList.remove("tucked");
  state.sheet = kind;
  $("sh-kicker").textContent = kicker; $("sh-title").innerHTML = title; $("sh-body").innerHTML = html;
  const s = $("sheet"); s.hidden = false; s.style.animation = "none"; void s.offsetWidth; s.style.animation = "";
  $("sh-body").scrollTop = 0;
  toolsOn(kind);
}
function toolsOn(kind) {
  $("t-state").classList.toggle("on", kind === "state"); $("t-about").classList.toggle("on", kind === "about");
  $("t-review").classList.toggle("on", kind === "review");
}
/**
 * The layers panel and the side panel share the top-right corner, so only one shows at a time. Opening Layers closes the
 * Odisha and About panels; a panel holding work (analysis, district, your drawn area, review) is tucked away instead and
 * comes back when Layers closes.
 */
function setLayers(open) {
  const p = $("layers"), s = $("sheet");
  if (open === !p.hidden) return;
  p.hidden = !open; $("t-layers").setAttribute("aria-expanded", String(open));
  if (open && state.sheet) {
    if (state.sheet === "state" || state.sheet === "about") closeSheet();
    else { s.classList.add("tucked"); toolsOn(null); }
  } else if (!open && s.classList.contains("tucked")) { s.classList.remove("tucked"); toolsOn(state.sheet); }
}
/** Close the panel and clear what it was about (selection, pin, analysis), so nothing stays on the map. */
function closeSheet() {
  if (state.sheet === "review" && review) review.exit();
  $("sheet").hidden = true; $("sheet").classList.remove("tucked"); state.sheet = null;
  toolsOn(null);
  if (state.draw) endDraw(false);
  selectDistrict(null); showStateOutline(false); clearAnalysis(); clearPin(); clearDistrictView(); clearCustom();
}
$("sh-close").addEventListener("click", closeSheet);

// ---------------------------------------------------------------- data
const getJSON = (f) => fetch(`data/${f}`).then((r) => { if (!r.ok) throw new Error(`${f}: HTTP ${r.status}`); return r.json(); });

async function loadBase() {
  const [meta, districts, geo, odisha, solar, cities, solarGeom] = await Promise.all(
    ["meta.json", "districts.json", "districts.geojson", "odisha.geojson", "solar.json", "cities.json", "solar_geom.json"].map(getJSON));
  state.base = { meta, districts, geo, odisha, solar, cities, solarGeom };
}
function loadHeavy() {
  if (!state.heavy) {
    state.heavy = Promise.all(["cells.json", "roofs.json", "farms.json", "subs.json", "review.json"].map(getJSON)).then(([cells, roofs, farms, subs, review]) => {
      const b = state.base;
      state.D = prepare({ meta: b.meta, cells, roofs, farms, solar: b.solar, subs, districts: b.geo });
      state.hideCfg = review.roof_exclusions;
      return state.D;
    }).catch((err) => { state.heavy = null; throw err; });
  }
  return state.heavy;
}

// ---------------------------------------------------------------- layers: districts, state outline
let districtLayer = null, odishaLayer = null;
const distStyle = () => ({ color: cssVar("--dist-line"), weight: 1.1, fillColor: "#000", fillOpacity: 0 });
const hoverStyle = () => ({ color: cssVar("--dist-hover"), weight: 2.4, fillColor: "#f5b83d", fillOpacity: 0.04 });
const selStyle = () => ({ color: cssVar("--dist-hover"), weight: 3, fillColor: "#f5b83d", fillOpacity: 0.05 });
function restyleDistricts() {
  if (!districtLayer) return;
  districtLayer.eachLayer((l) => l.setStyle(l.feature.properties.district === state.selected ? selStyle() : distStyle()));
}
function selectDistrict(name) {
  state.selected = name;
  restyleDistricts();
  if (name) districtLayer.eachLayer((l) => { if (l.feature.properties.district === name) l.bringToFront(); });
}
function showStateOutline(on) {
  if (!odishaLayer) return;
  odishaLayer.setStyle(on ? { opacity: 1, weight: 3.5, fillOpacity: 0.06 } : { opacity: 0, weight: 0, fillOpacity: 0 });
}

function drawDistricts() {
  const { geo, districts, odisha } = state.base;
  // dim everything outside Odisha: a world-sized polygon with Odisha's outline as holes
  const holes = [];
  for (const f of odisha.features || [odisha]) {
    const polys = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates;
    for (const p of polys) holes.push(p[0].map(([x, y]) => [y, x]));
  }
  L.polygon([[[-89, -179], [-89, 179], [89, 179], [89, -179]], ...holes],
    { pane: "districts", interactive: false, stroke: false, fillColor: "#000", fillOpacity: 0.38, className: "outside-mask" }).addTo(map);
  odishaLayer = L.geoJSON(odisha, { pane: "districts", interactive: false,
    style: { color: "#f5b83d", weight: 0, opacity: 0, fillColor: "#f5b83d", fillOpacity: 0 } }).addTo(map);
  districtLayer = L.geoJSON(geo, {
    pane: "districts",
    style: distStyle,
    onEachFeature: (f, layer) => {
      const name = f.properties.district, d = districts[name];
      layer.bindTooltip(`<div class="tt">${esc(name)}</div><div class="ts">Double-click: all solar in the district · click: coordinates · ${esc(d.tier)} priority (#${d.rank} of 30)</div>`,
        { ...tip(), sticky: true });
      layer.on("mouseover", () => { if (name !== state.selected) layer.setStyle(hoverStyle()); });
      layer.on("mouseout", () => { if (name !== state.selected) layer.setStyle(distStyle()); });
    },
  }).addTo(map);
}

// ---------------------------------------------------------------- layers: mapped solar (OSM), cities, substations
const PLANT_SVG = `<svg viewBox="0 0 28 28" width="26" height="26"><rect x="1" y="1" width="26" height="26" rx="7" fill="#0d1b33" stroke="#3aa0ff" stroke-width="2"/>
<path d="M6 19l3-10h13l-3 10z" fill="#3aa0ff"/><path d="M10.3 14h10.4M14 9l-2 10M18 9l-2 10" stroke="#0d1b33" stroke-width="1.3"/>
<path d="M12 19v4M17 19v4" stroke="#3aa0ff" stroke-width="1.6"/></svg>`;
const plantIcon = L.divIcon({ className: "plant-ic", html: PLANT_SVG, iconSize: [26, 26], iconAnchor: [13, 13] });
let solarLayer = null, cityLayer = null, subsLayer = null, review = null;

const osmLink = (s) => `https://www.openstreetmap.org/${s.type}/${s.id}`;
const POS_NOTE = { o: "Point inside the feature's own OpenStreetMap outline.",
                   b: "OpenStreetMap gives no outline, so this is the middle of its bounding box: it can sit beside the panels.",
                   h: "Position corrected by hand on satellite imagery (see the corrections file)." };
const solarMarkers = new Map();   // "type/id" -> {row, marker, outline}
let solarOutlines = null;
const outlineByKey = new Map();   // "type/id" -> outline layer

// ---- double-click on a solar farm (mapped plant or panel array, or a candidate site) zooms IN to it, never out
/** The mapped solar feature whose outline is under the point (only while the solar layer is shown), or null. */
function solarOutlineAt(lat, lon) {
  if (!solarLayer || !map.hasLayer(solarLayer)) return null;
  const ll = L.latLng(lat, lon);
  let hit = null;
  solarOutlines.eachLayer((l) => {
    if (!hit && l.getBounds().contains(ll) && geometryContains(l.feature.geometry, lat, lon))
      hit = solarMarkers.get(`${l.feature.properties.type}/${l.feature.properties.id}`)?.row || null;
  });
  return hit;
}
/** Outline bounds of a mapped feature; a plant mapped as several polygons gets the bounds of all its parts. */
function solarBounds(row) {
  const rows = row.kind === "plant" && row.site != null
    ? [...solarMarkers.values()].map((o) => o.row).filter((r) => r.kind === "plant" && r.site === row.site) : [row];
  let b = null;
  for (const r of rows) {
    const l = outlineByKey.get(`${r.type}/${r.id}`);
    if (!l) continue;
    const lb = l.getBounds();
    b = b ? b.extend(lb) : L.latLngBounds(lb.getSouthWest(), lb.getNorthEast());   // a copy: extend() changes the object
  }
  return b || L.latLng(row.lat, row.lon).toBounds(200);
}
const farmBounds = (f) => L.latLngBounds([[f.y0, f.x0], [f.y1, f.x1]]);
const FIT_PAD = () => ({ paddingTopLeft: L.point(40, 80), paddingBottomRight: L.point(wide() ? 480 : 40, wide() ? 40 : window.innerHeight * 0.45) });
/** Is the map already zoomed in to these bounds (as far as fitting them allows)? */
function isFramed(bounds) {
  const p = FIT_PAD(), fit = Math.min(map.getBoundsZoom(bounds, false, p.paddingTopLeft.add(p.paddingBottomRight)), 17);
  return map.getZoom() >= fit - 0.25 && map.getBounds().contains(bounds.getCenter());
}
/** Zoom in to a solar farm: fit it first; once it is framed, each double-click goes one step closer around the click. */
function zoomInOn(bounds, latlng) {
  if (!isFramed(bounds)) map.flyToBounds(bounds, { ...FIT_PAD(), maxZoom: 17, duration: 0.7 });
  else map.flyTo(latlng, Math.min(map.getZoom() + 1, map.getMaxZoom()), { duration: 0.4 });
}
function drawSolar() {
  const { solar, meta, solarGeom } = state.base, names = meta.districts;
  const rows = solar.rows.map((r) => Object.fromEntries(solar.cols.map((k, i) => [k, r[i]])));
  const bySite = new Map();
  for (const s of rows) if (s.kind === "plant" && s.site != null) bySite.set(s.site, [...(bySite.get(s.site) || []), s]);
  solarLayer = L.layerGroup();
  // outlines first (below the icons): the real shape of each plant or panel array, from OpenStreetMap
  const kindOf = new Map(rows.map((s) => [`${s.type}/${s.id}`, s.kind]));
  solarOutlines = L.geoJSON(solarGeom, {
    pane: "solar", interactive: false,
    style: (f) => (kindOf.get(`${f.properties.type}/${f.properties.id}`) === "plant"
      ? { color: "#3aa0ff", weight: 1.6, fillColor: "#3aa0ff", fillOpacity: 0.18, className: "solar-outline" }
      : { color: "#7cc4ff", weight: 1, fillColor: "#3aa0ff", fillOpacity: 0.35, className: "solar-outline" }),
  });
  solarLayer.addLayer(solarOutlines);
  solarOutlines.eachLayer((l) => outlineByKey.set(`${l.feature.properties.type}/${l.feature.properties.id}`, l));
  for (const s of rows) {
    const site = s.kind === "plant" && s.site != null ? bySite.get(s.site) : null;
    const parts = site ? site.length : 1;
    const label = s.kind === "plant" ? "Solar plant" : "Solar panels";
    const size = s.m2 ? ` · ${s.m2 >= 1e4 ? num(s.m2 / 1e4, 1) + " ha" : num(s.m2) + " m²"} outline` : "";
    const html = `<div class="tt">${label}${s.name ? ": " + esc(s.name) : ""}</div><div class="ts">${esc(names[s.d])}${size}${parts > 1 ? ` · mapped as ${parts} parts` : ""} · OpenStreetMap · click for link</div>`;
    const popup = `<b>${label}</b>${s.name ? "<br>" + esc(s.name) : ""}<br><span class="note">${esc(names[s.d])} district · ${s.lat.toFixed(5)}, ${s.lon.toFixed(5)}${size}</span>
      <br><span class="note">${esc(POS_NOTE[s.pos] || "")}</span><br>
      ${s.type === "manual" ? "" : `<a href="${osmLink(s)}" target="_blank" rel="noopener">Open in OpenStreetMap ↗</a>`}`;
    // one icon per plant site: a plant mapped as several polygons gets its icon on the largest part only
    if (site && parts > 1 && s !== site.reduce((a, b) => ((b.m2 || 0) > (a.m2 || 0) ? b : a))) {
      solarMarkers.set(`${s.type}/${s.id}`, { row: s, marker: null });
      continue;
    }
    const m = s.kind === "plant"
      ? L.marker([s.lat, s.lon], { icon: plantIcon, pane: "solar", riseOnHover: true, keyboard: false })
      : L.circleMarker([s.lat, s.lon], { pane: "solar", bubblingMouseEvents: false, radius: 4.5, weight: 1.5, color: "#bfe0ff",
                                         fillColor: "#3aa0ff", fillOpacity: 1, className: "solar-dot" });
    m.bindTooltip(html, tip()).bindPopup(popup);
    m.on("dblclick", (e) => {
      L.DomEvent.stopPropagation(e);
      clearTimeout(state.clickTimer);
      if (state.review || state.draw) return;
      zoomInOn(solarBounds(s), e.latlng);
    });
    m.feature = { kind: s.kind, type: s.type, id: s.id };
    solarMarkers.set(`${s.type}/${s.id}`, { row: s, marker: m });
    solarLayer.addLayer(m);
  }
  solarLayer.addTo(map);
}

function drawCities() {
  const { cities, districts, meta } = state.base, names = meta.districts, tr = meta.state.tracker;
  cityLayer = L.layerGroup();
  for (const r of cities.rows) {
    const [name, , lat, lon, kind, d, panels, plants] = r, dn = names[d], dd = districts[dn];
    const mapped = panels + plants;
    const html = `<div class="tt">${esc(name)} <span class="ts">${kind} · ${esc(dn)}</span></div>
      <div><span class="tsolar">${mapped}</span> solar ${mapped === 1 ? "site" : "sites"} mapped within ${meta.city_radius_km} km
        <span class="ts">(${panels} panel ${panels === 1 ? "array" : "arrays"}, ${plants} ${plants === 1 ? "plant" : "plants"}; OpenStreetMap)</span></div>
      <div style="margin-top:4px"><span class="tn">${num(dd.installs)}</span> rooftop systems installed in <b>${esc(dn)} district</b></div>
      <div class="ts">PM Surya Ghar tracker, ${dateTxt(tr.as_on)}. Counts per city are not published, so this is the district total.</div>`;
    const m = L.circleMarker([lat, lon], { pane: "cities", bubblingMouseEvents: false, radius: kind === "city" ? 5.5 : 3.8, weight: 2,
                                           color: "#1b2436", fillColor: "#ffffff", fillOpacity: 1 });
    m.bindTooltip(html, tip());
    pinnable(m, lat, lon, `${name} (${kind}, ${dn})`);
    m.feature = { name, kind };
    cityLayer.addLayer(m);
    if (kind === "city") {
      cityLayer.addLayer(L.marker([lat, lon], { pane: "cities", interactive: false, keyboard: false,
        icon: L.divIcon({ className: "city-label", html: `<span style="position:relative;left:9px;top:-8px;white-space:nowrap">${esc(name)}</span>`, iconSize: [0, 0] }) }));
    }
  }
  cityLayer.addTo(map);
}

async function drawSubs(on) {
  if (!on) { if (subsLayer) map.removeLayer(subsLayer); return; }
  const D = await loadHeavy();
  if (!subsLayer) {
    subsLayer = L.layerGroup(D.subs.map((s) => L.circleMarker([s.lat, s.lon], { pane: "solar", bubblingMouseEvents: false, radius: 3, weight: 1,
                                                                                color: "#ffd84d", fillColor: "#5a4a00", fillOpacity: 1 })
      .bindTooltip(`<div class="tt">Substation${s.name ? ": " + esc(s.name) : ""}</div><div class="ts">${s.kv ? s.kv + " kV · " : ""}OpenStreetMap</div>`, tip())));
  }
  if ($("l-subs").checked) subsLayer.addTo(map);
}

// ---------------------------------------------------------------- click / double-click
// Click (tap) = a pin with that spot's exact coordinates and the analysis menu. Double-click (double-tap) a district = all of
// its rooftop and solar-farm possibilities at once. A click waits CLICK_DELAY ms, so a double-click does not also drop a pin.
// Review mode handles its own clicks (review.js).
const inOdisha = (lat, lon) => locateDistrict(state.base.geo, lat, lon);
function onSingle(lat, lon, label) {
  if (state.draw) { drawClick(lat, lon); return; }   // the custom-area tool places corners at once
  if (!state.base || state.review) return;
  clearTimeout(state.clickTimer);
  state.clickTimer = setTimeout(() => { firstUse(); pickPoint(lat, lon, label); }, CLICK_DELAY);
}
function onDouble(lat, lon) {
  clearTimeout(state.clickTimer);
  if (state.draw) { if (state.draw.tool === "free") finishFree(); return; }
  if (!state.base || state.review) return;
  firstUse();
  const sol = solarOutlineAt(lat, lon);
  if (sol) { zoomInOn(solarBounds(sol), L.latLng(lat, lon)); return; }   // on a solar farm: zoom in, not out to the district
  const d = inOdisha(lat, lon);
  if (!d) { toast("Double-click inside one of Odisha's districts to see all of its solar. The chart button shows the state totals."); return; }
  showDistrictSolar(d);
}
map.on("click", (e) => onSingle(e.latlng.lat, e.latlng.lng));
map.on("dblclick", (e) => onDouble(e.latlng.lat, e.latlng.lng));
/** A marker that pins its own point when clicked (not the pixel under the mouse); a double-click on it still opens the district. */
function pinnable(layer, lat, lon, label) {
  layer.on("click", (e) => { L.DomEvent.stopPropagation(e); onSingle(lat, lon, label); });
  layer.on("dblclick", (e) => { L.DomEvent.stopPropagation(e); onDouble(e.latlng.lat, e.latlng.lng); });
  return layer;
}

function pickPoint(lat, lon, label) {
  const district = inOdisha(lat, lon);
  if (!district) { toast("That spot is outside Odisha. The data cover Odisha's 30 districts only."); return; }
  // an open circle analysis is closed; a district view stays, so its roofs and farm sites can be clicked one by one
  if (state.sheet === "analysis") closeSheet(); else clearAnalysis();
  placePin(lat, lon, label, district);
}

// ---------------------------------------------------------------- pin and the analysis chooser
let pinMarker = null, previewCircle = null;
const pinIcon = L.divIcon({ className: "", html: '<div class="pin"><span class="ring"></span><span class="dot"></span></div>', iconSize: [22, 22], iconAnchor: [11, 11] });
const HOUSE_SVG = `<svg viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="rgba(245,184,61,.16)"/><path d="M7 16l9-7 9 7" fill="none" stroke="#f5b83d" stroke-width="2.2" stroke-linejoin="round"/><path d="M10 15v9h12v-9" fill="none" stroke="#f5b83d" stroke-width="2.2"/><path d="M12.5 13.2l6-4.6 4 3.1-6 4.6z" fill="#3aa0ff"/></svg>`;
const FARM_SVG = `<svg viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="rgba(76,209,138,.16)"/><path d="M5 20l3-8h9l-3 8zM15 20l3-8h9l-3 8z" fill="#3aa0ff"/><path d="M10 20v4M20 20v4M4 25h24" stroke="#4cd18a" stroke-width="2" stroke-linecap="round"/><circle cx="24" cy="7" r="2.6" fill="#f5b83d"/></svg>`;

/** 20.296100 → 20°17′46.0″ N (rounded to a tenth of a second first, so 60.0″ never shows) */
function dms(v, pos, neg) {
  let t = Math.round(Math.abs(v) * 36000);
  const d = Math.floor(t / 36000); t -= d * 36000;
  const m = Math.floor(t / 600); t -= m * 600;
  return `${d}°${String(m).padStart(2, "0")}′${(t / 10).toFixed(1).padStart(4, "0")}″ ${v >= 0 ? pos : neg}`;
}
function copyText(text, el) {
  const done = () => toast(`Copied ${text}`);
  const manual = () => {   // no clipboard access (old browser, or not localhost / https): select it for Ctrl+C
    const r = document.createRange(); r.selectNodeContents(el); const s = getSelection(); s.removeAllRanges(); s.addRange(r);
    toast("Selected: press Ctrl+C to copy.");
  };
  if (navigator.clipboard?.writeText) navigator.clipboard.writeText(text).then(done, manual); else manual();
}

function placePin(lat, lon, label, district) {
  // 6 decimals = about 0.1 m, the precision the project's roof keys use
  const coord = `${lat.toFixed(6)}, ${lon.toFixed(6)}`;
  state.pin = { lat, lon, label: label || `Point ${lat.toFixed(5)}, ${lon.toFixed(5)}`, district };
  if (!pinMarker) pinMarker = L.marker([lat, lon], { icon: pinIcon, pane: "pin", keyboard: false }).addTo(map);
  else pinMarker.setLatLng([lat, lon]);
  drawPreview();
  const html = `<div class="pick">
    <div class="pt">${esc(label || "Coordinates")}</div>
    <div class="coord"><code id="pk-c" title="Latitude, longitude (WGS84)">${coord}</code><button class="btn cp" id="pk-copy" type="button">Copy</button></div>
    <div class="pc">${dms(lat, "N", "S")}, ${dms(lon, "E", "W")} · ${esc(district)} district</div>
    <label class="rad">Radius <input type="range" id="pk-r" min="0.5" max="${state.base.meta.max_radius_km}" step="0.5" value="${state.radius}" aria-label="Radius in km"><output id="pk-o">${state.radius} km</output></label>
    <button class="go rooftop" data-mode="rooftop">${HOUSE_SVG}<span><b>Rooftop solar</b><small>Which homes and buildings here can take panels</small></span></button>
    <button class="go farm" data-mode="farm">${FARM_SVG}<span><b>Solar farm</b><small>Empty land for a ground-mounted plant, and its kWh</small></span></button>
  </div>`;
  pinMarker.unbindPopup().bindPopup(html, { minWidth: 270, maxWidth: 300, autoPanPaddingTopLeft: [20, 80],
                                            autoPanPaddingBottomRight: [wide() ? 480 : 20, 20] }).openPopup();
}
function clearPin() {
  map.closePopup();
  if (pinMarker) { map.removeLayer(pinMarker); pinMarker = null; }
  if (previewCircle) { map.removeLayer(previewCircle); previewCircle = null; }
  state.pin = null;
}
map.on("popupclose", () => { state.popupOpen = false; });
map.on("popupopen", (e) => {
  state.popupOpen = true;
  const el = e.popup.getElement();
  const c = el.querySelector("#pk-c");
  el.querySelector("#pk-copy")?.addEventListener("click", () => copyText(c.textContent, c));
  el.querySelector("[data-custom]")?.addEventListener("click", () => startDraw());
  L.DomEvent.disableClickPropagation(el);
  const r = el.querySelector("#pk-r");
  if (!r) return;
  r.addEventListener("input", () => { state.radius = +r.value; el.querySelector("#pk-o").textContent = `${state.radius} km`; drawPreview(); });
  el.querySelectorAll(".go").forEach((b) => b.addEventListener("click", () => runAnalysis(b.dataset.mode)));
  L.DomEvent.disableClickPropagation(el);
});
function drawPreview() {
  if (!state.pin || state.result) return;
  const ll = [state.pin.lat, state.pin.lon];
  if (!previewCircle) previewCircle = L.circle(ll, { radius: state.radius * 1000, pane: "analysis", color: "#f5b83d", weight: 1.5, dashArray: "5 6", fillOpacity: 0.04, interactive: false }).addTo(map);
  else previewCircle.setLatLng(ll).setRadius(state.radius * 1000);
}

// ---------------------------------------------------------------- analysis
let resultLayer = null;
function clearAnalysis() {
  if (resultLayer) { map.removeLayer(resultLayer); resultLayer = null; }
  state.result = null; state.mode = null;
  if (!state.dview && !state.custom) $("legend-extra").innerHTML = "";
}
async function runAnalysis(mode) {
  if (!state.pin) return;
  const pop = pinMarker?.getPopup()?.getElement();
  const busy = (on) => pop?.querySelectorAll(".go").forEach((b) => { b.disabled = on; });
  busy(true);
  if (!state.D) toast("Loading roof and land data…", 8000);
  let D;
  try { D = await loadHeavy(); } catch { toast("The analysis data could not load. Check the connection and try again."); busy(false); return; }
  $("toast").classList.remove("show");
  const a = analyseArea(visibleData(D), state.pin.lat, state.pin.lon, state.radius);
  if (!a.ok) { toast(a.reason); busy(false); return; }
  map.closePopup();
  clearDistrictView(); clearAnalysis(); selectDistrict(state.pin.district);
  districtLayer.eachLayer((l) => { l.closeTooltip(); if (l.feature.properties.district !== state.selected) l.setStyle(distStyle()); });
  if (previewCircle) { map.removeLayer(previewCircle); previewCircle = null; }
  drawResult(a, mode);
  map.flyToBounds(L.latLng(a.lat, a.lon).toBounds(a.r_km * 2000 * 1.05),
    { paddingTopLeft: [20, 70], paddingBottomRight: [wide() ? 480 : 20, wide() ? 20 : window.innerHeight * 0.55], duration: 0.8, maxZoom: 15 });
}

function drawResult(a, mode) {
  state.result = a; state.mode = mode;
  resultLayer = L.layerGroup().addTo(map);
  const color = mode === "farm" ? "#4cd18a" : "#f5b83d";
  L.circle([a.lat, a.lon], { radius: a.r_km * 1000, pane: "analysis", color, weight: 2, dashArray: "6 6", fillColor: color, fillOpacity: 0.04, interactive: false }).addTo(resultLayer);
  if (mode === "farm") drawFarm(a); else drawRooftop(a);
  showAnalysis();
}
/** Same circle again after a roof was hidden or un-hidden, without moving the map. */
function refreshAnalysis() {
  if (!state.result || !state.D) return;
  const { lat, lon, r_km } = state.result, mode = state.mode;
  const a = analyseArea(visibleData(state.D), lat, lon, r_km);
  if (!a.ok) return;
  map.closePopup(); clearAnalysis(); drawResult(a, mode);
}

// ---------------------------------------------------------------- large roofs hidden by hand (greenhouses, farm sheds)
// The data already leave off long, narrow greenhouse and farm-shed shapes (app/model.py, shed rule). The rest are hidden by a
// person who checked the roof on satellite imagery. A hide works at once in this browser (localStorage). The downloaded file
// replaces app/data/roof_exclusions.csv; after python src/build_site.py the roof is gone for everyone.
const LS_HIDDEN = "roof-hidden", LS_WHO = "osm-review-checker";   // the checker's name is shared with Review mode
const HIDE_IMAGERY = "Esri World Imagery";
const REASON_TXT = { greenhouse: "Greenhouse, polyhouse or shade-net", farm_shed: "Poultry or other farm shed", not_a_building: "Not a building" };
const lsGet = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode: kept until reload */ } };
let hiddenRoofs = lsGet(LS_HIDDEN, []);
/** = app/model.py roof_key: district | lat, lon to 6 decimals | area to 0.1 m2 */
const roofKey = (district, lat, lon, a) => `${district}|${(+lat).toFixed(6)}|${(+lon).toFixed(6)}|${(+a).toFixed(1)}`;
const committedHides = () => (state.hideCfg ? state.hideCfg.rows.map((r) => Object.fromEntries(state.hideCfg.columns.map((c, i) => [c, r[i]]))) : []);
/** Hides made in this browser that are not yet in the shared file. */
function pendingHides() {
  const done = new Set(committedHides().map((r) => roofKey(r.district, r.lat, r.lon, r.area_in_meters)));
  return hiddenRoofs.filter((r) => !done.has(roofKey(r.district, r.lat, r.lon, r.area_in_meters)));
}
function visibleData(D) {
  if (!hiddenRoofs.length) return D;
  const hide = new Set(hiddenRoofs.map((r) => roofKey(r.district, r.lat, r.lon, r.area_in_meters)));
  return { ...D, roofs: D.roofs.filter((b) => !hide.has(roofKey(D.names[b.d], b.lat, b.lon, b.a))) };
}
const onSatellite = () => document.querySelector('[data-base="sat"]').getAttribute("aria-checked") === "true";
function hideRoofHTML(b) {
  const who = lsGet(LS_WHO, "");
  const reasons = (state.hideCfg?.reasons || Object.keys(REASON_TXT))
    .map((r) => `<button class="btn hr-go" data-reason="${esc(r)}">${esc(REASON_TXT[r] || r)}</button>`).join("");
  return `<div class="hide-roof">
    <div class="pt">Large roof · ${num(b.a)} m²</div>
    <div class="pc">Not a roof that can take panels? Look at it on the satellite view first, then hide it.</div>
    ${onSatellite() ? "" : `<button class="btn primary hr-sat">Switch to satellite view</button>`}
    <label class="rv-f"><span>Checked by (your name)</span><input class="hr-who" value="${esc(who)}" autocomplete="name"></label>
    <div class="hr-why">Hide it as:</div><div class="hr-reasons">${reasons}</div></div>`;
}
function bindHideRoof(el, b) {
  // stop clicks here: a button removed by its own click has no parents left, and Leaflet would then take it for a map click
  L.DomEvent.disableClickPropagation(el);
  L.DomEvent.on(el, "click", L.DomEvent.stopPropagation);
  el.querySelector(".hr-sat")?.addEventListener("click", (e) => { setBase("sat"); e.currentTarget.hidden = true; });
  el.querySelectorAll(".hr-go").forEach((btn) => btn.addEventListener("click", () => {
    const who = el.querySelector(".hr-who").value.trim();
    if (!onSatellite()) { toast("Switch to the satellite view and look at the roof before hiding it."); return; }
    if (!who) { toast("Type your name: every hidden roof records who checked it."); el.querySelector(".hr-who").focus(); return; }
    lsSet(LS_WHO, who);
    const district = state.D.names[b.d], key = roofKey(district, b.lat, b.lon, b.a);
    hiddenRoofs = hiddenRoofs.filter((r) => roofKey(r.district, r.lat, r.lon, r.area_in_meters) !== key);
    hiddenRoofs.push({ district, lat: b.lat, lon: b.lon, area_in_meters: b.a, reason: btn.dataset.reason, checker: who,
                       imagery: HIDE_IMAGERY, imagery_date: "unknown", notes: "" });
    lsSet(LS_HIDDEN, hiddenRoofs);
    refreshAnalysis();
    toast(`Hidden as "${REASON_TXT[btn.dataset.reason] || btn.dataset.reason}". Download the list from the panel to share it.`);
  }));
}
function downloadHides() {
  const cfg = state.hideCfg;
  if (!cfg) { toast("The roof data are still loading."); return; }
  const rows = [...committedHides(), ...pendingHides()]
    .map((r) => ({ ...r, lat: (+r.lat).toFixed(6), lon: (+r.lon).toFixed(6), area_in_meters: (+r.area_in_meters).toFixed(1) }));
  download("roof_exclusions.csv", toCSV(cfg.columns, rows));
}
function undoHide() {
  const last = pendingHides().at(-1);
  if (!last) return;
  const k = roofKey(last.district, last.lat, last.lon, last.area_in_meters);
  hiddenRoofs = hiddenRoofs.filter((r) => roofKey(r.district, r.lat, r.lon, r.area_in_meters) !== k);
  lsSet(LS_HIDDEN, hiddenRoofs);
  refreshAnalysis();
  toast("The last hidden roof is back.");
}

const RAMP = ["#4a3a12", "#7a5a12", "#b07d14", "#e3a520", "#ffd166"];
function rampFor(values) {
  const v = values.filter((x) => x > 0).sort((p, q) => p - q);
  const q = (f) => v[Math.min(v.length - 1, Math.floor(f * v.length))] || 0;
  const cuts = [q(0.2), q(0.4), q(0.6), q(0.8)];
  return (x) => RAMP[cuts.filter((c) => x > c).length];
}

function drawRooftop(a) {
  const D = state.D, g = D.grid.grid_deg, names = D.names;
  // a cell cut by a district boundary has one row per district: draw it once
  const byId = new Map();
  for (const c of a.cells) {
    const o = byId.get(c.id) || { ...c, cand: 0, home: 0, kwp: 0, mwh: 0 };
    o.cand += c.cand; o.home += c.home; o.kwp += c.kwp; o.mwh += c.mwh; byId.set(c.id, o);
  }
  const cells = [...byId.values()], col = rampFor(cells.map((c) => c.home));
  for (const c of cells) {
    L.rectangle([[c.lat - g / 2, c.lon - g / 2], [c.lat + g / 2, c.lon + g / 2]],
      { pane: "analysis", weight: 0.6, color: "rgba(0,0,0,.35)", fillColor: col(c.home), fillOpacity: 0.6, bubblingMouseEvents: false })
      .bindTooltip(`<div class="tt">About 1.1 km square</div>
        <div><span class="tn">${num(c.home)}</span> home-size roofs</div>
        <div class="ts">${num(c.cand - c.home)} larger roofs · up to ${num(c.kwp / 1000, 2)} MW · ${kwh(c.mwh * 1000)} a year</div>`, { ...tip(), sticky: true })
      .addTo(resultLayer);
  }
  for (const b of a.big) {
    const html = `<div class="tt">Large roof · ${num(b.a)} m²</div><div>About <b>${num(b.kwp)} kW</b> of panels · ${kwh(b.mwh * 1000)} a year</div>
      <div class="ts">#${b.r} largest in ${esc(names[b.d])} · ${b.k ? "solar mapped on or next to it (OSM)" : "no solar mapped in OSM (it may still have panels)"}</div>
      <div class="ts">A candidate from satellite building outlines, not checked on the ground.</div>`;
    const withHide = (layer) => layer.bindTooltip(html + `<div class="ts">Click to hide it if it is a greenhouse or farm shed.</div>`, tip())
      .bindPopup(() => hideRoofHTML(b), { minWidth: 250, maxWidth: 280 })
      .on("popupopen", (e) => { layer.closeTooltip(); bindHideRoof(e.popup.getElement(), b); }).addTo(resultLayer);
    withHide(L.rectangle([[b.y0, b.x0], [b.y1, b.x1]], { pane: "analysis", weight: 1.5, color: "#ff9f43", fillColor: "#ff9f43", fillOpacity: 0.25, bubblingMouseEvents: false }));
    withHide(L.circleMarker([b.lat, b.lon], { pane: "analysis", radius: 5, weight: 2, color: "#fff", fillColor: b.k ? "#3aa0ff" : "#ff9f43", fillOpacity: 1, bubblingMouseEvents: false }));
  }
  const dot = (c) => `<span class="k-sq" style="background:${c};border:2px solid #fff;border-radius:50%;width:11px;height:11px"></span>`;
  $("legend-extra").innerHTML = `<div class="lgd"><span class="k-sq" style="background:linear-gradient(90deg,${RAMP.join(",")})"></span>Home-size roofs per 1.1 km square (darker = few, brighter = many)</div>
    <div class="lgd">${dot("#ff9f43")}Large roof (≥ ${D.meta.grid.big_min_m2} m²), no solar mapped</div>
    <div class="lgd">${dot("#3aa0ff")}Large roof with solar mapped (OSM)</div>
    <div class="lgd">${dot("var(--sun)")}Your pin: centre of the circle</div>`;
}

const WHY = { crop: "have too much cropland", slope: "too steep", substation: "too far from a substation", protected: "touch a protected area", plant: "next to an existing plant", size: "too small" };
const PRIVATE_COLOR = "#c39bff";
// Ownership comes only from OpenStreetMap tags (src/farm_ownership.py); anything untagged is "not known", never assumed.
function ownership(f) {
  const at = f.own_at === "centre" ? " (at the site's centre point)" : "";
  const parts = [];
  if (f.priv > 0) parts.push(`<b class="own-priv">Private property</b> on ${f.own_at === "centre" ? "this site" : num(f.priv) + "% of the site"}${at}`);
  if (f.pub > 0) parts.push(`<b>Government / public land</b> on ${f.own_at === "centre" ? "this site" : num(f.pub) + "% of the site"}${at}`);
  if (!parts.length) return { text: "Ownership not known: check the plots on Bhulekh", ev: "", priv: false };
  return { text: parts.join(" · "), ev: `OpenStreetMap: ${esc(f.own_ev)}`, priv: f.priv > 0 };
}
function farmTip(f) {
  const own = ownership(f);
  return `<div class="tt">Solar farm candidate · ${num(f.ha, 1)} ha</div>
    <div>About <b>${num(f.mw, 1)} MW</b> · <b>${kwh(f.gwh * 1e6)}</b> a year</div>
    <div class="ts">Slope (90th pct.) ${num(f.slope, 1)}% · ${num(f.sub_km, 1)} km to a ${f.kv ? f.kv + " kV " : ""}substation · ${esc(state.D.names[f.d])}</div>
    <div class="ts">Cropland ${num(f.crop, 1)}% of the land cover (satellite, 2021)</div>
    <div>${own.text}</div>${own.ev ? `<div class="ts">${own.ev}</div>` : ""}
    <div class="ts">${f.shape ? "Outline = the site's own 1-ha cells." : "Exact outline not available: marker only."}</div>`;
}
const farmIconOf = (c) => L.divIcon({ className: "plant-ic", html: PLANT_SVG.replaceAll("#3aa0ff", c), iconSize: [24, 24], iconAnchor: [12, 12] });
const FARM_ICON = farmIconOf("#4cd18a"), PRIV_ICON = farmIconOf(PRIVATE_COLOR);
/** A candidate site (outline + icon). Clicking it zooms to the site and offers the custom solar area tool. Returns the icon. */
function drawFarmSite(f, layer) {
  const own = ownership(f), html = farmTip(f), col = own.priv ? PRIVATE_COLOR : "#4cd18a";
  const hit = (l) => l.on("click", (e) => {
      L.DomEvent.stopPropagation(e);
      if (state.draw) return;
      clearTimeout(state.clickTimer);
      state.clickTimer = setTimeout(() => zoomToFarm(f), CLICK_DELAY);   // a double-click cancels this
    }).on("dblclick", (e) => {
      L.DomEvent.stopPropagation(e);
      clearTimeout(state.clickTimer);
      if (state.draw) return;
      if (isFramed(farmBounds(f))) zoomInOn(farmBounds(f), e.latlng); else zoomToFarm(f);   // zoom in, never out to the district
    });
  if (f.shape) {
    hit(L.polygon(f.shape, { pane: "analysis", weight: 2, color: col, fillColor: col, fillOpacity: 0.22, dashArray: own.priv ? "6 4" : null, bubblingMouseEvents: false })
      .bindTooltip(html + `<div class="ts">Click to zoom in and draw your own solar area.</div>`, { ...tip(), sticky: true })).addTo(layer);
  }
  const m = L.marker([f.lat, f.lon], { icon: own.priv ? PRIV_ICON : FARM_ICON, pane: "solar", keyboard: false })
    .bindTooltip(html + `<div class="ts">Click to zoom in and draw your own solar area.</div>`, tip());
  hit(m).addTo(layer);
  return m;
}
/** Zoom to a candidate site, then a popup with its coordinates and the "Custom solar area" button. */
let farmZoomN = 0;
function zoomToFarm(f) {
  clearTimeout(state.clickTimer);
  map.closePopup();
  map.flyToBounds([[f.y0, f.x0], [f.y1, f.x1]], { paddingTopLeft: [40, 80], paddingBottomRight: [wide() ? 480 : 40, wide() ? 40 : window.innerHeight * 0.45],
                                                maxZoom: 17, duration: 0.8 });
  // the popup opens when the flight ends, unless by then the user has moved on: another site, the panel closed, another analysis
  const n = ++farmZoomN, ctx = state.result || state.dview;
  let shown = false;
  const show = () => {
    map.off("moveend", show);
    if (shown) return;
    shown = true;
    if (state.draw || n !== farmZoomN || (state.result || state.dview) !== ctx) return;
    const coord = `${f.lat.toFixed(6)}, ${f.lon.toFixed(6)}`;
    L.popup({ minWidth: 260, maxWidth: 290, autoPanPaddingTopLeft: [20, 80], autoPanPaddingBottomRight: [wide() ? 480 : 20, 20] })
      .setLatLng([f.lat, f.lon]).setContent(`<div class="pick">
        <div class="pt">Solar farm candidate · ${num(f.ha, 1)} ha</div>
        <div class="coord"><code id="pk-c" title="Latitude, longitude (WGS84)">${coord}</code><button class="btn cp" id="pk-copy" type="button">Copy</button></div>
        <div class="pc">${dms(f.lat, "N", "S")}, ${dms(f.lon, "E", "W")} · ${esc(state.D.names[f.d])} district · about ${num(f.mw, 1)} MW, ${kwh(f.gwh * 1e6)} a year</div>
        <button class="go farm" data-custom="1">${FARM_SVG}<span><b>Custom solar area</b><small>Draw rectangles or free shapes: land, panel area and kWh</small></span></button>
      </div>`).openOn(map);
  };
  map.once("moveend", show);
  setTimeout(show, 1300);   // in case the map was already there and did not move
}

// ---------------------------------------------------------------- custom solar area: draw rectangles or free shapes
// Opened from a farm site's popup, or from the "Draw your own solar area" button of the Solar farm and district panels.
// Rectangle: press and drag with the mouse (or click one corner, then the opposite corner; on a touch screen tap the two
// corners). While the rectangle tool is on, a mouse drag draws instead of moving the map: hold Space and drag to move it.
// Free form: click each corner, then click the first corner again, double-click, or press Enter. The tool stays on after
// each shape until Done (or Esc). Shapes may not overlap or cross themselves (land would be counted twice or wrongly).
// Zooming out is limited while drawing.
const DRAW_MIN_ZOOM = 12;            // about 10 km across the screen: the widest view in which corners can still be placed well
const SNAP_PX = 10;                  // a click this close to the first corner closes a free shape
let zoomWarnAt = 0;
function warnZoom() {
  if (Date.now() - zoomWarnAt < 2500) return;
  zoomWarnAt = Date.now();
  toast("You can't zoom out further while drawing. Press Done to leave the drawing tool, then zoom out.", 3500);
}
function onWheelDraw(e) { if (state.draw && e.deltaY > 0 && map.getZoom() <= map.getMinZoom() + 1e-6) warnZoom(); }
// Was focus last moved with the keyboard (Tab)? Then Space and Enter press the focused button, as they normally do.
let kbNav = false;
document.addEventListener("keydown", (e) => { if (e.key === "Tab") kbNav = true; }, true);
document.addEventListener("pointerdown", () => { kbNav = false; }, true);
const typing = () => {               // a text field has focus: keys are typing, not drawing keys (a checkbox is not typing)
  const a = document.activeElement;
  if (!a) return false;
  if (a.tagName === "INPUT") return !/^(checkbox|radio|range|button|submit|reset|color|file|image)$/i.test(a.type);
  return /^(TEXTAREA|SELECT)$/.test(a.tagName) || a.isContentEditable;
};
const outsideMap = (f) => f && f !== document.body && !map.getContainer().contains(f);
function onKeyDraw(e) {
  if (!state.draw || typing()) return;
  if ((e.key === " " || e.code === "Space") && state.draw.tool === "rect") {   // hold Space to move the map with the mouse
    const f = document.activeElement;
    if (outsideMap(f)) {
      if (kbNav) return;             // a keyboard user pressing the focused button (Done, Free form, ...)
      f.blur();                      // a button last clicked with the mouse: Space moves the map instead of pressing it again
    }
    e.preventDefault();
    if (!state.draw.panKey) { state.draw.panKey = true; map.getContainer().classList.add("pan-key"); }
    return;
  }
  if ((e.key === "-" || e.key === "_") && map.getZoom() <= map.getMinZoom() + 1e-6) warnZoom();
  else if (e.key === "Enter" && state.draw.tool === "free" && !(kbNav && outsideMap(document.activeElement))) { e.preventDefault(); finishFree(); }
  else if (e.key === "Backspace" && state.draw.pts.length) { e.preventDefault(); state.draw.pts.pop(); drawPreviewShape(); renderCustom(); }
}
let pinchD = null;
function onTouchDraw(e) {            // a pinch that tries to go below the drawing zoom limit
  if (!state.draw || e.touches.length !== 2) { pinchD = null; return; }
  const d = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
  if (pinchD !== null && d < pinchD - 8 && map.getZoom() <= map.getMinZoom() + 1e-6) warnZoom();
  pinchD = d;
}
function onKeyUpDraw(e) {
  if (state.draw && (e.key === " " || e.code === "Space")) releasePanKey();
}
function releasePanKey() {
  if (state.draw) state.draw.panKey = false;
  map.getContainer().classList.remove("pan-key");
}
document.addEventListener("click", (e) => {
  if (state.draw && e.target.closest(".leaflet-control-zoom-out") && map.getZoom() <= map.getMinZoom() + 1e-6) warnZoom();
});

// Rectangle by press-and-drag (mouse or pen). The listener runs in the capture phase on pointerdown, before Leaflet sees the
// mousedown, so the map's own dragging is switched off before it can start moving the map. A press that moves less than
// DRAG_PX is an ordinary click and goes on to drawClick (the two-click rectangle). Touch keeps one-finger panning and tap-tap.
const DRAG_PX = 6;
function onDownDraw(e) {
  const d = state.draw;
  if (d) d.ignoreNextClick = false;   // a new press: its click is a real one (a click after a drag released off the map never came)
  if (!d || d.tool !== "rect" || d.panKey || e.pointerType === "touch" || e.button !== 0) return;
  if (e.shiftKey || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.target.closest(".leaflet-control-container, .leaflet-popup")) return;
  map._stop();                        // as Leaflet's own drag does: end a glide or flight first, or the start corner would slide
  const at = map.mouseEventToContainerPoint(e);
  d.drag = { id: e.pointerId, x: at.x, y: at.y, start: map.containerPointToLatLng(at), moved: false, pts: d.pts };
  map.dragging.disable();
  L.DomUtil.disableTextSelection();   // Leaflet's own drag did this; without it the drag would select the labels' text
  window.addEventListener("pointermove", onDragMove, true);
  window.addEventListener("pointerup", onDragUp, true);
  window.addEventListener("pointercancel", onDragCancel, true);
}
/** The part of the map the open panel leaves uncovered, in map pixels from the top left (the panel sits right, or at the bottom). */
function openMapArea() {
  const sz = map.getSize(), s = $("sheet");
  let w = sz.x, h = sz.y;
  if (!s.hidden && !s.classList.contains("tucked")) {
    const r = s.getBoundingClientRect(), c = map.getContainer().getBoundingClientRect();
    if (wide()) w = Math.min(w, r.left - c.left - 4); else h = Math.min(h, r.top - c.top - 4);
  }
  return { w: Math.max(w, 0), h: Math.max(h, 0) };
}
function dragPoint(e, g) {
  const r = map.getContainer().getBoundingClientRect(), a = openMapArea();
  // a drag may leave the map or run under the panel: hold the corner on the edge of the map you can see
  const w = g.x <= a.w ? a.w : r.width, h = g.y <= a.h ? a.h : r.height;
  const p = L.point(Math.min(Math.max(e.clientX - r.left, 0), w), Math.min(Math.max(e.clientY - r.top, 0), h));
  return { p, ll: map.containerPointToLatLng(p) };
}
function onDragMove(e) {
  const d = state.draw, g = d?.drag;
  if (!g || e.pointerId !== g.id) return;
  const { p, ll } = dragPoint(e, g);
  if (!g.moved && Math.hypot(p.x - g.x, p.y - g.y) < DRAG_PX) return;
  g.moved = true;
  d.pts = [[g.start.lat, g.start.lng]];
  drawPreviewShape([ll.lat, ll.lng]);
}
function stopDrag() {
  window.removeEventListener("pointermove", onDragMove, true);
  window.removeEventListener("pointerup", onDragUp, true);
  window.removeEventListener("pointercancel", onDragCancel, true);
  if (state.draw) state.draw.drag = null;
  map.dragging.enable();
  L.DomUtil.enableTextSelection();
}
function onDragUp(e) {
  const d = state.draw, g = d?.drag;
  if (!g || e.pointerId !== g.id) return;
  stopDrag();
  if (!g.moved) return;                       // a plain click: Leaflet's click event places a corner (drawClick)
  d.ignoreNextClick = true;           // the browser still fires a click after the drag: not a corner
  const { ll } = dragPoint(e, g), a = g.start;
  d.pts = [];
  addShape("Rectangle", [[a.lat, a.lng], [a.lat, ll.lng], [ll.lat, ll.lng], [ll.lat, a.lng]]);
}
function onDragCancel(e) {
  const d = state.draw, g = d?.drag;
  if (!g || e.pointerId !== g.id) return;
  stopDrag();
  if (g.moved) { d.pts = g.pts; drawPreviewShape(); renderCustom(); }
}
/** Esc during a drag: drop the rectangle, and do not let the release that follows place a corner. */
function cancelDrag() {
  stopDrag();
  const ignoreRelease = () => { if (state.draw) state.draw.ignoreNextClick = true; };
  window.addEventListener("pointerup", ignoreRelease, { capture: true, once: true });
  cancelShape();
}

function startDraw() {
  if (!state.D) { toast("The land data are still loading. Try again in a moment."); return; }
  if (state.draw) { renderCustom(); return; }   // already on
  map.closePopup();
  if (!state.custom) state.custom = { shapes: [], layer: L.layerGroup().addTo(map), n: 0 };
  state.draw = { tool: state.custom.tool || "rect", pts: [], temp: L.layerGroup().addTo(map) };
  if (map.getZoom() < DRAW_MIN_ZOOM) {
    // zoom in around the middle of the map the panel leaves uncovered, so what the user was looking at stays in view. Not
    // animated: setMinZoom below would otherwise zoom again around the centre of the whole map, which on a phone is under the panel.
    const a = openMapArea();
    map.setZoomAround(L.point(a.w / 2, a.h / 2), DRAW_MIN_ZOOM, { animate: false });
  }
  map.setMinZoom(DRAW_MIN_ZOOM);
  map.options.bounceAtZoomLimits = false;   // a pinch past the limit would otherwise throw the map far away on release
  map.getContainer().classList.add("drawing");
  map.on("mousemove", onMoveDraw);
  map.getContainer().addEventListener("wheel", onWheelDraw, { passive: true });
  map.getContainer().addEventListener("touchmove", onTouchDraw, { passive: true });
  map.getContainer().addEventListener("pointerdown", onDownDraw, true);
  document.addEventListener("keydown", onKeyDraw);
  document.addEventListener("keyup", onKeyUpDraw);
  window.addEventListener("blur", releasePanKey);
  renderCustom();
}
/** Done (keep=true): leave the tool, keep the shapes and the totals. keep=false: the panel is closing. */
function endDraw(keep) {
  if (!state.draw) return;
  if (state.draw.drag) stopDrag();
  releasePanKey();
  map.removeLayer(state.draw.temp);
  state.draw = null;
  map.setMinZoom(6);
  map.options.bounceAtZoomLimits = true;
  map.getContainer().classList.remove("drawing");
  map.off("mousemove", onMoveDraw);
  map.getContainer().removeEventListener("wheel", onWheelDraw);
  map.getContainer().removeEventListener("touchmove", onTouchDraw);
  map.getContainer().removeEventListener("pointerdown", onDownDraw, true);
  document.removeEventListener("keydown", onKeyDraw);
  document.removeEventListener("keyup", onKeyUpDraw);
  window.removeEventListener("blur", releasePanKey);
  if (keep) renderCustom();
}
function clearCustom() {
  if (state.custom) map.removeLayer(state.custom.layer);
  state.custom = null;
  if (!state.result && !state.dview) $("legend-extra").innerHTML = "";
}
function cancelShape() { state.draw.pts = []; drawPreviewShape(); renderCustom(); }
function setTool(tool) { state.custom.tool = tool; if (state.draw) { state.draw.tool = tool; cancelShape(); } }

const px = (ll) => map.latLngToContainerPoint(ll);
function drawClick(lat, lon) {
  const d = state.draw, pt = [lat, lon];
  if (d.ignoreNextClick) { d.ignoreNextClick = false; return; }   // the end of a drag
  if (d.tool === "rect") {
    if (!d.pts.length) { d.pts = [pt]; drawPreviewShape(pt); renderCustom(); return; }
    const a = d.pts[0];
    if (px(a).distanceTo(px(pt)) < 4) return;   // the second click of a double-click: keep waiting for the far corner
    d.pts = [];
    addShape("Rectangle", [[a[0], a[1]], [a[0], lon], [lat, lon], [lat, a[1]]]);
    return;
  }
  if (d.pts.length >= 3 && px(d.pts[0]).distanceTo(px(pt)) <= SNAP_PX) { finishFree(); return; }
  if (d.pts.length && px(d.pts.at(-1)).distanceTo(px(pt)) < 3) return;   // the same corner clicked twice
  d.pts.push(pt);
  drawPreviewShape(pt); renderCustom();
}
function onMoveDraw(e) { if (state.draw?.pts.length) drawPreviewShape([e.latlng.lat, e.latlng.lng]); }
function drawPreviewShape(cursor) {
  const d = state.draw;
  d.temp.clearLayers();
  if (!d.pts.length) return;
  const style = { color: "#f5b83d", weight: 2, dashArray: "5 5", fill: true, fillColor: "#f5b83d", fillOpacity: 0.12, interactive: false };
  if (d.tool === "rect") {
    if (cursor) L.rectangle([d.pts[0], cursor], style).addTo(d.temp);
    L.circleMarker(d.pts[0], { radius: 6, weight: 2, color: "#fff", fillColor: "#f5b83d", fillOpacity: 1, interactive: false }).addTo(d.temp);
  } else {
    L.polyline(cursor ? [...d.pts, cursor] : d.pts, { ...style, fill: false, dashArray: null }).addTo(d.temp);
    if (cursor && d.pts.length >= 2) L.polyline([cursor, d.pts[0]], { ...style, fill: false, opacity: 0.5 }).addTo(d.temp);
    d.pts.forEach((p, i) => L.circleMarker(p, { radius: i === 0 ? 6 : 4, weight: 2, color: "#fff", fillColor: "#f5b83d", fillOpacity: 1, interactive: false }).addTo(d.temp));
  }
}
function finishFree() {
  const d = state.draw;
  const ring = d.pts.filter((p, i, a) => i === 0 || px(p).distanceTo(px(a[i - 1])) >= 3);
  if (ring.length < 3) { toast("A free shape needs at least 3 corners. Click each corner of the land."); return; }
  if (ringSelfIntersects(ring)) { toast("The edges of this shape cross each other. Draw it again without crossing lines."); cancelShape(); return; }
  d.pts = [];
  addShape("Free shape", ring);
}
function addShape(type, ring) {
  const c = ring.reduce((s, p) => [s[0] + p[0] / ring.length, s[1] + p[1] / ring.length], [0, 0]);
  const district = inOdisha(c[0], c[1]);
  if (!district) { toast("This shape is outside Odisha. The data cover Odisha's 30 districts only."); drawPreviewShape(); renderCustom(); return; }
  if (state.custom.shapes.some((s) => ringsOverlap(s.ring, ring))) {
    toast("This shape overlaps one you already drew, so that land would be counted twice. Draw it beside the other one.", 4000);
    drawPreviewShape(); renderCustom(); return;
  }
  const r = customSolar(state.D, district, polygonAreaM2(ring));
  if (r.area_m2 < 1) { toast("That shape is too small to measure."); drawPreviewShape(); renderCustom(); return; }
  const n = ++state.custom.n;
  const layer = L.polygon(ring, { color: "#f5b83d", weight: 2, fillColor: "#f5b83d", fillOpacity: 0.25, interactive: false })
    .bindTooltip(`#${n} · ${areaTxt(r.area_m2)}`, { permanent: true, direction: "center", className: "shape-label", interactive: false });
  state.custom.layer.addLayer(layer);
  state.custom.shapes.push({ n, type, ring, layer, ...r });
  drawPreviewShape(); renderCustom();
}
function undoShape() { const s = state.custom.shapes.pop(); if (s) state.custom.layer.removeLayer(s.layer); renderCustom(); }
function clearShapes() { state.custom.shapes = []; state.custom.layer.clearLayers(); if (state.draw) cancelShape(); else renderCustom(); }
const areaTxt = (m2) => (m2 >= 1e4 ? `${num(m2 / 1e4, 2)} ha` : `${num(m2)} m²`);

function renderCustom() {
  const cu = state.custom, d = state.draw, shapes = cu.shapes, tool = d ? d.tool : cu.tool || "rect";
  const T = shapes.reduce((t, s) => ({ m2: t.m2 + s.area_m2, panel: t.panel + s.panel_m2, kwp: t.kwp + s.kwp, mods: t.mods + s.modules, kwh: t.kwh + s.kwh_year }),
                          { m2: 0, panel: 0, kwp: 0, mods: 0, kwh: 0 });
  const mouse = matchMedia("(any-pointer: fine)").matches;
  const finger = matchMedia("(any-pointer: coarse)").matches;   // a touch screen, perhaps beside a mouse or trackpad
  const how = tool === "rect"
    ? (mouse ? "Press and drag over the land to draw a rectangle (or click one corner, then the opposite corner). To move the map, hold <b>Space</b> and drag."
               + (finger ? " With a finger: tap two corners; a finger drag moves the map." : "")
             : "Tap one corner of the land, then the opposite corner.")
    : "Click each corner of the land. Close the shape by clicking the first corner, double-clicking or pressing Enter.";
  const step = d && d.pts.length ? (tool === "rect" ? `Now ${mouse ? "click" : "tap"} the opposite corner (${mouse ? "Esc cancels" : "tap Rectangle again to cancel"}).` : `${d.pts.length} ${d.pts.length === 1 ? "corner" : "corners"} placed · Backspace removes the last · Esc cancels`) : "";
  let html = d ? `<div class="seg" role="radiogroup" aria-label="Shape" style="margin-bottom:10px">
        <button role="radio" data-tool="rect" aria-checked="${tool === "rect"}">▭ Rectangle</button>
        <button role="radio" data-tool="free" aria-checked="${tool === "free"}">✎ Free form</button></div>
      <div class="card"><b>Drawing is on.</b> ${how}${step ? `<div class="ts" style="margin-top:4px">${step}</div>` : ""}
        <div class="ts" style="margin-top:4px">Draw as many shapes as you like; the tool stays on until you press Done.</div></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">
        ${tool === "free" && d.pts.length >= 3 ? '<button class="btn" data-cu="finish">Finish shape</button>' : ""}
        <button class="btn" data-cu="undo" ${shapes.length ? "" : "disabled"}>Undo last shape</button>
        <button class="btn" data-cu="clear" ${shapes.length ? "" : "disabled"}>Clear all</button>
        <button class="btn primary" data-cu="done">Done</button></div>`
    : `<div style="display:flex;gap:8px;margin-bottom:10px"><button class="btn primary" data-cu="more">Draw more shapes</button>
        <button class="btn" data-cu="clear" ${shapes.length ? "" : "disabled"}>Clear all</button></div>`;
  if (shapes.length) {
    html += `<div class="hero"><div class="big" style="color:var(--sun)">${kwh(T.kwh)} <small>a year</small></div>
        <div class="sub">from ${num(T.kwp / 1000, 2)} MW of panels on ${areaTxt(T.m2)} of land (${shapes.length} ${shapes.length === 1 ? "shape" : "shapes"}) · about ${kwh(T.kwh / 12)} a month</div></div>
      <div class="grid2">
        <div class="stat"><div class="v">${areaTxt(T.m2)}</div><div class="l">total land drawn (${num(T.m2)} m², ${num(T.m2 / 4046.86, 2)} acres)</div></div>
        <div class="stat sun"><div class="v">${num(T.panel)} m²</div><div class="l">solar panel area: ${num(T.mods)} modules of ${MODULE.wp} W (${num(T.panel / T.m2 * 100, 0)}% of the land)</div></div>
        <div class="stat sun"><div class="v">${num(T.kwp)} kW</div><div class="l">capacity (${num(T.kwp / 1000, 2)} MW)</div></div>
        <div class="stat sun"><div class="v">${kwh(T.kwh / 365)}</div><div class="l">a day on average</div></div></div>
      <div class="sect">Shapes</div><div class="list">` +
      shapes.map((s) => `<div class="item" style="cursor:default"><span><span class="t">#${s.n} ${s.type} · ${areaTxt(s.area_m2)}</span><br>
          <span class="s">${esc(s.district)} · panels ${num(s.panel_m2)} m² · ${num(s.kwp)} kW</span></span>
          <span class="r"><b>${kwh(s.kwh_year)}</b><br><span class="s">a year</span></span></div>`).join("") + "</div>";
  } else {
    html += `<div class="note">No shapes yet. ${d ? how : "Press Draw more shapes to start."}</div>`;
  }
  const P = state.D.P, F = state.D.F, mArea = MODULE.length_m * MODULE.width_m;
  html += `<div class="warn">A first estimate for land you choose, not a site check: slope, shade, ownership, land use and the grid connection are not
      checked here. Look at the land on the satellite view and check the plots on Bhulekh.</div>
    <div class="src">Area on the map's sphere (WGS84 mean radius). Capacity: ${F.ha_per_mw} ha of land per MW (${esc(state.D.meta.farm_ha_per_mw_source)}), as the solar farm
      screening. Electricity: kW × the district's sunshine (NASA POWER, kWh/m²/day) × 365 × performance ratio ${P.performance_ratio}. Panel area: ${MODULE.wp} W modules of
      ${MODULE.length_m} × ${MODULE.width_m} m (${num(mArea, 2)} m² each), the module of the project's home-solar data (Vikram Solar PARADEA datasheet); an assumption,
      the rest of the land is spacing between rows, access and equipment.</div>`;
  openSheet("custom", "Solar area you draw", "Custom solar area", html);
  const body = $("sh-body");
  body.querySelectorAll("[data-tool]").forEach((b) => b.addEventListener("click", () => setTool(b.dataset.tool)));
  body.querySelector('[data-cu="finish"]')?.addEventListener("click", finishFree);
  body.querySelector('[data-cu="undo"]')?.addEventListener("click", undoShape);
  body.querySelector('[data-cu="clear"]')?.addEventListener("click", clearShapes);
  body.querySelector('[data-cu="done"]')?.addEventListener("click", () => endDraw(true));
  body.querySelector('[data-cu="more"]')?.addEventListener("click", startDraw);
  $("legend-extra").innerHTML = `<div class="lgd"><span class="k-sq" style="background:rgba(245,184,61,.35);border:2px solid #f5b83d"></span>Your custom solar area</div>`;
}

let farmMarkers = new Map();
function drawFarm(a) {
  const names = state.D.names;
  farmMarkers = new Map();
  for (const f of a.farms_all) {
    if (f.ok) continue;
    // a dot, not the patch's bounding box: the box covered far more land than the patch (often farmland)
    L.circleMarker([f.lat, f.lon], { pane: "analysis", radius: 3.5, weight: 1, color: "#8792a8", fillColor: "#8792a8", fillOpacity: 0.5, bubblingMouseEvents: false })
      .bindTooltip(`<div class="tt">Open land, ${num(f.ha)} ha</div><div class="ts">Does not pass the screening: ${WHY[f.why] || f.why}</div>`, tip()).addTo(resultLayer);
  }
  for (const f of a.farms) farmMarkers.set(f.id, drawFarmSite(f, resultLayer));
  const s = a.substation;
  if (s) {
    L.polyline([[a.lat, a.lon], [s.lat, s.lon]], { pane: "analysis", color: "#ffd84d", weight: 1.6, dashArray: "2 6", interactive: false }).addTo(resultLayer);
    L.marker([s.lat, s.lon], { pane: "solar", keyboard: false, icon: L.divIcon({ className: "sub-ic", html: "⚡", iconSize: [18, 18], iconAnchor: [9, 9] }) })
      .bindTooltip(`<div class="tt">Nearest substation in OSM${s.name ? ": " + esc(s.name) : ""}</div><div class="ts">${num(s.dist_km, 1)} km from the pin${s.kv ? " · " + s.kv + " kV" : ""}</div>`, tip())
      .addTo(resultLayer);
  }
  $("legend-extra").innerHTML = `<div class="lgd"><span class="k-sq" style="background:rgba(76,209,138,.45);border:2px solid #4cd18a"></span>Candidate site (its own land only)</div>
    <div class="lgd"><span class="k-sq" style="background:rgba(195,155,255,.45);border:2px dashed ${PRIVATE_COLOR}"></span>Candidate on land OSM marks private</div>
    <div class="lgd"><span class="k-sq" style="background:#8792a8;border-radius:50%;width:8px;height:8px;margin:0 4px"></span>Open land that does not pass</div>
    <div class="lgd"><span style="width:16px;text-align:center">⚡</span>Nearest substation (OSM)</div>`;
}

// ---------------------------------------------------------------- sheets
function tabsHTML(mode) {
  return `<div class="tabs" role="tablist" aria-label="Analysis type">
    <button role="tab" class="rooftop" data-mode="rooftop" aria-selected="${mode === "rooftop"}">Rooftop solar</button>
    <button role="tab" class="farm" data-mode="farm" aria-selected="${mode === "farm"}">Solar farm</button></div>`;
}

function rooftopHTML(a) {
  const D = state.D, P = D.P, meta = D.meta, dd = state.base.districts[a.district], r = a.roofs, h = a.home;
  let html = `<div class="hero"><div class="big">${num(r.home)} <small>candidate home-size roofs</small></div>
    <div class="sub">for solar panels within ${a.r_km} km, plus ${num(r.larger)} larger roofs (an upper bound: not every roof is suitable)</div></div>`;
  if (h.system_kw !== null) {
    html += `<div class="card"><b>A typical home here</b><br>Roof about <b>${num(h.avg_roof_m2)} m²</b> → room for about <b>${num(h.system_kw, 1)} kW</b> of panels
      → <b>${kwh(h.kwh_year)}</b> a year (about ${num(h.kwh_year / 12)} kWh a month).</div>`;
  }
  html += `<div class="grid2">
    <div class="stat sun"><div class="v">${num(r.potential_mw, 1)} MW</div><div class="l">rooftop potential, all ${num(r.candidates)} roofs (upper bound)</div></div>
    <div class="stat sun"><div class="v">${kwh(r.potential_mwh * 1000).replace(" kWh", "")}</div><div class="l">kWh a year from those roofs${r.potential_mwh >= 1000 ? ` (${num(r.potential_gwh, 1)} GWh)` : ""}</div></div>
    <div class="stat"><div class="v">${num(a.big.length)}</div><div class="l">listed large roofs (≥ ${meta.grid.big_min_m2} m²), ${num(a.big_free)} with no solar mapped</div></div>
    <div class="stat solar"><div class="v">${num(a.osm.length)}</div><div class="l">solar sites mapped in OpenStreetMap in the circle</div></div></div>`;
  html += `<div class="note"><b>On the map:</b> the <b style="color:#ff9f43">orange dots</b> are large roofs (≥ ${meta.grid.big_min_m2} m², such as
    schools, offices, warehouses and sheds), the ${num(meta.grid.top_n)} largest in each district, taken from satellite building outlines. A dot is
    <b style="color:#3aa0ff">blue</b> when OpenStreetMap shows solar on or next to that roof. Orange only means no one has mapped panels there, not that it
    has none. Hover a dot for its size, kW and yearly kWh, or click a roof in the list to zoom to it. The bigger pulsing dot is your pin, the centre of
    the circle. These roofs are candidates, not checked on the ground: some may not be real buildings or usable roofs.</div>`;
  const rf = meta.roof_filter, pend = pendingHides().length;
  html += `<div class="card"><b>Greenhouses and farm sheds.</b> Long, narrow outlines (at most ${num(P.shed_max_width_m)} m wide and
    ${num(P.shed_min_length_ratio)} times longer), the usual shape of polytunnel greenhouses and poultry sheds, are already left off the list
    (${num(rf.long_shed)} of ${num(rf.before)} in Odisha${rf.hidden_by_hand ? `, plus ${num(rf.hidden_by_hand)} hidden by hand` : ""}). The shape rule misses square polyhouses
    and shade-nets: if an orange dot is one, switch to <b>Satellite</b>, click the dot and hide it.
    ${pend ? `<div style="margin-top:8px">You hid <b>${num(pend)}</b> ${pend === 1 ? "roof" : "roofs"} in this browser. To remove ${pend === 1 ? "it" : "them"} for everyone, download the list,
      save it as <code>app/data/roof_exclusions.csv</code> and rebuild the site (<code>python src/build_site.py</code>).</div>
      <div style="display:flex;gap:8px;margin-top:8px"><button class="btn primary" data-hr="dl">Download roof_exclusions.csv</button><button class="btn" data-hr="undo">Undo last</button></div>` : ""}</div>`;
  if (a.big.length) {
    html += `<div class="sect">Largest roofs here: good first calls (schools, offices, sheds)</div><div class="list">` +
      a.big.slice(0, 6).map((b, i) => `<button class="item" data-roof="${i}"><span><span class="t">${num(b.a)} m² roof</span><br><span class="s">${num(b.dist, 1)} km from the pin · ${b.k ? "solar mapped (OSM)" : "no solar mapped"}</span></span>
        <span class="r"><b>${num(b.kwp)} kW</b><br><span class="s">${kwh(b.mwh * 1000)}/yr</span></span></button>`).join("") + "</div>";
  }
  html += `<div class="sect">${esc(a.district)} district today</div>
    <div class="note"><b>${num(dd.installs)}</b> rooftop systems installed (${num(dd.capacity_mw, 1)} MW), using about ${pct(dd.penetration_pct, 2)} of the district's rooftop potential.</div>`;
  return html + `<div class="warn">Upper bound from building outlines: roof material, shading and strength are not in the data. The colours show how many roofs
    each 1.1 km square holds, not individual houses: switch the base map to <b>Satellite</b> (layers button) to look at the roofs. "No solar mapped" does not mean "no panels".</div>
    <div class="src">Default assumptions: ${num(P.usable_fraction * 100)}% of a roof usable, ${num(P.m2_per_kwp)} m² per kW, performance ratio ${P.performance_ratio},
    sunshine ${num(a.ghi, 2)} kWh/m²/day in ${esc(a.district)} (NASA POWER) → ${num(a.yield_kwh_per_kwp)} kWh per kW a year. Home-size = ${num(P.min_area_m2)}–${num(P.home_max_m2)} m².
    Buildings: Google-Microsoft Open Buildings by VIDA (ODbL). Same method as the Streamlit app's Site analysis.</div>`;
}

/** The way into the custom solar area tool from a panel (it is also in each candidate site's popup). */
const drawCTA = () => `<button class="draw-cta" type="button" data-draw="1">${FARM_SVG}<span><b>Draw your own solar area</b>
    <small>Draw rectangles or free shapes on the land: total area, solar panel area and the electricity it would make</small></span></button>`;
function farmHTML(a) {
  const D = state.D, P = D.P, meta = D.meta, f = a.farm, s = a.substation, fp = D.F;
  const why = {}; for (const p of a.farms_all) if (!p.ok) why[p.why] = (why[p.why] || 0) + 1;
  let html;
  if (f.patches) {
    html = `<div class="hero"><div class="big">${num(f.mw, 1)} <small>MW of solar farm</small></div>
      <div class="sub">could fit on ${num(f.patches)} open-land ${f.patches === 1 ? "patch" : "patches"} (${num(f.area_ha)} ha) within ${a.r_km} km</div></div>
      <div class="card farm">That land could generate about <b>${kwh(f.gwh * 1e6)}</b> a year (${num(f.gwh, 1)} GWh)${a.home.kwh_year
        ? `: as much as about <b>${num(f.gwh * 1e6 / a.home.kwh_year)}</b> typical ${num(a.home.system_kw, 1)} kW home rooftop systems here would make` : ""}.</div>`;
  } else {
    html = `<div class="hero"><div class="big">0 <small>patches pass</small></div>
      <div class="sub">${f.patches_any ? `${num(f.patches_any)} open-land ${f.patches_any === 1 ? "patch lies" : "patches lie"} here, but none passes the screening` : "No open-land patch of 20 ha or more has its centre in this circle"}.
      Try a bigger radius.</div></div>`;
  }
  html += drawCTA();
  html += `<div class="grid2">
    <div class="stat farm"><div class="v">${num(f.patches)} / ${num(f.patches_any)}</div><div class="l">patches passing / all open-land patches here</div></div>
    <div class="stat"><div class="v">${s ? num(s.dist_km, 1) + " km" : "–"}</div><div class="l">to the nearest substation mapped in OSM${s && s.kv ? ` (${s.kv} kV)` : ""}</div></div></div>`;
  if (Object.keys(why).length) {
    html += `<div class="note">Not passing: ${Object.entries(why).sort((p, q) => q[1] - p[1]).map(([k, n]) => `${n} ${WHY[k] || k}`).join(", ")}.</div>`;
  }
  if (a.farms.length) {
    html += `<div class="sect">Candidate sites (click to zoom)</div><div class="list">` +
      a.farms.slice(0, 8).map((p) => `<button class="item" data-farm="${p.id}"><span><span class="t">${num(p.ha, 1)} ha</span>${p.priv > 0 ? ` <b class="own-priv">· private (OSM)</b>` : ""}<br><span class="s">slope ${num(p.slope, 1)}% · cropland ${num(p.crop, 1)}% ·${num(p.sub_km, 1)} km to substation</span></span>
        <span class="r"><b>${num(p.mw, 1)} MW</b><br><span class="s">${kwh(p.gwh * 1e6)}/yr</span></span></button>`).join("") + "</div>";
  }
  const ow = meta.farm_ownership, ol = meta.farm_outlines;
  return html + `<div class="warn">Screening candidates, not sites: satellite land cover cannot show how land is used (grazing, fallow fields that look
    like grassland, forest land without trees), so check every site on imagery. Ownership is marked only where OpenStreetMap tags it
    (${num(ow.osm_areas_used.private + ow.osm_areas_used.public)} tagged areas in Odisha, snapshot ${esc(ow.osm_base.slice(0, 10))}); private land stays a candidate
    but is marked. "Not known" is the normal case: check the plots on Bhulekh. Outlines are each site's own 1-ha cells
    (${num(ol.without_outline)} of ${num(ol.targets)} sites could not be outlined exactly and show a marker only). MW is indicative.</div>
    <div class="src">Default screening: open land (shrub, grass, bare ground) with cropland ≤ ${fp.max_crop_share_pct}% of the patch, patch ≥ ${fp.min_area_ha} ha, slope (90th percentile) ≤ ${fp.max_slope_pct}%,
    ≤ ${fp.max_substation_km} km to an OSM substation, outside OSM protected areas, ≥ ${fp.min_dist_solar_plant_km} km from a mapped solar plant.
    ${fp.ha_per_mw} ha per MW (${esc(meta.farm_ha_per_mw_source)}). kWh = MW × ${num(a.yield_kwh_per_kwp)} kWh per kW a year (NASA POWER sunshine, performance ratio ${P.performance_ratio}).
    Land cover © ESA WorldCover 2021 (CC BY 4.0); slope from Copernicus DEM GLO-90 (© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the EU and ESA); OSM (ODbL).</div>`;
}

function showAnalysis() {
  const a = state.result, mode = state.mode;
  const cross = a.districts_in_circle.length > 1 ? `<div class="note">The circle crosses districts: ${a.districts_in_circle.map(esc).join(", ")}.</div>` : "";
  openSheet("analysis", `${mode === "farm" ? "Solar farm" : "Rooftop solar"} · ${a.r_km} km around`, esc(state.pin.label),
            tabsHTML(mode) + (mode === "farm" ? farmHTML(a) : rooftopHTML(a)) + cross);
  const body = $("sh-body");
  body.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => { if (b.dataset.mode !== state.mode) runAnalysis(b.dataset.mode); }));
  body.querySelector('[data-hr="dl"]')?.addEventListener("click", downloadHides);
  body.querySelector('[data-hr="undo"]')?.addEventListener("click", undoHide);
  body.querySelectorAll("[data-roof]").forEach((el) => el.addEventListener("click", () => {
    const b = a.big[+el.dataset.roof]; map.flyTo([b.lat, b.lon], 18, { duration: 0.8 });
  }));
  body.querySelectorAll("[data-farm]").forEach((el) => el.addEventListener("click", () => zoomToFarm(a.farms.find((x) => x.id === +el.dataset.farm))));
  body.querySelector("[data-draw]")?.addEventListener("click", startDraw);
}

// ---------------------------------------------------------------- double-click: everything in one district
// Rooftop and solar-farm POSSIBILITIES (candidates, upper bounds) for the whole district, drawn together, plus what is already
// there. Thousands of grid cells per district go on one canvas (no hover there; style.css lets the mouse through it).
let districtView = null, dvFarmMarkers = new Map();
const cellCanvas = L.canvas({ pane: "analysis", padding: 0.3 });
function clearDistrictView() {
  if (districtView) { map.removeLayer(districtView); districtView = null; }
  state.dview = null;
  if (!state.result && !state.custom) $("legend-extra").innerHTML = "";
}
async function showDistrictSolar(name) {
  const token = ++state.dviewToken;
  if (state.draw) endDraw(false);
  clearCustom(); clearAnalysis(); clearPin(); clearDistrictView();
  selectDistrict(name); showStateOutline(false);
  districtLayer.eachLayer((l) => {
    if (l.feature.properties.district === name)
      map.flyToBounds(l.getBounds(), { paddingTopLeft: [20, 70], paddingBottomRight: [wide() ? 480 : 20, wide() ? 20 : window.innerHeight * 0.55], duration: 0.8 });
  });
  openSheet("district", "District · all solar", esc(name), `<div class="note">Loading the roofs and open land of ${esc(name)}…</div>`);
  let D;
  try { D = await loadHeavy(); } catch {
    if (token === state.dviewToken) toast("The roof and land data could not load. Check the connection and try again.");
    return;
  }
  if (token !== state.dviewToken || state.sheet !== "district") return;   // the user moved on while the data loaded
  const a = analyseDistrict(visibleData(D), name);
  if (!a.ok) { toast(a.reason); return; }
  state.dview = a;
  drawDistrictSolar(a);
  showDistrictSheet(a);
}

function roofTip(b) {
  return `<div class="tt">Large roof · ${num(b.a)} m²</div><div>About <b>${num(b.kwp)} kW</b> of panels · ${kwh(b.mwh * 1000)} a year</div>
    <div class="ts">#${b.r} largest in ${esc(state.D.names[b.d])} · ${b.k ? "solar mapped on or next to it (OSM)" : "no solar mapped in OSM (it may still have panels)"}</div>
    <div class="ts">A candidate from satellite building outlines, not checked on the ground.</div>`;
}
function drawDistrictSolar(a) {
  const g = state.D.grid.grid_deg;
  districtView = L.layerGroup().addTo(map);
  const col = rampFor(a.cells.map((c) => c.home));
  for (const c of a.cells) {
    if (!c.cand) continue;
    L.rectangle([[c.lat - g / 2, c.lon - g / 2], [c.lat + g / 2, c.lon + g / 2]],
      { renderer: cellCanvas, interactive: false, stroke: false, fillColor: col(c.home), fillOpacity: 0.5 }).addTo(districtView);
  }
  for (const f of a.farms_all) {
    if (f.ok) continue;
    L.circleMarker([f.lat, f.lon], { renderer: cellCanvas, interactive: false, radius: 3, weight: 1, color: "#8792a8", fillColor: "#8792a8", fillOpacity: 0.55 })
      .addTo(districtView);
  }
  for (const b of a.big) {
    pinnable(L.circleMarker([b.lat, b.lon], { pane: "analysis", radius: 4.5, weight: 1.5, color: "#fff", fillColor: b.k ? "#3aa0ff" : "#ff9f43",
                                              fillOpacity: 1, bubblingMouseEvents: false })
      .bindTooltip(roofTip(b) + `<div class="ts">Click for its coordinates.</div>`, tip()), b.lat, b.lon, `Large roof · ${num(b.a)} m²`).addTo(districtView);
  }
  dvFarmMarkers = new Map(a.farms.map((f) => [f.id, drawFarmSite(f, districtView)]));
  const dot = (c) => `<span class="k-sq" style="background:${c};border:2px solid #fff;border-radius:50%;width:11px;height:11px"></span>`;
  $("legend-extra").innerHTML = `<div class="lgd"><span class="k-sq" style="background:linear-gradient(90deg,${RAMP.join(",")})"></span>Home-size roofs per 1.1 km square (brighter = more)</div>
    <div class="lgd">${dot("#ff9f43")}Large roof (≥ ${state.D.meta.grid.big_min_m2} m²), no solar mapped</div>
    <div class="lgd">${dot("#3aa0ff")}Large roof with solar mapped (OSM)</div>
    <div class="lgd"><span class="k-sq" style="background:rgba(76,209,138,.45);border:2px solid #4cd18a"></span>Solar farm candidate site</div>
    <div class="lgd"><span class="k-sq" style="background:#8792a8;border-radius:50%;width:8px;height:8px;margin:0 4px"></span>Open land that does not pass</div>`;
}

function showDistrictSheet(a) {
  const name = a.district, d = state.base.districts[name], meta = state.base.meta, tr = meta.state.tracker, P = state.D.P;
  const conv = Math.max(0, Math.min(100, d.conversion_pct || 0));
  let html = `<div style="display:flex;gap:8px;align-items:center;margin-bottom:10px"><span class="chip ${esc(d.tier)}">${esc(d.tier)} priority</span>
      <span class="note" style="margin:0">#${d.rank} of 30 districts to focus on</span></div>
    <div class="hero"><div class="big" style="color:var(--sun)">${num(d.potential_mw)} <small>MW possible on rooftops</small></div>
      <div class="sub">${num(d.candidates)} candidate roofs (${num(a.roofs.home)} home-size, ${num(a.roofs.larger)} larger) · about ${kwh(d.potential_gwh * 1e6)} a year · upper bound</div></div>
    <div class="hero"><div class="big" style="color:var(--farm)">${num(d.farm_mw)} <small>MW possible as solar farms</small></div>
      <div class="sub">${num(d.farm_patches)} of ${num(d.farm_patches_all)} open-land patches pass the screening (${num(d.farm_ha)} ha) · about ${kwh(d.farm_gwh * 1e6)} a year</div></div>
    ${drawCTA()}
    <div class="note">Two separate possibilities on different land, so they are not added together. Both are drawn on the map: click any spot,
      roof or site for its exact coordinates; click a farm site to zoom in and draw your own solar area.</div>
    <div class="grid2">
      ${a.home.system_kw !== null ? `<div class="stat sun"><div class="v">${num(a.home.system_kw, 1)} kW</div><div class="l">typical home system here (${num(a.home.avg_roof_m2)} m² roof) → ${kwh(a.home.kwh_year)} a year</div></div>` : ""}
      <div class="stat"><div class="v">${num(a.big.length)}</div><div class="l">listed large roofs (≥ ${meta.grid.big_min_m2} m²), ${num(a.big_free)} with no solar mapped</div></div>
      <div class="stat solar"><div class="v">${a.osm_panels + a.osm_plants}</div><div class="l">solar already mapped in OSM (${a.osm_panels} panel arrays, ${a.osm_plants} plants)</div></div>
      <div class="stat"><div class="v">${num(d.installs)}</div><div class="l">rooftop systems installed (${num(d.capacity_mw, 1)} MW, tracker)</div></div>
      <div class="stat"><div class="v">${pct(d.conversion_pct, 0)}</div><div class="l">of ${num(d.applications)} applications installed</div><div class="bar"><i style="width:${conv}%"></i></div></div>
      <div class="stat sun"><div class="v">${pct(d.penetration_pct, 2)}</div><div class="l">of rooftop potential used so far</div></div>
      <div class="stat"><div class="v">${num(d.ghi, 2)}</div><div class="l">kWh/m²/day of sunshine (NASA POWER) → ${num(d.yield)} kWh per kW a year</div></div>
      <div class="stat"><div class="v">${d.gap_pct > 0 ? "+" : ""}${pct(d.gap_pct, 0)}</div><div class="l">installs vs districts with a similar building stock</div></div></div>`;
  if (a.farms.length) {
    html += `<div class="sect">Solar farm candidate sites (click to zoom)</div><div class="list">` +
      a.farms.slice(0, 8).map((p) => `<button class="item" data-farm="${p.id}"><span><span class="t">${num(p.ha, 1)} ha</span>${p.priv > 0 ? ` <b class="own-priv">· private (OSM)</b>` : ""}<br><span class="s">${p.lat.toFixed(5)}, ${p.lon.toFixed(5)} · ${num(p.sub_km, 1)} km to substation</span></span>
        <span class="r"><b>${num(p.mw, 1)} MW</b><br><span class="s">${kwh(p.gwh * 1e6)}/yr</span></span></button>`).join("") + "</div>";
  }
  if (a.big.length) {
    html += `<div class="sect">Largest roofs (click to zoom)</div><div class="list">` +
      a.big.slice(0, 6).map((b, i) => `<button class="item" data-roof="${i}"><span><span class="t">${num(b.a)} m² roof</span><br><span class="s">${b.lat.toFixed(5)}, ${b.lon.toFixed(5)} · ${b.k ? "solar mapped (OSM)" : "no solar mapped"}</span></span>
        <span class="r"><b>${num(b.kwp)} kW</b><br><span class="s">${kwh(b.mwh * 1000)}/yr</span></span></button>`).join("") + "</div>";
  }
  html += `<div class="sect">Suggested focus (rules of thumb, not validated)</div><ul class="recs">${d.recs.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
    ${d.coverage_flag ? '<div class="warn">Building outlines look incomplete in this district: check coverage before acting on roof numbers.</div>' : ""}
    <div class="warn">Possibilities, not surveys: rooftop numbers are an upper bound from building outlines (roof material, shading and strength are not
      in the data), and farm sites are screening candidates to check on imagery and on Bhulekh.</div>
    <div class="src">Installs, applications, MW installed: PM Surya Ghar tracker (third-party, reads pmsuryaghar.gov.in), ${dateTxt(tr.as_on)}. Official state figure:
      ${num(meta.state.official.installs)} installs on ${dateTxt(meta.state.official.as_on)} (Lok Sabha USQ 1698). Potential: default assumptions (${num(P.usable_fraction * 100)}% of a roof usable,
      ${num(P.m2_per_kwp)} m² per kW; ${state.D.F.ha_per_mw} ha of land per MW; performance ratio ${P.performance_ratio}). Buildings: Google-Microsoft Open Buildings by VIDA (ODbL);
      land cover ESA WorldCover 2021 (CC BY 4.0); OSM (ODbL).</div>`;
  openSheet("district", "District · all solar", esc(name), html);
  const body = $("sh-body");
  body.querySelectorAll("[data-farm]").forEach((el) => el.addEventListener("click", () => zoomToFarm(a.farms.find((x) => x.id === +el.dataset.farm))));
  body.querySelectorAll("[data-roof]").forEach((el) => el.addEventListener("click", () => {
    const b = a.big[+el.dataset.roof]; map.flyTo([b.lat, b.lon], 18, { duration: 0.8 });
  }));
  body.querySelector("[data-draw]")?.addEventListener("click", startDraw);
}

function showState() {
  const meta = state.base.meta, s = meta.state, ds = state.base.districts, tr = s.tracker;
  clearAnalysis(); clearPin(); selectDistrict(null); showStateOutline(true);
  const top = Object.entries(ds).sort((p, q) => p[1].rank - q[1].rank);
  const html = `<div class="hero"><div class="big">${num(tr.installs)} <small>rooftop systems installed</small></div>
      <div class="sub">${num(tr.capacity_mw, 1)} MW · ${num(tr.applications)} applications · PM Surya Ghar tracker, ${dateTxt(tr.as_on)}</div></div>
    <div class="grid2">
      <div class="stat sun"><div class="v">${num(s.potential_mw)} MW</div><div class="l">rooftop potential on ${num(s.candidates)} roofs (upper bound)</div></div>
      <div class="stat sun"><div class="v">${pct(s.penetration_pct, 2)}</div><div class="l">of rooftop potential used so far</div></div>
      <div class="stat farm"><div class="v">${num(s.farm_mw)} MW</div><div class="l">solar farm land passing the screening (${num(s.farm_patches)} of ${num(s.farm_patches_all)} patches)</div></div>
      <div class="stat farm"><div class="v">${kwh(s.farm_gwh * 1e6).replace(" kWh", "")}</div><div class="l">kWh a year from that land (${num(s.farm_gwh)} GWh)</div></div>
      <div class="stat"><div class="v">${num(s.large_roofs)}</div><div class="l">listed large roofs (≥ ${meta.grid.big_min_m2} m²), ${num(s.large_roofs_free)} with no solar mapped</div></div>
      <div class="stat solar"><div class="v">${s.osm_panels + s.osm_plants}</div><div class="l">solar sites mapped in OSM (${s.osm_panels} panel arrays, ${s.osm_plants} plants)</div></div></div>
    <div class="note">Official figure: ${num(s.official.installs)} installations on ${dateTxt(s.official.as_on)} (Lok Sabha USQ 1698, MNRE). The tracker is newer but third-party.</div>
    <div class="sect">Districts to focus on first (click one)</div><div class="list">` +
    top.slice(0, 8).map(([n, d]) => `<button class="item" data-dist="${esc(n)}"><span><span class="t">#${d.rank} ${esc(n)}</span><br><span class="s">${num(d.installs)} installed · ${pct(d.penetration_pct, 2)} of potential used</span></span>
      <span class="r"><span class="chip ${esc(d.tier)}">${esc(d.tier)}</span></span></button>`).join("") + `</div>
    <div class="warn">Only ${s.osm_panels + s.osm_plants} solar sites are mapped in OpenStreetMap, against ${num(tr.installs)} installations, so most real panels are not on this map.
      Most of the blue dots sit in one spot in Rayagada, which looks like one site mapped row by row.</div>
    <div class="src">Priority: a weighted rank of four signals (adoption gap, low use of potential, low conversion, untapped MW), default weights.</div>`;
  openSheet("state", "State", "Odisha", html);
  $("sh-body").querySelectorAll("[data-dist]").forEach((el) => el.addEventListener("click", () => {
    showDistrictSolar(el.dataset.dist);
  }));
}

function showAbout() {
  const m = state.base.meta;
  openSheet("about", "About", "What this map shows", `
    <div class="note" style="color:var(--text)">Where solar is in Odisha today, and where more could go: on rooftops and on open land.</div>
    <div class="sect">How to use it</div>
    <ul class="recs"><li><b>Hover</b> a district or a city to see its name and solar numbers.</li>
      <li><b>Click</b> (tap) a spot, or search a place, for its exact coordinates (with a Copy button), then choose <b>Rooftop solar</b> or <b>Solar farm</b> around it.</li>
      <li><b>Double-click</b> (double-tap) a district to see all of its solar possibilities at once: rooftops and solar farm sites, with the district's numbers.</li>
      <li>Click a <b>solar farm site</b> to zoom in to it, then <b>Custom solar area</b>: draw rectangles or free shapes on the land to get its area, the panel area and the electricity it could make. Press <b>Done</b> when finished.</li>
      <li>The chart button shows the Odisha totals. <b>Esc</b> or × closes and clears. Only one panel shows at a time.</li></ul>
    <div class="sect">On the map</div>
    <ul class="recs"><li><span style="color:var(--solar)">Blue dots</span>: solar panels mapped in OpenStreetMap; panel icons: solar plants. Only ${m.state.osm_panels + m.state.osm_plants} are mapped,
      against ${num(m.state.tracker.installs)} installations, so most panels are not shown. Nobody publishes where each rooftop system is.</li>
      <li>Rooftop numbers come from 16.7 million building outlines (Google-Microsoft Open Buildings by VIDA), counted on a 1.1 km grid.</li>
      <li>Solar farm land comes from ESA WorldCover land cover, Copernicus DEM slope and OSM grid, water and protected areas.</li></ul>
    <div class="sect">Limits</div>
    <ul class="recs"><li>Numbers use the default assumptions. The full app (Streamlit, in the repository) lets you change them, and its Methods tab explains each one.</li>
      <li>Rooftop potential is an upper bound: roof material, shading and strength are not in the data.</li>
      <li>District installation numbers come from a third-party tracker of PM Surya Ghar; the official figure is shown next to them.</li></ul>
    <div class="src">Data: building footprints © Google-Microsoft Open Buildings by VIDA (ODbL 1.0); © OpenStreetMap contributors (ODbL 1.0); district boundaries
      DataMeet Census-2011 (CC BY 4.0, simplified); NASA Langley Research Center POWER Project; Lok Sabha USQ 1698 (MNRE); Solentra PM Surya Ghar tracker
      (third-party, ${dateTxt(m.as_on.tracker)}); land cover © ESA WorldCover project 2021 / contains modified Copernicus Sentinel data (2021) processed by the ESA WorldCover
      consortium (CC BY 4.0), Zanaga et al. 2022, doi:10.5281/zenodo.7254221; slope produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence
      and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA, all rights reserved; the organisations in charge of the Copernicus programme do not
      incur any liability for any use of it. Neither ESA nor Copernicus endorses this tool. Satellite base map © Esri and partners. Map library: Leaflet (BSD-2-Clause).
      <br><br>Source code and full data log (DATA.md): <a href="https://github.com/arnavkotnala/odisha-solar" target="_blank" rel="noopener">github.com/arnavkotnala/odisha-solar</a></div>`);
}

// ---------------------------------------------------------------- tools
$("t-state").addEventListener("click", () => { firstUse(); if (state.sheet === "state") closeSheet(); else showState(); });
$("t-about").addEventListener("click", () => { if (state.sheet === "about") closeSheet(); else showAbout(); });
$("t-review").addEventListener("click", () => { firstUse(); if (state.sheet === "review") closeSheet(); else { closeSheet(); review.enter(); } });
$("t-layers").addEventListener("click", () => setLayers($("layers").hidden));
function setBase(which) {
  document.querySelectorAll("[data-base]").forEach((x) => x.setAttribute("aria-checked", String(x.dataset.base === which)));
  if (which === "sat") { map.removeLayer(baseMap); baseSat.addTo(map); } else { map.removeLayer(baseSat); baseMap.addTo(map); }
}
document.querySelectorAll("[data-base]").forEach((b) => b.addEventListener("click", () => setBase(b.dataset.base)));
$("l-solar").addEventListener("change", (e) => { if (solarLayer) { if (e.target.checked) solarLayer.addTo(map); else map.removeLayer(solarLayer); } });
$("l-cities").addEventListener("change", (e) => { if (cityLayer) { if (e.target.checked) cityLayer.addTo(map); else map.removeLayer(cityLayer); } });
$("l-subs").addEventListener("change", (e) => { drawSubs(e.target.checked).catch(() => toast("Substations could not load.")); });
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || document.activeElement === $("q")) return;
  if (!$("layers").hidden) { setLayers(false); return; }
  if (state.draw) { if (state.draw.drag) cancelDrag(); else if (state.draw.pts.length) cancelShape(); else endDraw(true); return; }
  if (state.popupOpen) { map.closePopup(); return; }   // (a closing popup stays in the DOM while it fades, so track it)
  if (state.review) { review.escape(); return; }       // Esc cancels the current review step, never the whole review
  if (state.sheet) closeSheet();
});
document.addEventListener("mousedown", (e) => {
  if (!$("layers").hidden && !$("layers").contains(e.target) && !$("t-layers").contains(e.target)) setLayers(false);
});

// ---------------------------------------------------------------- search: place names (OSM) or "lat, lon"
const q = $("q"), sugg = $("sugg");
let index = null, shown = [], active = -1, placesPromise = null;
const TYPE_RANK = { district: 0, city: 1, town: 2, suburb: 3, village: 4, neighbourhood: 5, hamlet: 6 };
const norm = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9଀-୿]+/g, " ").trim();
function loadPlaces() {
  if (!placesPromise) placesPromise = getJSON("places.json").then((p) => {
    const names = p.district_names; index = [];
    for (const d of p.districts) index.push({ name: d[0], keys: [norm(d[0])], lat: d[1], lon: d[2], type: "district", dist: d[0] });
    for (const r of p.places) {
      const keys = [norm(r[0])]; if (r[1]) r[1].split("|").forEach((a) => keys.push(norm(a)));
      index.push({ name: r[0], keys, lat: r[2], lon: r[3], type: r[4], dist: names[r[5]] });
    }
    if (document.activeElement === q && q.value) render(q.value);
  }).catch(() => { placesPromise = null; toast("Place names could not load. You can still click the map or type coordinates."); });
  return placesPromise;
}
function coords(text) {
  const m = text.match(/^\s*(-?\d{1,2}(?:\.\d+)?)\s*°?\s*[NnSs]?\s*[,;\s]\s*(-?\d{2,3}(?:\.\d+)?)\s*°?\s*[EeWw]?\s*$/);
  return m ? { lat: +m[1], lon: +m[2] } : null;
}
function search(text) {
  const nq = norm(text); if (nq.length < 2 || !index) return [];
  const hits = [];
  for (const it of index) {
    let best = 9;
    for (const k of it.keys) { if (!k) continue; const s = k === nq ? 0 : k.startsWith(nq) ? 1 : (" " + k).includes(" " + nq) ? 2 : k.includes(nq) ? 3 : 9; if (s < best) best = s; }
    if (best < 9) hits.push([best, TYPE_RANK[it.type] ?? 7, it.name.length, it]);
  }
  hits.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
  return hits.slice(0, 8).map((h) => h[3]);
}
function render(text) {
  const c = coords(text);
  shown = c ? [{ name: `${c.lat}, ${c.lon}`, lat: c.lat, lon: c.lon, type: "coordinates", dist: "" }] : search(text);
  active = shown.length ? 0 : -1; sugg.innerHTML = "";
  if (!shown.length) {
    const li = document.createElement("li"); li.className = "empty";
    li.textContent = index ? "No place in Odisha matches. Try another spelling, or type lat, lon." : "Loading place names…"; sugg.appendChild(li);
  }
  shown.forEach((it, i) => {
    const li = document.createElement("li"); li.setAttribute("role", "option"); li.setAttribute("aria-selected", String(i === active));
    const nm = document.createElement("span"); nm.className = "nm";
    const t = text.trim().toLowerCase(), at = it.name.toLowerCase().indexOf(t);
    if (at >= 0 && t) nm.innerHTML = `${esc(it.name.slice(0, at))}<mark>${esc(it.name.slice(at, at + t.length))}</mark>${esc(it.name.slice(at + t.length))}`; else nm.textContent = it.name;
    const meta = document.createElement("span"); meta.className = "meta";
    meta.textContent = it.type === "district" ? "District" : it.type === "coordinates" ? "Go to point" : `${it.type} · ${it.dist}`;
    li.append(nm, meta); li.addEventListener("mousedown", (e) => { e.preventDefault(); choose(it); }); sugg.appendChild(li);
  });
  sugg.classList.add("open"); q.setAttribute("aria-expanded", "true");
}
function closeSugg() { sugg.classList.remove("open"); q.setAttribute("aria-expanded", "false"); active = -1; }
function choose(it) {
  closeSugg(); q.blur(); firstUse();
  if (!inOdisha(it.lat, it.lon)) { toast("That point is outside Odisha (about 17.8–22.6 °N, 81.4–87.5 °E)."); return; }
  q.value = it.name;
  const label = it.type === "district" ? `${it.name} (district centre)` : it.type === "coordinates" ? `Point ${it.name}` : `${it.name} (${it.type}, ${it.dist})`;
  let z = it.type === "district" ? 9 : 12;
  if (state.draw) {                  // while drawing, a search only moves the map, and not below the drawing zoom limit
    if (z < map.getMinZoom()) { z = map.getMinZoom(); warnZoom(); }
    map.flyTo([it.lat, it.lon], z, { duration: 0.9 });
    return;
  }
  map.flyTo([it.lat, it.lon], z, { duration: 0.9 });
  map.once("moveend", () => pickPoint(it.lat, it.lon, label));
}
let searchTimer = null;
q.addEventListener("focus", loadPlaces);
q.addEventListener("input", () => {
  clearTimeout(searchTimer);
  if (norm(q.value).length < 2 && !coords(q.value)) { closeSugg(); return; }
  searchTimer = setTimeout(() => render(q.value), 80);
});
q.addEventListener("keydown", (e) => {
  const move = (k) => { if (!shown.length) return; active = (active + k + shown.length) % shown.length; [...sugg.children].forEach((li, i) => li.setAttribute("aria-selected", String(i === active))); };
  if (e.key === "ArrowDown") { e.preventDefault(); if (sugg.classList.contains("open")) move(1); else render(q.value); }
  else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
  else if (e.key === "Enter") { e.preventDefault(); if (!sugg.classList.contains("open")) render(q.value); if (shown.length) choose(shown[Math.max(active, 0)]); }
  else if (e.key === "Escape") { closeSugg(); q.blur(); }
});
q.addEventListener("blur", () => setTimeout(closeSugg, 120));

// ---------------------------------------------------------------- start
(async () => {
  try {
    await loadBase();
  } catch (err) {
    $("loader").innerHTML = `<span>The map data could not load (${esc(err.message)}). Please reload the page.</span>`;
    return;
  }
  drawDistricts(); drawSolar(); drawCities();
  review = initReview({ map, state, $, esc, toast, openSheet, closeSheet, setBase, getJSON, tip, solarMarkers,
                        solarLayer: () => solarLayer, showSolar: (on) => { if (on && $("l-solar").checked) solarLayer.addTo(map); else map.removeLayer(solarLayer); } });
  $("loader").classList.add("done");
  // fetch the analysis data in the background so the first analysis is instant
  const idle = window.requestIdleCallback || ((f) => setTimeout(f, 600));
  idle(() => { loadHeavy().catch(() => {}); loadPlaces(); });
  window.__solarMap = { map, state, solarMarkers, ready: () => loadHeavy(), hiddenRoofs: () => hiddenRoofs };   // used by the browser test
})();
