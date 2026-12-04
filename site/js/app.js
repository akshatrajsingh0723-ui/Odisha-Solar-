// Odisha Solar Map: the page. Data: site/data/ (src/build_site.py). Sums inside a circle: analysis.js (tested against Python).
import { prepare, analyseArea, locateDistrict } from "./analysis.js";
import { initReview } from "./review.js";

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
                clickTimer: null, touched: false, review: false };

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
  state.sheet = kind;
  $("sh-kicker").textContent = kicker; $("sh-title").innerHTML = title; $("sh-body").innerHTML = html;
  const s = $("sheet"); s.hidden = false; s.style.animation = "none"; void s.offsetWidth; s.style.animation = "";
  $("sh-body").scrollTop = 0;
  $("t-state").classList.toggle("on", kind === "state"); $("t-about").classList.toggle("on", kind === "about");
  $("t-review").classList.toggle("on", kind === "review");
}
/** Close the panel and clear what it was about (selection, pin, analysis), so nothing stays on the map. */
function closeSheet() {
  if (state.sheet === "review" && review) review.exit();
  $("sheet").hidden = true; state.sheet = null;
  $("t-state").classList.remove("on"); $("t-about").classList.remove("on"); $("t-review").classList.remove("on");
  selectDistrict(null); showStateOutline(false); clearAnalysis(); clearPin();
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
    state.heavy = Promise.all(["cells.json", "roofs.json", "farms.json", "subs.json"].map(getJSON)).then(([cells, roofs, farms, subs]) => {
      const b = state.base;
      state.D = prepare({ meta: b.meta, cells, roofs, farms, solar: b.solar, subs, districts: b.geo });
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
      layer.bindTooltip(`<div class="tt">${esc(name)}</div><div class="ts">Click for district stats · ${esc(d.tier)} priority (#${d.rank} of 30)</div>`,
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
    m.on("click", () => { firstUse(); pickPoint(lat, lon, `${name} (${kind}, ${dn})`); });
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
const inOdisha = (lat, lon) => locateDistrict(state.base.geo, lat, lon);
map.on("click", (e) => {
  if (!state.base || state.review) return;   // review mode handles its own clicks (review.js)
  clearTimeout(state.clickTimer);
  state.clickTimer = setTimeout(() => { firstUse(); pickPoint(e.latlng.lat, e.latlng.lng); }, CLICK_DELAY);
});
map.on("dblclick", (e) => {
  clearTimeout(state.clickTimer);
  if (!state.base || state.review) return;
  firstUse();
  if (!inOdisha(e.latlng.lat, e.latlng.lng)) { toast("Double-click inside Odisha to see the state totals."); return; }
  showState();
});

function pickPoint(lat, lon, label) {
  const district = inOdisha(lat, lon);
  if (!district) { toast("That spot is outside Odisha. The data cover Odisha's 30 districts only."); return; }
  clearAnalysis();
  showDistrict(district);
  placePin(lat, lon, label || `Point ${lat.toFixed(4)}, ${lon.toFixed(4)}`, district);
}

// ---------------------------------------------------------------- pin and the analysis chooser
let pinMarker = null, previewCircle = null;
const pinIcon = L.divIcon({ className: "", html: '<div class="pin"><span class="ring"></span><span class="dot"></span></div>', iconSize: [22, 22], iconAnchor: [11, 11] });
const HOUSE_SVG = `<svg viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="rgba(245,184,61,.16)"/><path d="M7 16l9-7 9 7" fill="none" stroke="#f5b83d" stroke-width="2.2" stroke-linejoin="round"/><path d="M10 15v9h12v-9" fill="none" stroke="#f5b83d" stroke-width="2.2"/><path d="M12.5 13.2l6-4.6 4 3.1-6 4.6z" fill="#3aa0ff"/></svg>`;
const FARM_SVG = `<svg viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="rgba(76,209,138,.16)"/><path d="M5 20l3-8h9l-3 8zM15 20l3-8h9l-3 8z" fill="#3aa0ff"/><path d="M10 20v4M20 20v4M4 25h24" stroke="#4cd18a" stroke-width="2" stroke-linecap="round"/><circle cx="24" cy="7" r="2.6" fill="#f5b83d"/></svg>`;

function placePin(lat, lon, label, district) {
  state.pin = { lat, lon, label, district };
  if (!pinMarker) pinMarker = L.marker([lat, lon], { icon: pinIcon, pane: "pin", keyboard: false }).addTo(map);
  else pinMarker.setLatLng([lat, lon]);
  drawPreview();
  const html = `<div class="pick">
    <div class="pt">${esc(label)}</div><div class="pc">${esc(district)} district · ${lat.toFixed(4)}, ${lon.toFixed(4)}</div>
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
  state.result = null; state.mode = null; $("legend-extra").innerHTML = "";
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
  const a = analyseArea(D, state.pin.lat, state.pin.lon, state.radius);
  if (!a.ok) { toast(a.reason); busy(false); return; }
  map.closePopup();
  clearAnalysis();
  districtLayer.eachLayer((l) => { l.closeTooltip(); if (l.feature.properties.district !== state.selected) l.setStyle(distStyle()); });
  if (previewCircle) { map.removeLayer(previewCircle); previewCircle = null; }
  state.result = a; state.mode = mode;
  resultLayer = L.layerGroup().addTo(map);
  const color = mode === "farm" ? "#4cd18a" : "#f5b83d";
  L.circle([a.lat, a.lon], { radius: a.r_km * 1000, pane: "analysis", color, weight: 2, dashArray: "6 6", fillColor: color, fillOpacity: 0.04, interactive: false }).addTo(resultLayer);
  if (mode === "farm") drawFarm(a); else drawRooftop(a);
  showAnalysis();
  map.flyToBounds(L.latLng(a.lat, a.lon).toBounds(a.r_km * 2000 * 1.05),
    { paddingTopLeft: [20, 70], paddingBottomRight: [wide() ? 480 : 20, wide() ? 20 : window.innerHeight * 0.55], duration: 0.8, maxZoom: 15 });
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
      <div class="ts">#${b.r} largest in ${esc(names[b.d])} · ${b.k ? "solar mapped on or next to it (OSM)" : "no solar mapped in OSM (it may still have panels)"}</div>`;
    L.rectangle([[b.y0, b.x0], [b.y1, b.x1]], { pane: "analysis", weight: 1.5, color: "#ff9f43", fillColor: "#ff9f43", fillOpacity: 0.25, bubblingMouseEvents: false })
      .bindTooltip(html, tip()).addTo(resultLayer);
    L.circleMarker([b.lat, b.lon], { pane: "analysis", radius: 5, weight: 2, color: "#fff", fillColor: b.k ? "#3aa0ff" : "#ff9f43", fillOpacity: 1, bubblingMouseEvents: false })
      .bindTooltip(html, tip()).addTo(resultLayer);
  }
  $("legend-extra").innerHTML = `<div class="lgd"><span class="k-sq" style="background:linear-gradient(90deg,${RAMP.join(",")})"></span>Home-size roofs per 1.1 km square (few → many)</div>
    <div class="lgd"><span class="k-sq" style="background:#ff9f43"></span>Listed large roof (≥ 500 m²)</div>`;
}

const WHY = { slope: "too steep", substation: "too far from a substation", protected: "touch a protected area", plant: "next to an existing plant", size: "too small" };
let farmMarkers = new Map();
function drawFarm(a) {
  const names = state.D.names;
  farmMarkers = new Map();
  for (const f of a.farms_all) {
    if (f.ok) continue;
    L.rectangle([[f.y0, f.x0], [f.y1, f.x1]], { pane: "analysis", weight: 1, color: "#8792a8", dashArray: "3 4", fillOpacity: 0, opacity: 0.7, bubblingMouseEvents: false })
      .bindTooltip(`<div class="tt">Open land, ${num(f.ha)} ha</div><div class="ts">Does not pass the screening: ${WHY[f.why] || f.why}</div>`, { ...tip(), sticky: true }).addTo(resultLayer);
  }
  const farmIcon = L.divIcon({ className: "plant-ic", html: PLANT_SVG.replaceAll("#3aa0ff", "#4cd18a"), iconSize: [24, 24], iconAnchor: [12, 12] });
  for (const f of a.farms) {
    const html = `<div class="tt">Solar farm candidate · ${num(f.ha, 1)} ha</div>
      <div>About <b>${num(f.mw, 1)} MW</b> · <b>${kwh(f.gwh * 1e6)}</b> a year</div>
      <div class="ts">Slope (90th pct.) ${num(f.slope, 1)}% · ${num(f.sub_km, 1)} km to a ${f.kv ? f.kv + " kV " : ""}substation · ${esc(names[f.d])}</div>
      <div class="ts">Outline = bounding box of the patch, not its exact shape.</div>`;
    L.rectangle([[f.y0, f.x0], [f.y1, f.x1]], { pane: "analysis", weight: 2, color: "#4cd18a", fillColor: "#4cd18a", fillOpacity: 0.18, bubblingMouseEvents: false })
      .bindTooltip(html, { ...tip(), sticky: true }).addTo(resultLayer);
    const m = L.marker([f.lat, f.lon], { icon: farmIcon, pane: "solar", keyboard: false }).bindTooltip(html, tip()).addTo(resultLayer);
    farmMarkers.set(f.id, m);
  }
  const s = a.substation;
  if (s) {
    L.polyline([[a.lat, a.lon], [s.lat, s.lon]], { pane: "analysis", color: "#ffd84d", weight: 1.6, dashArray: "2 6", interactive: false }).addTo(resultLayer);
    L.marker([s.lat, s.lon], { pane: "solar", keyboard: false, icon: L.divIcon({ className: "sub-ic", html: "⚡", iconSize: [18, 18], iconAnchor: [9, 9] }) })
      .bindTooltip(`<div class="tt">Nearest substation in OSM${s.name ? ": " + esc(s.name) : ""}</div><div class="ts">${num(s.dist_km, 1)} km from the pin${s.kv ? " · " + s.kv + " kV" : ""}</div>`, tip())
      .addTo(resultLayer);
  }
  $("legend-extra").innerHTML = `<div class="lgd"><span class="k-sq" style="background:rgba(76,209,138,.45);border:2px solid #4cd18a"></span>Open land that passes the screening</div>
    <div class="lgd"><span class="k-sq" style="border:1.5px dashed #8792a8"></span>Open land that does not pass</div>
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
  html += `<div class="grid2">
    <div class="stat farm"><div class="v">${num(f.patches)} / ${num(f.patches_any)}</div><div class="l">patches passing / all open-land patches here</div></div>
    <div class="stat"><div class="v">${s ? num(s.dist_km, 1) + " km" : "–"}</div><div class="l">to the nearest substation mapped in OSM${s && s.kv ? ` (${s.kv} kV)` : ""}</div></div></div>`;
  if (Object.keys(why).length) {
    html += `<div class="note">Not passing: ${Object.entries(why).sort((p, q) => q[1] - p[1]).map(([k, n]) => `${n} ${WHY[k] || k}`).join(", ")}.</div>`;
  }
  if (a.farms.length) {
    html += `<div class="sect">Candidate sites (click to zoom)</div><div class="list">` +
      a.farms.slice(0, 8).map((p) => `<button class="item" data-farm="${p.id}"><span><span class="t">${num(p.ha, 1)} ha</span><br><span class="s">slope ${num(p.slope, 1)}% · ${num(p.sub_km, 1)} km to substation</span></span>
        <span class="r"><b>${num(p.mw, 1)} MW</b><br><span class="s">${kwh(p.gwh * 1e6)}/yr</span></span></button>`).join("") + "</div>";
  }
  return html + `<div class="warn">Screening candidates, not sites: satellite land cover cannot show who owns the land or how it is used (grazing, fallow,
    forest land without trees). Outlines are bounding boxes. MW is indicative.</div>
    <div class="src">Default screening: open land (shrub, grass, bare ground), patch ≥ ${fp.min_area_ha} ha, slope (90th percentile) ≤ ${fp.max_slope_pct}%,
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
  body.querySelectorAll("[data-roof]").forEach((el) => el.addEventListener("click", () => {
    const b = a.big[+el.dataset.roof]; map.flyTo([b.lat, b.lon], 18, { duration: 0.8 });
  }));
  body.querySelectorAll("[data-farm]").forEach((el) => el.addEventListener("click", () => {
    const p = a.farms.find((x) => x.id === +el.dataset.farm);
    map.flyToBounds([[p.y0, p.x0], [p.y1, p.x1]], { paddingTopLeft: [40, 80], paddingBottomRight: [wide() ? 480 : 40, 40], maxZoom: 16, duration: 0.8 });
    const m = farmMarkers.get(p.id); if (m) setTimeout(() => m.openTooltip(), 900);
  }));
}

function showDistrict(name) {
  const d = state.base.districts[name], meta = state.base.meta, tr = meta.state.tracker;
  selectDistrict(name); showStateOutline(false);
  const conv = Math.max(0, Math.min(100, d.conversion_pct || 0));
  const html = `<div style="display:flex;gap:8px;align-items:center;margin-bottom:10px"><span class="chip ${esc(d.tier)}">${esc(d.tier)} priority</span>
      <span class="note" style="margin:0">#${d.rank} of 30 districts to focus on</span></div>
    <div class="hero"><div class="big">${num(d.installs)} <small>rooftop systems installed</small></div>
      <div class="sub">${num(d.capacity_mw, 1)} MW · ${num(d.added_7d)} added in the last 7 days · average ${num(d.avg_kw, 2)} kW</div></div>
    <div class="grid2">
      <div class="stat"><div class="v">${num(d.applications)}</div><div class="l">applications</div></div>
      <div class="stat"><div class="v">${pct(d.conversion_pct, 0)}</div><div class="l">of applications installed</div><div class="bar"><i style="width:${conv}%"></i></div></div>
      <div class="stat sun"><div class="v">${num(d.potential_mw)} MW</div><div class="l">rooftop potential (${num(d.candidates)} roofs, upper bound)</div></div>
      <div class="stat sun"><div class="v">${pct(d.penetration_pct, 2)}</div><div class="l">of that potential used so far</div></div>
      <div class="stat farm"><div class="v">${num(d.farm_mw)} MW</div><div class="l">solar farm land passing the screening (${num(d.farm_patches)} patches, ${kwh(d.farm_gwh * 1e6)}/yr)</div></div>
      <div class="stat solar"><div class="v">${d.osm_panels + d.osm_plants}</div><div class="l">solar sites mapped in OSM (${d.osm_panels} panel arrays, ${d.osm_plants} plants)</div></div>
      <div class="stat"><div class="v">${num(d.ghi, 2)}</div><div class="l">kWh/m²/day of sunshine (NASA POWER) → ${num(d.yield)} kWh per kW a year</div></div>
      <div class="stat"><div class="v">${d.gap_pct > 0 ? "+" : ""}${pct(d.gap_pct, 0)}</div><div class="l">installs vs districts with a similar building stock</div></div></div>
    <div class="sect">Suggested focus (rules of thumb, not validated)</div><ul class="recs">${d.recs.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
    ${d.coverage_flag ? '<div class="warn">Building outlines look incomplete in this district: check coverage before acting on roof numbers.</div>' : ""}
    <div class="card">Use the pin's menu to analyse <b>Rooftop solar</b> or a <b>Solar farm</b> around the spot you clicked.</div>
    <div class="src">Installs, applications, MW: PM Surya Ghar tracker (third-party, reads pmsuryaghar.gov.in), ${dateTxt(tr.as_on)}. Official state figure:
      ${num(meta.state.official.installs)} installs on ${dateTxt(meta.state.official.as_on)} (Lok Sabha USQ 1698). Potential and priority: the app's default assumptions.</div>`;
  openSheet("district", "District", esc(name), html);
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
    const n = el.dataset.dist;
    districtLayer.eachLayer((l) => { if (l.feature.properties.district === n) map.flyToBounds(l.getBounds(), { paddingTopLeft: [40, 80], paddingBottomRight: [wide() ? 480 : 40, 40], duration: 0.8 }); });
    showDistrict(n);
  }));
}

function showAbout() {
  const m = state.base.meta;
  openSheet("about", "About", "What this map shows", `
    <div class="note" style="color:var(--text)">Where solar is in Odisha today, and where more could go: on rooftops and on open land.</div>
    <div class="sect">How to use it</div>
    <ul class="recs"><li><b>Hover</b> a district or a city to see its name and solar numbers.</li>
      <li><b>Click</b> a spot (or search a place) to see the district's stats and drop a pin, then choose <b>Rooftop solar</b> or <b>Solar farm</b>.</li>
      <li><b>Double-click</b> the map (or the chart button) for the Odisha totals. <b>Esc</b> or × closes and clears.</li></ul>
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
$("t-layers").addEventListener("click", () => {
  const p = $("layers"), open = p.hidden; p.hidden = !open; $("t-layers").setAttribute("aria-expanded", String(open));
});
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
  if (!$("layers").hidden) { $("layers").hidden = true; $("t-layers").setAttribute("aria-expanded", "false"); return; }
  if (state.popupOpen) { map.closePopup(); return; }   // (a closing popup stays in the DOM while it fades, so track it)
  if (state.review) { review.escape(); return; }       // Esc cancels the current review step, never the whole review
  if (state.sheet) closeSheet();
});
document.addEventListener("mousedown", (e) => {
  if (!$("layers").hidden && !$("layers").contains(e.target) && !$("t-layers").contains(e.target)) { $("layers").hidden = true; $("t-layers").setAttribute("aria-expanded", "false"); }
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
  map.flyTo([it.lat, it.lon], it.type === "district" ? 9 : 12, { duration: 0.9 });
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
  window.__solarMap = { map, state, solarMarkers, ready: () => loadHeavy() };   // used by the browser test
})();
