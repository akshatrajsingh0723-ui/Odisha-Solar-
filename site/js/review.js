// Review mode: a person looks at satellite imagery and (1) corrects solar plant positions, (2) labels the validation samples.
// Nothing is guessed by a model and no imagery is saved: the page only records what the person chooses, keeps it in this
// browser (localStorage) and downloads it as CSV in the project's exact formats:
//   corrections -> data/corrections/solar_corrections.csv (src/solar_positions.py checks and applies it)
//   roof / farm labels -> docs/validation/roof_sample.csv, farm_sample.csv (docs/validation/LABELLING_GUIDE.md; the report
//   src/validation_report.py computes the precision). Columns and allowed values come from site/data/review.json, which
//   src/build_site.py writes from src/validation_common.py and src/solar_positions.py, so they cannot drift.

const LS = { corr: "osm-review-corrections", roof: "osm-review-labels-roof", farm: "osm-review-labels-farm", who: "osm-review-checker" };
const IMAGERY = "Esri World Imagery";
export const GROUND_LEVEL = /street\s*-?\s*view|photo\s*sphere|mapillary|kartaview/i;   // = validation_report.GROUND_LEVEL_RE
const LAT_RANGE = [17.5, 22.8], LON_RANGE = [81.2, 87.7];   // same check as src/solar_positions.py
const REASONS = ["marker beside the panels", "outline does not match the panels", "not a solar installation", "missing from OpenStreetMap"];

const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
const save = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode: kept until reload */ } };

/** CSV text: quote a field only when it needs it (comma, quote, newline), like Python's csv module. */
export function toCSV(cols, rows) {
  const f = (v) => { const s = String(v ?? ""); return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  return [cols.join(","), ...rows.map((r) => cols.map((c) => f(r[c])).join(","))].join("\n") + "\n";
}
export function download(name, text) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  a.download = name; document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}
/** YYYY, YYYY-MM or YYYY-MM-DD that exists and is not in the future, or "unknown" (the report's own rule). */
export function imageryDateOk(s, today = new Date()) {
  if (s === "unknown") return true;
  const m = /^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$/.exec(s);
  if (!m) return false;
  const y = +m[1], mo = m[2] ? +m[2] : 1, d = m[3] ? +m[3] : 1;
  if (mo < 1 || mo > 12) return false;
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return false;
  return dt <= today;
}

export function initReview(ctx) {
  const { map, state, $, esc, toast, openSheet, setBase, getJSON, solarMarkers } = ctx;
  const R = { cfg: null, tab: "plants", layer: L.layerGroup(), pick: null, step: null, verts: [], sketch: null, ghost: null,
              prevBase: "map", idx: { roof: 0, farm: 0 }, popups: new Map(), form: {} };
  const FORM_IDS = ["rv-reason", "rv-who", "rv-img", "rv-date", "rv-notes", "rv-kind", "rv-name"];
  // a drawn pin (Leaflet's default marker needs image files the site does not ship)
  const PIN = L.divIcon({ className: "rv-pin", html: '<svg viewBox="0 0 24 24" width="26" height="26"><circle cx="12" cy="12" r="9" fill="none" stroke="#f5b83d" stroke-width="3"/><circle cx="12" cy="12" r="2.5" fill="#f5b83d"/></svg>',
                          iconSize: [26, 26], iconAnchor: [13, 13] });
  let corr = load(LS.corr, []);
  const labels = { roof: load(LS.roof, {}), farm: load(LS.farm, {}) };

  // ------------------------------------------------------------ enter / leave
  async function enter() {
    if (!R.cfg) {
      try { R.cfg = await getJSON("review.json"); } catch { toast("Review data could not load."); return; }
    }
    state.review = true; map.closePopup();
    R.prevBase = document.querySelector('[data-base="sat"]').getAttribute("aria-checked") === "true" ? "sat" : "map";
    setBase("sat");
    R.layer.addTo(map);
    // in review a click on a solar marker selects it instead of opening its popup
    for (const [key, o] of solarMarkers) {
      if (!o.marker) continue;
      R.popups.set(key, o.marker.getPopup()); o.marker.unbindPopup();
      o.marker.on("click", onMarker);
    }
    map.on("click", onMapClick);
    map.getContainer().classList.add("reviewing");
    render();
  }
  function exit() {
    cancelStep();
    state.review = false;
    for (const [key, o] of solarMarkers) {
      if (!o.marker) continue;
      o.marker.off("click", onMarker);
      if (R.popups.has(key)) o.marker.bindPopup(R.popups.get(key));
    }
    R.popups.clear(); R.pick = null;
    map.off("click", onMapClick);
    R.layer.clearLayers(); map.removeLayer(R.layer);
    map.getContainer().classList.remove("reviewing");
    ctx.showSolar(true);
    setBase(R.prevBase);
  }
  /** Esc: cancel the current step (move, outline, add), never the whole review. */
  function escape() {
    if (R.step) { cancelStep(); render(); toast("Cancelled."); return; }
    if (R.pick) { R.pick = null; R.layer.clearLayers(); render(); return; }
    toast("Close the panel (×) to leave review mode.");
  }

  // ------------------------------------------------------------ sheet
  function render() {
    // keep what was typed when the panel is drawn again (dragging a pin, adding a corner)
    if (R.keep) for (const id of FORM_IDS) if ($(id)) R.form[id] = $(id).value;
    R.keep = true;
    const tabs = [["plants", "Fix plants"], ["roof", "Label roofs"], ["farm", "Label farm land"]]
      .map(([k, t]) => `<button role="tab" aria-selected="${R.tab === k}" data-rv-tab="${k}">${t}</button>`).join("");
    const body = R.tab === "plants" ? plantsHTML() : labelHTML(R.tab);
    openSheet("review", "Review on satellite imagery", "Review mode", `<div class="rv-tabs" role="tablist">${tabs}</div>${body}`);
    bind();
    ctx.showSolar(R.tab === "plants");   // label blind: no OSM solar on screen while labelling (LABELLING_GUIDE rule 4)
    if (R.tab !== "plants") showSample(R.tab);
  }
  function bind() {
    const b = $("sh-body");
    b.querySelectorAll("[data-rv-tab]").forEach((x) => x.addEventListener("click", () => {
      cancelStep(); R.pick = null; R.layer.clearLayers(); R.tab = x.dataset.rvTab; fresh(); render();
    }));
    b.querySelectorAll("[data-act]").forEach((x) => x.addEventListener("click", () => act(x.dataset.act, x)));
    b.querySelectorAll("[data-val]").forEach((x) => x.addEventListener("click", () => {
      x.parentElement.querySelectorAll("[data-val]").forEach((y) => y.setAttribute("aria-checked", String(y === x)));
    }));
  }
  const who = () => load(LS.who, "");
  const field = (id, label, value, extra = "") =>
    `<label class="rv-f"><span>${label}</span><input id="${id}" value="${esc(R.form[id] ?? value)}" ${extra}></label>`;
  const common = (d = {}) => `
    ${field("rv-who", "Your initials (checker)", d.checker || who(), 'maxlength="6" autocomplete="off" placeholder="e.g. AK"')}
    ${field("rv-img", "Imagery", d.imagery || IMAGERY)}
    ${field("rv-date", "Imagery date (YYYY, YYYY-MM, YYYY-MM-DD or unknown)", d.imagery_date || "unknown")}
    ${field("rv-notes", "Notes (optional)", d.notes || "")}`;
  const fresh = () => { R.form = {}; R.keep = false; };   // the next render starts from the defaults
  const val = (id) => ($(id)?.value ?? "").trim();

  // ------------------------------------------------------------ plants
  function plantsHTML() {
    let top;
    if (R.step === "add") top = `<div class="card">Click the map where the missing installation is. <span class="note">Esc cancels.</span></div>`;
    else if (!R.pick) {
      top = `<p class="note">Switch on a sharp view and zoom in. Click a <b>plant icon</b> or <b>panel dot</b> that is not on the panels to
        correct it, or add one that OpenStreetMap is missing. Outlines in blue are OpenStreetMap's own shapes.</p>
        <button class="btn" data-act="add">+ Add a missing solar installation</button>`;
    } else {
      const p = R.pick, s = p.row;
      const what = p.add ? "New installation" : `${s.kind === "plant" ? "Solar plant" : "Solar panels"}${s.name ? ": " + esc(s.name) : ""}`;
      const moved = p.lat !== undefined ? `<div class="card">New position <b>${p.lat.toFixed(6)}, ${p.lon.toFixed(6)}</b></div>` : "";
      const outl = p.wkt ? `<div class="card">New outline: ${R.verts.length} corners</div>` : "";
      const drawing = R.step === "outline"
        ? `<div class="card">Click the corners of the panel area in order (${R.verts.length} so far).
             <div class="rv-row"><button class="btn" data-act="undo">Undo corner</button><button class="btn" data-act="finish">Finish outline</button></div>
             <span class="note">Esc cancels.</span></div>` : "";
      const actions = p.add
        ? `<label class="rv-f"><span>Kind</span><select id="rv-kind">${R.cfg.corrections.kinds.map((k) => `<option>${k}</option>`).join("")}</select></label>
           ${field("rv-name", "Name (optional)", "")}`
        : `<div class="rv-row">
             <button class="btn" data-act="move" aria-pressed="${R.step === "move"}">Move</button>
             <button class="btn" data-act="outline" aria-pressed="${R.step === "outline"}">Draw outline</button>
             <button class="btn" data-act="hide" aria-pressed="${p.action === "hide"}">Not solar</button></div>`;
      top = `<div class="card"><b>${what}</b><br><span class="note">${p.add ? "" : `${s.type}/${s.id} · `}${R.step === "move"
        ? "Drag the pin onto the panels." : ""}</span></div>${actions}${drawing}${moved}${outl}
        <label class="rv-f"><span>Reason</span><input id="rv-reason" list="rv-reasons" value="${esc(R.form["rv-reason"] ?? "")}"></label>
        <datalist id="rv-reasons">${REASONS.map((r) => `<option value="${r}">`).join("")}</datalist>
        ${common()}
        <div class="rv-row"><button class="btn primary" data-act="save-corr">Save correction</button><button class="btn" data-act="drop">Cancel</button></div>`;
    }
    const list = corr.length
      ? `<ol class="rv-list">${corr.map((c, i) => `<li><b>${esc(c.action)}</b> ${esc(c.osm_type)}/${esc(c.osm_id)} · ${esc(c.reason)}
          <button class="x-s" data-act="del-corr" data-i="${i}" aria-label="Remove">×</button></li>`).join("")}</ol>
         <div class="rv-row"><button class="btn primary" data-act="dl-corr">Download corrections CSV</button></div>
         <p class="note">Add these rows to <code>data/corrections/solar_corrections.csv</code> (keep its header once), then run
         <code>python src/solar_positions.py</code> and <code>python src/build_site.py</code>. They are kept in this browser until you remove them.</p>`
      : `<p class="note">No corrections yet.</p>`;
    return `${top}<h3 class="rv-h">Saved in this browser (${corr.length})</h3>${list}`;
  }
  function onMarker(e) {
    L.DomEvent.stopPropagation(e);
    if (R.tab !== "plants" || R.step === "add") return;
    const f = e.target.feature, o = solarMarkers.get(`${f.type}/${f.id}`);
    cancelStep(); R.layer.clearLayers(); fresh();
    R.pick = { row: o.row, key: `${f.type}/${f.id}` };
    R.layer.addLayer(L.circleMarker([o.row.lat, o.row.lon], { pane: "pin", radius: 14, color: "#f5b83d", weight: 2, fill: false, interactive: false }));
    render();
  }
  function onMapClick(e) {
    if (R.tab !== "plants") return;
    const { lat, lng } = e.latlng;
    if (R.step === "add") {
      R.step = null; R.layer.clearLayers(); fresh();
      R.pick = { add: true, row: { kind: "plant" }, lat, lon: lng };
      R.layer.addLayer(L.marker([lat, lng], { pane: "pin", draggable: true, icon: PIN }).on("dragend", (ev) => {
        const p = ev.target.getLatLng(); R.pick.lat = p.lat; R.pick.lon = p.lng; render();
      }));
      render();
    } else if (R.step === "outline") {
      R.verts.push([lat, lng]); drawSketch(); render();
    }
  }
  function drawSketch() {
    if (R.sketch) R.layer.removeLayer(R.sketch);
    R.sketch = (R.verts.length >= 3 ? L.polygon : L.polyline)(R.verts, { pane: "pin", color: "#f5b83d", weight: 2, dashArray: "5 4", fillOpacity: 0.12, interactive: false });
    R.layer.addLayer(R.sketch);
  }
  function cancelStep() {
    if (R.ghost) { R.layer.removeLayer(R.ghost); R.ghost = null; }
    if (R.step === "outline" && R.sketch && !R.pick?.wkt) { R.layer.removeLayer(R.sketch); R.sketch = null; R.verts = []; }
    R.step = null;
    map.getContainer().classList.remove("drawing");
  }
  function act(a, el) {
    const p = R.pick;
    if (a === "add") { R.pick = null; R.layer.clearLayers(); R.step = "add"; map.getContainer().classList.add("drawing"); render(); return; }
    if (a === "drop") { cancelStep(); R.pick = null; R.layer.clearLayers(); fresh(); render(); return; }
    if (a === "move" && p) {
      cancelStep(); p.action = "move"; delete p.wkt; R.step = "move";
      R.ghost = L.marker([p.lat ?? p.row.lat, p.lon ?? p.row.lon], { pane: "pin", draggable: true, autoPan: true, icon: PIN })
        .on("dragend", (ev) => { const q = ev.target.getLatLng(); p.lat = q.lat; p.lon = q.lng; R.step = "move"; render(); });
      R.layer.addLayer(R.ghost); render(); return;
    }
    if (a === "outline" && p) {
      cancelStep(); p.action = "outline"; delete p.lat; delete p.lon; delete p.wkt;
      R.verts = []; if (R.sketch) { R.layer.removeLayer(R.sketch); R.sketch = null; }
      R.step = "outline"; map.getContainer().classList.add("drawing"); render(); return;
    }
    if (a === "undo") { R.verts.pop(); drawSketch(); render(); return; }
    if (a === "finish") {
      if (R.verts.length < 3) { toast("An outline needs at least 3 corners."); return; }
      const ring = [...R.verts, R.verts[0]].map(([y, x]) => `${x.toFixed(6)} ${y.toFixed(6)}`).join(", ");
      p.wkt = `POLYGON ((${ring}))`; R.step = null; map.getContainer().classList.remove("drawing"); render(); return;
    }
    if (a === "hide" && p) { cancelStep(); p.action = "hide"; delete p.lat; delete p.lon; delete p.wkt; render(); el && toast("Marked as not solar: add a reason and save."); return; }
    if (a === "save-corr") { saveCorrection(); return; }
    if (a === "del-corr") { corr.splice(+el.dataset.i, 1); save(LS.corr, corr); render(); return; }
    if (a === "dl-corr") { download("solar_corrections_new.csv", toCSV(R.cfg.corrections.columns, corr)); return; }
    if (a === "lab-save") { saveLabel(R.tab); return; }
    if (a === "lab-prev") { R.idx[R.tab] = Math.max(0, R.idx[R.tab] - 1); fresh(); render(); return; }
    if (a === "lab-next") { R.idx[R.tab] = Math.min(nextOpen(R.tab), R.idx[R.tab] + 1); fresh(); render(); return; }
    if (a === "lab-dl") { downloadLabels(R.tab); return; }
  }
  function saveCorrection() {
    const p = R.pick; if (!p) return;
    const reason = val("rv-reason"), checker = val("rv-who"), date = val("rv-date");
    // keep what is typed so far if the form is drawn again (render) after a refusal
    p.reason = reason;
    const action = p.add ? "add" : p.action;
    if (!action) { toast("Choose Move, Draw outline or Not solar first."); return; }
    if (action === "move" && p.lat === undefined) { toast("Drag the pin onto the panels first."); return; }
    if (action === "outline" && !p.wkt) { toast("Finish the outline first (at least 3 corners)."); return; }
    if (!reason) { toast("Write the reason."); return; }
    if (!checker) { toast("Write your initials (checker)."); return; }
    if (!imageryDateOk(date)) { toast("Imagery date: YYYY, YYYY-MM, YYYY-MM-DD (a real, past date) or unknown."); return; }
    if (p.lat !== undefined && !(p.lat >= LAT_RANGE[0] && p.lat <= LAT_RANGE[1] && p.lon >= LON_RANGE[0] && p.lon <= LON_RANGE[1])) {
      toast("That point is outside Odisha."); return;
    }
    save(LS.who, checker);
    const nextManual = 1 + Math.max(0, ...corr.filter((c) => c.osm_type === "manual").map((c) => +c.osm_id));
    const row = {
      osm_type: p.add ? "manual" : p.row.type, osm_id: p.add ? String(nextManual) : String(p.row.id), action,
      kind: p.add ? val("rv-kind") : "", name: p.add ? val("rv-name") : "",
      lat: p.lat !== undefined ? p.lat.toFixed(6) : "", lon: p.lon !== undefined ? p.lon.toFixed(6) : "", wkt: p.wkt || "",
      checker, imagery: val("rv-img"), imagery_date: date, reason, notes: val("rv-notes"),
    };
    corr = corr.filter((c) => !(c.osm_type === row.osm_type && c.osm_id === row.osm_id));   // one row per feature
    corr.push(row); save(LS.corr, corr);
    cancelStep(); R.pick = null; R.layer.clearLayers(); fresh(); render();
    toast("Correction saved in this browser. Download the CSV when you are done.");
  }

  // ------------------------------------------------------------ validation labels (roof / farm samples)
  const rowsOf = (t) => R.cfg[t].sample.rows.map((r) => Object.fromEntries(R.cfg[t].sample.cols.map((c, i) => [c, r[i]])));
  const isDone = (t, id) => !!labels[t][id];
  /** Labels go in order (LABELLING_GUIDE rule 3): the first row without a label is the furthest one can go. */
  const nextOpen = (t) => { const rows = rowsOf(t); const i = rows.findIndex((r) => !isDone(t, r.sample_id)); return i < 0 ? rows.length - 1 : i; };
  function labelHTML(t) {
    const rows = rowsOf(t), i = Math.min(R.idx[t], nextOpen(t)); R.idx[t] = i;
    const r = rows[i], have = labels[t][r.sample_id] || {}, done = rows.filter((x) => isDone(t, x.sample_id)).length;
    const size = t === "roof" ? `outline about ${Math.round(+r.area_in_meters)} m²` : `patch of ${(+r.area_ha).toFixed(1)} ha`;
    const groups = Object.entries(R.cfg[t].labels).map(([col, vals]) => `
      <div class="rv-q"><span>${esc(col.replace(/^label_/, "").replace(/_/g, " "))}</span>
        <div class="rv-seg" role="radiogroup" data-col="${col}">${vals.map((v) =>
          `<button role="radio" data-val="${v}" aria-checked="${have[col] === v}">${v.replace(/_/g, " ")}</button>`).join("")}</div></div>`).join("");
    return `<p class="note">${t === "roof" ? "Is there a real building at the ring, roughly this size? What roof, and are panels on it?"
        : "Is the land around the point mostly open?"} Follow <code>docs/validation/LABELLING_GUIDE.md</code>: in order, top-down only, and
        unsure is a fine answer. Mapped solar is hidden while you label.</p>
      <div class="card"><b>${esc(r.sample_id)}</b> of ${rows.length} · ${esc(r.district)} · ${size}<br>
        <span class="note">${esc(r.lat)}, ${esc(r.lon)} · ${done} of ${rows.length} labelled</span></div>
      ${groups}
      ${common(have)}
      <div class="rv-row"><button class="btn" data-act="lab-prev" ${i === 0 ? "disabled" : ""}>‹ Back</button>
        <button class="btn primary" data-act="lab-save">Save and next</button>
        <button class="btn" data-act="lab-next" ${i >= nextOpen(t) ? "disabled" : ""}>Skip ahead ›</button></div>
      <div class="rv-row"><button class="btn" data-act="lab-dl" ${done ? "" : "disabled"}>Download ${t === "roof" ? "roof_sample" : "farm_sample"}.csv</button></div>
      <p class="note">Replace <code>docs/validation/${t === "roof" ? "roof" : "farm"}_sample.csv</code> with the download, then run
        <code>python src/validation_report.py</code>. Labels stay in this browser until then.</p>`;
  }
  function showSample(t) {
    const r = rowsOf(t)[R.idx[t]], lat = +r.lat, lon = +r.lon;
    R.layer.clearLayers();
    const radius = t === "roof" ? Math.max(8, Math.sqrt(+r.area_in_meters) * 0.7) : Math.sqrt((+r.area_ha * 1e4) / Math.PI);
    R.layer.addLayer(L.circle([lat, lon], { pane: "pin", radius, color: "#f5b83d", weight: 2, dashArray: "6 5", fill: false, interactive: false }));
    map.flyTo([lat, lon], t === "roof" ? 18 : 15.5, { duration: 0.8 });
  }
  function saveLabel(t) {
    const rows = rowsOf(t), r = rows[R.idx[t]], out = {};
    for (const col of Object.keys(R.cfg[t].labels)) {
      const on = $("sh-body").querySelector(`[data-col="${col}"] [aria-checked="true"]`);
      if (!on) { toast(`Choose a value for "${col.replace(/^label_/, "").replace(/_/g, " ")}".`); return; }
      out[col] = on.dataset.val;
    }
    out.imagery = val("rv-img"); out.imagery_date = val("rv-date"); out.checker = val("rv-who"); out.notes = val("rv-notes");
    if (!out.imagery) { toast("Write the imagery used."); return; }
    if (GROUND_LEVEL.test(out.imagery)) { toast("Top-down imagery only (no Street View or ground photos)."); return; }
    if (!imageryDateOk(out.imagery_date)) { toast("Imagery date: YYYY, YYYY-MM, YYYY-MM-DD (a real, past date) or unknown."); return; }
    if (!out.checker) { toast("Write your initials (checker)."); return; }
    save(LS.who, out.checker);
    labels[t][r.sample_id] = out; save(LS[t], labels[t]);
    R.idx[t] = Math.min(rows.length - 1, R.idx[t] + 1);
    fresh(); render();
    if (rows.every((x) => isDone(t, x.sample_id))) toast("All rows labelled. Download the CSV.");
  }
  function downloadLabels(t) {
    const cols = R.cfg[t].columns, rows = rowsOf(t).map((r) => ({ ...r, ...(labels[t][r.sample_id] || {}) }));
    download(`${t === "roof" ? "roof" : "farm"}_sample.csv`, toCSV(cols, rows));
  }

  return { enter, exit, escape };
}
