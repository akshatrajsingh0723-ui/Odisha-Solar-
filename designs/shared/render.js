/* Shared, dependency-free renderers for every design variation.
 * Data: window.ODISHA (designs/shared/data.js, generated from the real app results).
 * Every component emits plain HTML/SVG with class hooks, so each design styles it with CSS only.
 * Colours come from CSS custom properties on :root (with green/white/yellow defaults):
 *   --seq-0 .. --seq-6   sequential ramp for the map (light -> dark)
 *   --gap-neg, --gap-mid, --gap-pos   diverging ramp for "gap vs expected"
 *   --line-inst, --line-apps, --dot-official   trend chart
 *   --tier-high, --tier-medium, --tier-low     priority tiers
 *   --axis, --grid, --ink                       chart chrome
 */
(function () {
  "use strict";
  const D = window.ODISHA;
  const byName = Object.fromEntries(D.districts.map((d) => [d.name, d]));
  const css = (name, fallback) =>
    (getComputedStyle(document.documentElement).getPropertyValue(name) || "").trim() || fallback;

  const fmt = {
    int: (n) => Math.round(n).toLocaleString("en-IN"),
    lakh: (n) => (n >= 1e5 ? (n / 1e5).toFixed(2) + " lakh" : Math.round(n).toLocaleString("en-IN")),
    pct: (n, d = 1) => n.toFixed(d) + "%",
    mw: (n) => Math.round(n).toLocaleString("en-IN") + " MW",
    signed: (n) => (n > 0 ? "+" : "") + Math.round(n) + "%",
  };

  const METRICS = {
    score: { label: "Priority score", get: (d) => d.score, fmt: (v) => v.toFixed(0), kind: "seq" },
    untapped_mw: { label: "Untapped potential (MW)", get: (d) => d.untapped_mw, fmt: (v) => fmt.mw(v), kind: "seq" },
    penetration: { label: "Share of potential installed", get: (d) => d.penetration, fmt: (v) => v.toFixed(2) + "%", kind: "seq" },
    installs: { label: "Installations", get: (d) => d.installs, fmt: (v) => fmt.int(v), kind: "seq" },
    conversion: { label: "Applications converted", get: (d) => d.conversion, fmt: (v) => v.toFixed(0) + "%", kind: "seq" },
    gap: { label: "Gap vs expected installs", get: (d) => d.gap, fmt: (v) => fmt.signed(v), kind: "div" },
  };

  function hexToRgb(h) {
    h = h.replace("#", "");
    if (h.length === 3) h = h.split("").map((c) => c + c).join("");
    const n = parseInt(h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function mix(a, b, t) {
    const A = hexToRgb(a), B = hexToRgb(b);
    return "rgb(" + A.map((v, i) => Math.round(v + (B[i] - v) * t)).join(",") + ")";
  }
  function rampColor(stops, t) {
    t = Math.max(0, Math.min(1, t));
    const seg = (stops.length - 1) * t, i = Math.min(Math.floor(seg), stops.length - 2);
    return mix(stops[i], stops[i + 1], seg - i);
  }
  function seqStops() {
    const def = ["#eef5e9", "#d3e6c8", "#b4d6a4", "#8fbf7c", "#6aa65c", "#3f7f45", "#1f5a30"];
    return def.map((c, i) => css("--seq-" + i, c));
  }

  function el(tag, cls, html) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  }

  /* ---------- KPIs ---------- */
  function kpis(root, opts = {}) {
    const k = D.kpis;
    const items = [
      { label: "Systems installed", value: fmt.lakh(k.installs), sub: k.installed_mw.toLocaleString("en-IN") + " MW under PM Surya Ghar" },
      { label: "Pending applications", value: fmt.lakh(k.pending), sub: "of " + fmt.lakh(k.applications) + " applications" },
      { label: "Upper-bound potential", value: k.potential_gw + " GW", sub: fmt.lakh(k.candidates) + " candidate rooftops" },
      { label: "Share of potential installed", value: k.penetration_pct.toFixed(1) + "%", sub: "room to grow ~" + Math.round(100 / k.penetration_pct) + "x" },
    ];
    root.innerHTML = "";
    items.forEach((it, i) => {
      const c = el("div", "kpi " + (opts.cardClass || ""));
      c.dataset.index = i;
      c.innerHTML = `<div class="kpi-label">${it.label}</div><div class="kpi-value">${it.value}</div><div class="kpi-sub">${it.sub}</div>`;
      root.appendChild(c);
    });
  }

  /* ---------- Ranking bars ---------- */
  function ranking(root, opts = {}) {
    const n = opts.limit || 30;
    const rows = D.districts.slice().sort((a, b) => a.rank - b.rank).slice(0, n);
    root.innerHTML = "";
    rows.forEach((d) => {
      const r = el("div", "rank-row tier-" + d.tier.toLowerCase());
      r.tabIndex = 0;
      r.title = `${d.name}: score ${d.score.toFixed(0)}, ${fmt.int(d.installs)} installs, gap ${fmt.signed(d.gap)}`;
      r.innerHTML =
        `<span class="rank-num">${d.rank}</span><span class="rank-name">${d.name}</span>` +
        `<span class="rank-bar"><span class="rank-fill" style="width:${d.score.toFixed(1)}%"></span></span>` +
        `<span class="rank-score">${d.score.toFixed(0)}</span>`;
      if (opts.onSelect) {
        r.addEventListener("click", () => opts.onSelect(d.name));
        r.addEventListener("keydown", (e) => (e.key === "Enter" ? opts.onSelect(d.name) : null));
      }
      root.appendChild(r);
    });
  }

  /* ---------- Choropleth map (inline SVG) ---------- */
  function map(root, opts = {}) {
    const m = METRICS[opts.metric || "score"];
    const vals = D.districts.map(m.get);
    const lo = Math.min(...vals), hi = Math.max(...vals);
    const lim = Math.max(...vals.map(Math.abs));
    const stroke = opts.stroke || css("--map-stroke", "#ffffff");
    const color = (v) => {
      if (m.kind === "div") {
        const neg = css("--gap-neg", "#a87400"), mid = css("--gap-mid", "#f6f3e8"), pos = css("--gap-pos", "#2f6b3a");
        return v < 0 ? mix(mid, neg, Math.min(1, -v / lim)) : mix(mid, pos, Math.min(1, v / lim));
      }
      return rampColor(seqStops(), (v - lo) / (hi - lo || 1));
    };
    const { width: W, height: H, paths } = D.map;
    let svg = `<svg class="map-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Map of Odisha districts coloured by ${m.label}">`;
    D.districts.forEach((d) => {
      svg += `<path class="district" data-name="${d.name}" d="${paths[d.name]}" fill="${color(m.get(d))}" stroke="${stroke}" stroke-width="1"><title>${d.name}: ${m.fmt(m.get(d))}</title></path>`;
    });
    svg += "</svg>";
    root.innerHTML = "";
    const wrap = el("div", "map-wrap", svg);
    const tip = el("div", "map-tip");
    tip.style.cssText = "position:absolute;pointer-events:none;opacity:0;transition:opacity .12s";
    wrap.style.position = "relative";
    wrap.appendChild(tip);
    root.appendChild(wrap);
    // legend
    const lg = el("div", "map-legend");
    if (m.kind === "div") {
      lg.innerHTML = `<span class="lg-swatch" style="background:linear-gradient(90deg,${css("--gap-neg", "#a87400")},${css("--gap-mid", "#f6f3e8")},${css("--gap-pos", "#2f6b3a")})"></span><span class="lg-labels"><span>fewer than expected</span><span>more</span></span>`;
    } else {
      lg.innerHTML = `<span class="lg-swatch" style="background:linear-gradient(90deg,${seqStops().join(",")})"></span><span class="lg-labels"><span>${m.fmt(lo)}</span><span>${m.label}</span><span>${m.fmt(hi)}</span></span>`;
    }
    root.appendChild(lg);
    wrap.querySelectorAll(".district").forEach((p) => {
      const d = byName[p.dataset.name];
      p.addEventListener("mousemove", (e) => {
        const r = wrap.getBoundingClientRect();
        tip.innerHTML = `<b>${d.name}</b><br>${m.label}: ${m.fmt(m.get(d))}<br>Priority: ${d.tier} (#${d.rank})`;
        const x = Math.min(e.clientX - r.left + 14, r.width - tip.offsetWidth - 4);
        const y = Math.min(e.clientY - r.top + 10, r.height - tip.offsetHeight - 4);
        tip.style.left = Math.max(4, x) + "px";
        tip.style.top = Math.max(4, y) + "px";
        tip.style.opacity = 1;
      });
      p.addEventListener("mouseleave", () => { tip.style.opacity = 0; tip.style.left = "0px"; tip.style.top = "0px"; });
      if (opts.onSelect) p.addEventListener("click", () => opts.onSelect(d.name));
    });
  }

  /* ---------- Trend line (installs + applications + official anchor) ---------- */
  function trend(root, opts = {}) {
    const W = 640, H = opts.height || 260, P = { l: 46, r: 14, t: 14, b: 32 };
    const pts = D.daily;
    const tOff = new Date(D.kpis.official.as_on).getTime();
    const t0 = tOff - 6 * 864e5, t1 = new Date(pts[pts.length - 1].d).getTime();
    const yMax = Math.ceil(Math.max(...pts.map((p) => p.apps)) / 1e5) * 1e5, yMin = 1e5;
    const X = (t) => P.l + ((t - t0) / (t1 - t0)) * (W - P.l - P.r);
    const Y = (v) => H - P.b - ((v - yMin) / (yMax - yMin)) * (H - P.t - P.b);
    const line = (key) => pts.map((p, i) => (i ? "L" : "M") + X(new Date(p.d).getTime()).toFixed(1) + "," + Y(p[key]).toFixed(1)).join("");
    const grid = css("--grid", "#e3e9dd"), axis = css("--axis", "#6b766a");
    let g = "";
    for (let v = yMin; v <= yMax; v += 1e5) {
      g += `<line x1="${P.l}" x2="${W - P.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="${grid}" stroke-width="1"/>` +
        `<text x="${P.l - 8}" y="${Y(v) + 4}" text-anchor="end" fill="${axis}" font-size="13">${v / 1e5}L</text>`;
    }
    ["2026-08-01", "2026-09-01", "2026-10-01", "2026-11-01", "2026-12-01"].forEach((m) => {
      const x = X(new Date(m).getTime());
      g += `<text x="${x}" y="${H - 8}" text-anchor="middle" fill="${axis}" font-size="13">${new Date(m).toLocaleString("en-IN", { month: "short" })}</text>`;
    });
    const ox = X(tOff), oy = Y(D.kpis.official.installs);
    const svg =
      `<svg class="trend-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Odisha rooftop solar installations and applications over time">${g}` +
      `<path d="${line("apps")}" fill="none" stroke="${css("--line-apps", "#a87400")}" stroke-width="2" stroke-dasharray="6 4"/>` +
      `<path d="${line("inst")}" fill="none" stroke="${css("--line-inst", "#2f6b3a")}" stroke-width="2.5"/>` +
      `<circle cx="${ox}" cy="${oy}" r="6" fill="${css("--dot-official", "#1d2b1f")}" stroke="${css("--map-stroke", "#fff")}" stroke-width="2"><title>Official (Lok Sabha), ${D.kpis.official.as_on}: ${fmt.int(D.kpis.official.installs)}</title></circle>` +
      `</svg>`;
    root.innerHTML = svg +
      `<div class="trend-legend"><span class="lg-inst">Installations</span><span class="lg-apps">Applications</span><span class="lg-off">Official count (Lok Sabha)</span></div>`;
  }

  /* ---------- District detail card ---------- */
  function district(root, name) {
    const d = byName[name] || D.districts[0];
    root.innerHTML =
      `<div class="dc-head"><div class="dc-name">${d.name}</div><div class="dc-tier tier-${d.tier.toLowerCase()}">${d.tier} priority · #${d.rank}</div></div>` +
      `<div class="dc-stats">` +
      [["Installations", fmt.int(d.installs)], ["Pending", fmt.int(d.pending)], ["Converted", d.conversion.toFixed(0) + "%"],
       ["Potential", fmt.mw(d.potential_mw)], ["Installed", d.installed_mw.toFixed(1) + " MW"], ["Gap vs expected", fmt.signed(d.gap)]]
        .map(([k, v]) => `<div class="dc-stat"><span class="dc-k">${k}</span><span class="dc-v">${v}</span></div>`).join("") +
      `</div><ul class="dc-recs">${d.recs.map((r) => `<li>${r}</li>`).join("")}</ul>`;
  }

  /* ---------- Metric switcher (buttons) ---------- */
  function metricButtons(root, onPick, active = "score", keys = ["score", "gap", "penetration", "untapped_mw", "installs"]) {
    root.innerHTML = "";
    keys.forEach((k) => {
      const b = el("button", "metric-btn" + (k === active ? " active" : ""), METRICS[k].label);
      b.type = "button";
      b.addEventListener("click", () => {
        root.querySelectorAll(".metric-btn").forEach((x) => x.classList.remove("active"));
        b.classList.add("active");
        onPick(k);
      });
      root.appendChild(b);
    });
  }

  function sources(root) {
    root.innerHTML = `<ul class="src-list">${D.sources.map((s) => `<li>${s}</li>`).join("")}</ul><p class="src-note">${D.assumptions}. Background photo: U.S. DOE, public domain (illustrative, not Odisha).</p>`;
  }

  window.OdishaUI = { data: D, byName, fmt, METRICS, kpis, ranking, map, trend, district, metricButtons, sources };
})();
