// Small page scripts: no framework, no build step.
"use strict";

const $ = (id) => document.getElementById(id);

async function api(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail ? String(data.detail) : `HTTP ${res.status}`);
  return data;
}

// Live page: this hour's counts, today's table, counter state. Polls every 3 s.
function initLive() {
  const today = new Date().toLocaleDateString("en-CA");  // local YYYY-MM-DD
  $("start").value = today; $("end").value = today;
  const STATES = {running: "ok", starting: "warn", "no stream": "err", error: "err", off: "warn"};

  async function refresh() {
    try {
      const s = await (await fetch("/api/status")).json();
      const c = s.counter;
      $("dot").className = "dot " + (STATES[c.state] || "warn");
      $("state").textContent = c.state + (c.detail ? " — " + c.detail : "") + (c.mode ? " · " + c.mode + " counting" : "") + (c.gpu ? " · " + c.gpu : "") + (c.fps ? " · " + c.fps + " fps" : "");
      const lv = c.last_vehicle;
      $("last").textContent = lv ? " · last vehicle " + lv.time + " towards " + lv.towards + (lv.mph != null ? ", " + lv.mph + " mph" : "") + (lv.length_m != null ? ", " + lv.length_m + " m long" : "") : "";
      const cur = s.current || {to_reading_road: 0, to_basingbourne_park: 0, total: 0};
      $("cur-right").textContent = cur.to_reading_road;
      $("cur-left").textContent = cur.to_basingbourne_park;
      $("cur-total").textContent = cur.total;
      $("today-total").textContent = s.today_total;
      if (s.today.length) {
        $("rows").innerHTML = s.today.slice().reverse().map(r =>
          `<tr><td>${r.period}</td><td>${r.to_reading_road}</td><td>${r.to_basingbourne_park}</td><td><b>${r.total}</b></td></tr>`).join("");
      }
    } catch (e) {
      $("dot").className = "dot err"; $("state").textContent = "can't reach the counter";
    }
  }
  refresh();
  setInterval(refresh, 3000);
}

document.addEventListener("DOMContentLoaded", () => {
  if ($("rows")) initLive();
});

// ---------------------------------------------------------------------------
// Stats page: three bar charts (day by hour, week by 6-hour block, month by day).
// Total shows bars plus a line per direction; a direction on its own shows just its bars.
// Colour follows the series everywhere: blue total, red Reading Road, green Basingbourne
// Park (the owner's choice).

const SERIES_COLOUR = {
  total: "#338ced",
  to_reading_road: "#eb6263",
  to_basingbourne_park: "#0aac23",
};
// Monthly chart: weekends and bank holidays in a lighter shade of the same colour
const OFFDAY_COLOUR = {
  total: "#8fc0f5",
  to_reading_road: "#f4a9a9",
  to_basingbourne_park: "#78d186",
};
const SURFACE = "#1d2027"; // card background: the ring that separates overlapping marks
const SVG_NS = "http://www.w3.org/2000/svg";

function svgEl(name, attrs, text) {
  const e = document.createElementNS(SVG_NS, name);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}

function niceAxis(maxv) {
  // Whole-number axis with 1, 2 or 5 × 10^n steps and at most 5 intervals; top at least 4
  maxv = Math.max(4, maxv);
  const raw = maxv / 5, p = Math.pow(10, Math.floor(Math.log10(raw)));
  let step = 10 * p;
  for (const m of [1, 2, 5]) if (m * p >= raw) { step = m * p; break; }
  step = Math.max(1, step);
  return { step, top: Math.ceil(maxv / step) * step };
}

function vehicles(n) { return n === 1 ? "1 vehicle" : `${n} vehicles`; }

function showTip(text, x, y) {
  const t = $("tip");
  t.textContent = text;
  t.hidden = false;
  const w = t.offsetWidth;
  t.style.left = Math.min(window.innerWidth - w - 8, Math.max(8, x - w / 2)) + window.scrollX + "px";
  t.style.top = y + window.scrollY - t.offsetHeight - 10 + "px";
}

function hideTip() { $("tip").hidden = true; }

function drawLine(svg, xs, vals, yOf, k) {
  const colour = SERIES_COLOUR[k];
  // Break the line at gaps (periods not recorded)
  let runs = [], run = [];
  vals.forEach((v, i) => {
    if (v === null) { if (run.length) runs.push(run); run = []; }
    else run.push([xs[i], yOf(v)]);
  });
  if (run.length) runs.push(run);
  for (const r of runs) {
    const d = r.map(([x, y], j) => `${j ? "L" : "M"}${x},${y}`).join(" ");
    svg.append(svgEl("path", { d, fill: "none", stroke: SURFACE, "stroke-width": 6, "stroke-linejoin": "round" }));
    svg.append(svgEl("path", { d, fill: "none", stroke: colour, "stroke-width": 2,
      "stroke-linejoin": "round", "stroke-linecap": "round" }));
  }
  for (const r of runs) for (const [x, y] of r) {
    svg.append(svgEl("circle", { cx: x, cy: y, r: 4, fill: colour, stroke: SURFACE, "stroke-width": 2 }));
  }
}

function drawBars(box, data, key, names) {
  const vals = data.series[key];
  const n = vals.length;
  const W = 900, H = 260, L = 40, R = 8, T = 10, B = 26;
  const pw = W - L - R, ph = H - T - B;
  const { step, top } = niceAxis(Math.max(0, ...vals.filter((v) => v !== null)));
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "bars", role: "img",
    "aria-label": `${data.title}: bar chart, ${n} bars` });

  // Recessive grid and y axis
  for (let i = 0; i <= top / step; i++) {
    const v = step * i, y = T + ph - (v / top) * ph;
    svg.append(svgEl("line", { x1: L, x2: W - R, y1: y, y2: y, class: i ? "grid" : "base" }));
    svg.append(svgEl("text", { x: L - 6, y: y + 4, class: "ytick" }, v));
  }
  // Weekly chart: a midnight line between days and a lighter midday line within each day,
  // each with a tick below the axis
  if (data.group) {
    for (let i = 1; i < n; i++) {
      const cls = i % data.group === 0 ? "midnight" : data.mid && i % data.group === data.mid ? "midday" : "";
      if (!cls) continue;
      const x = L + (pw / n) * i;
      svg.append(svgEl("line", { x1: x, x2: x, y1: T, y2: T + ph + (cls === "midnight" ? 6 : 4), class: cls }));
    }
  }

  const slot = pw / n, bw = Math.min(24, Math.max(2, slot - 2)), xs = [], hits = [];
  const yOf = (v) => T + ph - (v / top) * ph;
  const colour = SERIES_COLOUR[key];
  vals.forEach((v, i) => {
    const cx = L + slot * i + slot / 2;
    if (data.labels[i]) {
      // A grouped label (a day) is centred under its group of bars
      const lx = data.group ? L + slot * (i + data.group / 2) : cx;
      svg.append(svgEl("text", { x: lx, y: H - 8, class: "xtick" }, data.labels[i]));
    }
    if (v !== null && v > 0) {
      const h = Math.max(1, (v / top) * ph), x = cx - bw / 2, y = T + ph - h, r = Math.min(4, bw / 2, h);
      // Rounded data end, square at the baseline
      const fill = data.offday && data.offday[i] ? OFFDAY_COLOUR[key] : colour;
      svg.append(svgEl("path", { fill,
        d: `M${x},${T + ph} V${y + r} Q${x},${y} ${x + r},${y} H${x + bw - r} Q${x + bw},${y} ${x + bw},${y + r} V${T + ph} Z` }));
    }
    xs.push(cx);
    // Hit target: the whole column, bigger than the bar
    const hit = svgEl("rect", { x: L + slot * i, y: T, width: slot, height: ph, class: "hit", tabindex: 0,
      "aria-label": `${data.tips[i]}: ${v === null ? "no data" : v}` });
    const say = () => {
      // Above the bar's top (or the baseline for an empty slot)
      const r = hit.getBoundingClientRect(), scale = r.height / ph;
      const barTop = v ? ph - (v / top) * ph : ph;
      let text = `${data.tips[i]} · ${v === null ? "no data" : vehicles(v)}`;
      if (key === "total" && v !== null) {
        text += `\n${names.to_reading_road}: ${data.series.to_reading_road[i]}` +
                `\n${names.to_basingbourne_park}: ${data.series.to_basingbourne_park[i]}`;
      }
      showTip(text, r.left + r.width / 2, r.top + barTop * scale);
    };
    hit.addEventListener("mouseenter", say);
    hit.addEventListener("focus", say);
    hit.addEventListener("mouseleave", hideTip);
    hit.addEventListener("blur", hideTip);
    hits.push(hit);
  });
  if (key === "total") {
    for (const k of ["to_reading_road", "to_basingbourne_park"]) drawLine(svg, xs, data.series[k], yOf, k);
  }
  hits.forEach((h) => svg.append(h)); // on top, so hover works over the lines too
  box.replaceChildren(svg);
}

function initChart(card) {
  const kind = card.dataset.kind;
  const input = card.querySelector("input");
  const param = kind === "month" ? "month" : "date";
  let data = null, key = "total";
  const names = {};
  card.querySelectorAll(".seg button").forEach((b) => { names[b.dataset.key] = b.textContent.trim(); });
  const legend = card.querySelector(".legend");

  function render() {
    if (!data) return;
    drawBars(card.querySelector(".chart"), data, key, names);
    legend.querySelectorAll(".series-key").forEach((k) => { k.hidden = key !== "total"; });
    // Monthly: weekday / weekend swatches in the chosen series' two shades
    legend.querySelectorAll(".day-key").forEach((k) => {
      k.querySelector("rect").setAttribute("fill", (k.dataset.off ? OFFDAY_COLOUR : SERIES_COLOUR)[key]);
    });
    legend.hidden = key !== "total" && !legend.querySelector(".time-key, .day-key");
    const vals = data.series[key].filter((v) => v !== null);
    card.querySelector(".chart-title").textContent = data.title;
    card.querySelector(".chart-total").textContent = vals.length
      ? `· ${vehicles(vals.reduce((a, b) => a + b, 0))}` : "· no counts yet";
    const tb = card.querySelector("tbody");
    tb.innerHTML = data.tips.map((t, i) => {
      const c = (k) => (data.series[k][i] === null ? "–" : data.series[k][i]);
      return `<tr><td>${t}</td><td>${c("to_reading_road")}</td><td>${c("to_basingbourne_park")}</td><td><b>${c("total")}</b></td></tr>`;
    }).join("");
  }

  async function load(value) {
    try {
      data = await api("GET", `/api/stats/${kind}` + (value ? `?${param}=${value}` : ""));
      input.value = data.date;
      render();
    } catch (e) {
      card.querySelector(".chart").textContent = "Couldn't load the counts: " + e.message;
    }
  }

  card.querySelectorAll(".seg button").forEach((b) => b.addEventListener("click", () => {
    key = b.dataset.key;
    card.querySelectorAll(".seg button").forEach((x) => x.setAttribute("aria-checked", x === b));
    render();
  }));
  card.querySelectorAll("[data-go]").forEach((b) => b.addEventListener("click", () => {
    const go = b.dataset.go;
    load(go === "now" ? "" : data && data[go]);
  }));
  input.addEventListener("change", () => input.value && load(input.value));
  load("");
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".chart-card").forEach(initChart);
});

// ---------------------------------------------------------------------------
// Speed page: stacked bars of speed bands (day by hour, week by day), a share bar of the
// measured vehicles, and a table. Bands: blue under, green on the limit, amber over,
// red excessive, grey not measured.

const BAND_COLOUR = {
  under: "#338ced",
  on: "#0aac23",
  over: "#e8a33d",
  excessive: "#eb6263",
  unmeasured: "#5b6270",
};

const TIMED_BANDS = ["under", "on", "over", "excessive"];

// Share (%) of the timed vehicles in a bucket that were over the limit (over + excessive);
// vehicles without a speed are left out, as their speed is unknown
function overShare(s, i) {
  const timed = TIMED_BANDS.reduce((a, b) => a + (s[b][i] || 0), 0);
  return timed ? Math.round((100 * ((s.over[i] || 0) + (s.excessive[i] || 0))) / timed) : null;
}

function drawStack(box, data, key) {
  // Every vehicle is stacked, "not measured" on top; the percentages in the tooltip count
  // timed vehicles only, as a vehicle without a speed can't be put in a band
  const bands = data.bands, s = data.series[key], n = data.labels.length;
  const totals = data.labels.map((_, i) => (s[bands[0]][i] === null ? null : bands.reduce((a, b) => a + s[b][i], 0)));
  const W = 900, H = 260, L = 40, R = 8, T = 10, B = 26;
  const pw = W - L - R, ph = H - T - B;
  const { step, top } = niceAxis(Math.max(0, ...totals.filter((v) => v !== null)));
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "bars", role: "img",
    "aria-label": `${data.title}: stacked bar chart of speed bands, ${n} bars` });
  for (let i = 0; i <= top / step; i++) {
    const v = step * i, y = T + ph - (v / top) * ph;
    svg.append(svgEl("line", { x1: L, x2: W - R, y1: y, y2: y, class: i ? "grid" : "base" }));
    svg.append(svgEl("text", { x: L - 6, y: y + 4, class: "ytick" }, v));
  }
  const slot = pw / n, bw = Math.min(40, Math.max(2, slot - 4)), hits = [];
  for (let i = 0; i < n; i++) {
    const cx = L + slot * i + slot / 2;
    svg.append(svgEl("text", { x: cx, y: H - 8, class: "xtick" }, data.labels[i]));
    let base = T + ph;
    if (totals[i]) {
      bands.forEach((b) => {
        const v = s[b][i];
        if (!v) return;
        const h = (v / top) * ph;
        // 1 px gap between segments, in the card colour
        svg.append(svgEl("rect", { x: cx - bw / 2, y: base - h, width: bw, height: Math.max(1, h - 1),
          fill: BAND_COLOUR[b], rx: 1 }));
        base -= h;
      });
    }
    const hit = svgEl("rect", { x: L + slot * i, y: T, width: slot, height: ph, class: "hit", tabindex: 0,
      "aria-label": `${data.tips[i]}: ${totals[i] === null ? "no data" : totals[i] + " vehicles"}` });
    const say = () => {
      const r = hit.getBoundingClientRect(), scale = r.height / ph;
      const barTop = totals[i] ? ph - (totals[i] / top) * ph : ph;
      const timed = totals[i] ? totals[i] - (s.unmeasured[i] || 0) : 0;
      let text = `${data.tips[i]} · ${totals[i] === null ? "no data" : vehicles(totals[i]) + `, ${timed} timed`}`;
      for (const b of TIMED_BANDS.slice().reverse()) {
        if (s[b][i]) text += `\n${data.band_names[b]}: ${s[b][i]} (${Math.round((100 * s[b][i]) / timed)} % of timed)`;
      }
      if (s.unmeasured[i]) text += `\n${data.band_names.unmeasured}: ${s.unmeasured[i]} (not in the %)`;
      showTip(text, r.left + r.width / 2, r.top + barTop * scale);
    };
    hit.addEventListener("mouseenter", say);
    hit.addEventListener("focus", say);
    hit.addEventListener("mouseleave", hideTip);
    hit.addEventListener("blur", hideTip);
    hits.push(hit);
  }
  hits.forEach((h) => svg.append(h));
  box.replaceChildren(svg);
}

function drawShare(box, data, key) {
  // The bar shows every vehicle, "not measured" included, so its grey part shows how much
  // is unknown; the percentages written in it and below count timed vehicles only
  const sum = data.summary[key], c = sum.counts;
  const measured = sum.measured, all = measured + c.unmeasured;
  if (!all) {
    box.innerHTML = `<p class="muted small">No vehicles in this period.</p>`;
    return;
  }
  const pctOf = (b) => (measured ? Math.round((100 * c[b]) / measured) : 0);
  const parts = ["under", "on", "over", "excessive", "unmeasured"].map((b) => {
    if (!c[b]) return "";
    const width = (100 * c[b]) / all;
    const label = b === "unmeasured" ? `${c[b]} not timed` : `${pctOf(b)} %`;
    const title = b === "unmeasured" ? `${data.band_names[b]}: ${c[b]} (not in the %)`
      : `${data.band_names[b]}: ${c[b]} (${pctOf(b)} % of timed)`;
    const ink = b === "unmeasured" ? ";color:#e6e8ec" : "";
    return `<span style="flex:${width};background:${BAND_COLOUR[b]}${ink}" title="${title}">${width >= 8 ? label : ""}</span>`;
  }).join("");
  if (!measured) {
    box.innerHTML = `<div class="share-bar">${parts}</div><p class="muted small">No measured speeds in this period (${vehicles(c.unmeasured)} not measured).</p>`;
    return;
  }
  box.innerHTML = `<div class="share-bar">${parts}</div>` +
    `<p class="small">Of ${vehicles(measured)} timed: ` +
    ["under", "on", "over", "excessive"].map((b) => `${data.band_names[b]} <b>${c[b]}</b> (${pctOf(b)} %)`).join(" · ") +
    ` &nbsp;|&nbsp; of timed vehicles: average <b>${sum.average} mph</b>, 85th percentile <b>${sum.p85} mph</b>` +
    (c.unmeasured ? ` <span class="muted">· ${c.unmeasured} not measured</span>` : "") + `</p>`;
}

function initSpeedChart(card) {
  const kind = card.dataset.kind, input = card.querySelector("input");
  let data = null, key = "total", mode = "all", shown = "";

  function render() {
    if (!data) return;
    $("uncal").hidden = data.calibrated;
    drawStack(card.querySelector(".chart"), data, key);
    drawShare(card.querySelector(".share"), data, key);
    card.querySelector(".chart-title").textContent = data.title;
    const all = Object.values(data.summary[key].counts).reduce((a, b) => a + b, 0);
    card.querySelector(".chart-total").textContent = `· ${vehicles(all)}, ${data.summary[key].measured} timed`;
    const s = data.series[key];
    card.querySelector("tbody").innerHTML = data.tips.map((t, i) => {
      const o = overShare(s, i);
      return `<tr><td>${t}</td>${data.bands.map((b) => `<td>${s[b][i] === null ? "–" : s[b][i]}</td>`).join("")}` +
        `<td>${o === null ? "–" : o + " %"}</td></tr>`;
    }).join("");
  }

  async function load(value) {
    try {
      shown = value;
      data = await api("GET", `/api/speed/${kind}?mode=${mode}` + (value ? `&date=${value}` : ""));
      input.value = data.date;
      render();
    } catch (e) {
      card.querySelector(".chart").textContent = "Couldn't load the speeds: " + e.message;
    }
  }

  card.querySelectorAll(".seg button[data-key]").forEach((b) => b.addEventListener("click", () => {
    key = b.dataset.key;
    card.querySelectorAll(".seg button[data-key]").forEach((x) => x.setAttribute("aria-checked", x === b));
    render();
  }));
  card.querySelectorAll(".seg button[data-mode]").forEach((b) => b.addEventListener("click", () => {
    mode = b.dataset.mode;
    card.querySelectorAll(".seg button[data-mode]").forEach((x) => x.setAttribute("aria-checked", x === b));
    load(data ? data.date : shown);
  }));
  card.querySelectorAll("[data-go]").forEach((b) => b.addEventListener("click", () => {
    load(b.dataset.go === "now" ? "" : data && data[b.dataset.go]);
  }));
  input.addEventListener("change", () => input.value && load(input.value));
  load("");
}

// ---------------------------------------------------------------------------
// Calibrate page: drag the road outline onto the kerbs, and the four speed points A-D
// onto the measured spots, on the camera's latest picture (frame coordinates 1280x720).

function hull(points) {
  const pts = points.map((p) => [p[0], p[1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (pts.length < 3) return pts;
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lower = [], upper = [];
  for (const p of pts) { while (lower.length >= 2 && cross(lower.at(-2), lower.at(-1), p) <= 0) lower.pop(); lower.push(p); }
  for (const p of pts.slice().reverse()) { while (upper.length >= 2 && cross(upper.at(-2), upper.at(-1), p) <= 0) upper.pop(); upper.push(p); }
  return lower.slice(0, -1).concat(upper.slice(0, -1));
}

function initCalibrate() {
  const svg = $("calib"), handles = $("handles");
  const DIST = ["ab", "cd", "ac", "bd", "ad"];
  let view = null, mode = "road", zoomed = false;
  let road = [], pts = [];  // pts: A, B, C, D
  let ticks = [];

  const scale = () => (zoomed ? svg.viewBox.baseVal.width / 1280 : 1);
  const toSvg = (ev) => {
    const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(svg.getScreenCTM().inverse());
    return [Math.round(Math.min(1279, Math.max(0, p.x))), Math.round(Math.min(719, Math.max(0, p.y)))];
  };

  function cropFor(r) {
    // Same rule as layout.crop_for on the server (outline set on this page)
    if (!view) return [0, 0, 0, 0];
    const b = view.crop_env, xs = r.map((p) => p[0]), ys = r.map((p) => p[1]);
    return [Math.max(0, Math.min(b[0], Math.min(...xs) - 60)), Math.max(0, Math.min(b[1], Math.min(...ys) - 160)),
            Math.min(1280, Math.max(b[2], Math.max(...xs) + 60)), Math.min(720, Math.max(b[3], Math.max(...ys) + 20))];
  }

  function nightUps(r) {
    const nb = view.night_band;
    if (r.length === nb.ups.length) return nb.ups;
    const avg = Math.round(nb.ups.reduce((a, b) => a + b, 0) / nb.ups.length) || nb.fallback;
    return r.map(() => avg);
  }

  function draw() {
    const k = scale();
    $("road").setAttribute("points", road.map((p) => p.join(",")).join(" "));
    $("road").style.strokeWidth = 2 * k;
    const ups = nightUps(road);
    const nz = hull(road.concat(road.map((p, i) => [p[0], p[1] - ups[i]])));
    $("night").setAttribute("points", nz.map((p) => p.join(",")).join(" "));
    $("night").style.strokeWidth = 1.5 * k;
    const c = cropFor(road);
    Object.entries({ x: c[0], y: c[1], width: c[2] - c[0], height: c[3] - c[1] })
      .forEach(([a, v]) => $("crop").setAttribute(a, v));
    $("crop").style.strokeWidth = 1 * k;

    const tg = $("ticks");
    tg.replaceChildren();
    if (mode === "speed") {
      for (const t of ticks) {
        tg.append(svgEl("line", { x1: t.from[0], y1: t.from[1], x2: t.to[0], y2: t.to[1], class: "tick",
          style: `stroke-width:${(t.m % 5 === 0 ? 2 : 1) * k}` }));
      }
      if (pts.length === 4) {
        const [A, B, C, D] = pts;
        tg.append(svgEl("polygon", { points: [A, B, D, C].map((p) => p.join(",")).join(" "), class: "quad",
          style: `stroke-width:${1.5 * k}` }));
      }
    }

    handles.replaceChildren();
    const list = mode === "road" ? road : pts;
    list.forEach((p, i) => {
      const g = svgEl("g", { class: "handle " + mode, "data-i": i, tabindex: 0 });
      g.append(svgEl("circle", { cx: p[0], cy: p[1], r: 7 * k, "stroke-width": 2 * k }));
      if (mode === "speed") {
        g.append(svgEl("text", { x: p[0] + 9 * k, y: p[1] - 9 * k, style: `font-size:${16 * k}px` }, "ABCD"[i]));
      }
      handles.append(g);
    });
  }

  // Dragging
  let drag = null;
  handles.addEventListener("pointerdown", (ev) => {
    const g = ev.target.closest(".handle");
    if (!g) return;
    drag = Number(g.dataset.i);
    svg.setPointerCapture(ev.pointerId);
    ev.preventDefault();
  });
  svg.addEventListener("pointermove", (ev) => {
    if (drag === null) return;
    (mode === "road" ? road : pts)[drag] = toSvg(ev);
    draw();
  });
  const endDrag = () => {
    if (drag === null) return;
    drag = null;
    if (mode === "speed") preview();
    else $("road-msg").textContent = "Not saved yet.";
  };
  svg.addEventListener("pointerup", endDrag);
  svg.addEventListener("pointercancel", endDrag);

  // Road: double-click a corner to remove it, an edge (or near one) to add one
  svg.addEventListener("dblclick", (ev) => {
    if (mode !== "road") return;
    const g = ev.target.closest(".handle");
    if (g) {
      if (road.length > 3) road.splice(Number(g.dataset.i), 1);
    } else {
      const p = toSvg(ev);
      let best = 0, bestD = Infinity;
      road.forEach((a, i) => {
        const b = road[(i + 1) % road.length];
        const dx = b[0] - a[0], dy = b[1] - a[1], len = dx * dx + dy * dy || 1;
        const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len));
        const d = Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy);
        if (d < bestD) { bestD = d; best = i; }
      });
      if (road.length < 12) road.splice(best + 1, 0, p);
    }
    $("road-msg").textContent = "Not saved yet.";
    draw();
  });

  function speedBody() {
    const body = { points: pts };
    for (const d of DIST) body[d] = $("d-" + d).value === "" ? null : Number($("d-" + d).value);
    body.correction_pct = Number($("d-corr").value || 0);
    body.night_correction_pct = Number($("d-ncorr").value || 0);
    return body;
  }

  let previewing = 0;
  async function preview() {
    const body = speedBody(), mine = ++previewing;
    if (["ab", "cd", "ac", "bd"].some((d) => !body[d])) {
      ticks = []; draw();
      $("speed-msg").textContent = "Enter A–B, C–D, A–C and B–D to see the metre lines.";
      return;
    }
    try {
      const r = await api("POST", "/api/calibration/preview", body);
      if (mine !== previewing) return;
      ticks = r.ticks;
      $("speed-msg").textContent = "Not saved yet. " + checkText(r.check);
    } catch (e) {
      ticks = [];
      $("speed-msg").textContent = e.message;
    }
    draw();
  }

  function checkText(c) {
    if (!c) return "";
    return c.error_m ? `${c.measured} comes out ${c.error_m} m off what you measured (${c.note}).` : `(${c.note})`;
  }

  function defaultPoints(r) {
    // Corners of a 4-corner outline (far-left, far-right, near-right, near-left), pulled in a little
    if (r.length === 4) {
      const [fl, fr, nr, nl] = r, inset = (a, b) => [Math.round(a[0] + (b[0] - a[0]) * 0.15), Math.round(a[1] + (b[1] - a[1]) * 0.15)];
      return [inset(nl, nr), inset(nr, nl), inset(fl, fr), inset(fr, fl)];
    }
    return [[200, 200], [350, 160], [200, 150], [350, 110]];
  }

  function show(v) {
    view = v;
    road = v.road.map((p) => [p[0], p[1]]);
    const sp = v.speed;
    pts = sp && sp.points ? sp.points.map((p) => [p[0], p[1]]) : defaultPoints(road);
    for (const d of DIST) $("d-" + d).value = sp && sp[d] ? sp[d] : "";
    $("d-corr").value = sp && sp.correction_pct ? sp.correction_pct : 0;
    $("d-ncorr").value = sp && sp.night_correction_pct ? sp.night_correction_pct : 0;
    ticks = v.ticks;
    $("road-source").textContent = v.road_source === "page"
      ? "Using the outline saved here." : "Using the outline from .env (TC_ROAD). Saving here replaces it.";
    const nb = v.night_band;
    $("night-band").textContent = nb.learned
      ? `Night band: learned from ${nb.cars} daytime vehicles — ${Math.min(...nb.ups)}–${Math.max(...nb.ups)} px above the road (taller where cars look bigger).`
      : `Night band: ${nb.fallback} px above the road (TC_NIGHT_UP) until it has learned from 20 daytime vehicles (${nb.cars} so far). Saving a new outline starts the learning again.`;
    $("speed-state").textContent = v.calibrated
      ? "Calibrated: speeds are being measured. " + checkText(v.check)
      : v.speed_error ? "The saved calibration can't be used: " + v.speed_error
      : "Not calibrated: vehicles are counted but not timed.";
    $("road-msg").textContent = ""; $("speed-msg").textContent = "";
    const sc = v.size_check;
    $("size-msg").textContent = v.size_since ? `Counting cars since ${v.size_since}.` : "Counting all cars.";
    if (!v.calibrated) {
      $("size-check").textContent = "Needs a speed calibration first.";
    } else if (!sc) {
      $("size-check").textContent = "Not enough cars with a wheelbase yet (10 needed) — check back later in daylight.";
    } else {
      const now = Number($("d-corr").value || 0);
      $("size-check").innerHTML = `The last ${sc.cars} cars' wheelbases measure <b>${sc.median_m} m</b> in the middle, against about ${sc.reference_m} m for a typical car. ` +
        (Math.abs(sc.suggested_pct - now) < 1.5 ? "That matches the current correction." :
          `That suggests a correction of <b>${sc.suggested_pct > 0 ? "+" : ""}${sc.suggested_pct} %</b> (now ${now} %).`);
      $("use-suggestion").hidden = Math.abs(sc.suggested_pct - now) < 1.5;
      $("use-suggestion").onclick = () => {
        $("d-corr").value = sc.suggested_pct;
        $("save-recalc").checked = true;
        $("speed-msg").textContent = "Correction set — press Save calibration (stored vehicles will be recalculated too).";
        $("d-corr").scrollIntoView({ block: "center" });
      };
    }
    draw();
  }

  async function act(method, url, body, msg) {
    try {
      show(await api(method, url, body));
      $(msg).textContent = "Saved.";
    } catch (e) {
      $(msg).textContent = e.message;
    }
  }

  document.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
    mode = b.dataset.mode;
    document.querySelectorAll("[data-mode]").forEach((x) => x.setAttribute("aria-checked", x === b));
    $("help-road").hidden = mode !== "road";
    $("help-speed").hidden = mode !== "speed";
    draw();
  }));
  $("zoom").addEventListener("click", () => {
    zoomed = !zoomed;
    if (zoomed) {
      // The detection area plus a margin, widened to the picture's 16:9 shape
      const c = cropFor(road);
      let w = c[2] - c[0] + 80, h = c[3] - c[1] + 80;
      if (w / h > 16 / 9) h = (w * 9) / 16; else w = (h * 16) / 9;
      const cx = (c[0] + c[2]) / 2, cy = (c[1] + c[3]) / 2;
      const x = Math.max(0, Math.min(1280 - w, cx - w / 2)), y = Math.max(0, Math.min(720 - h, cy - h / 2));
      svg.setAttribute("viewBox", `${x} ${y} ${w} ${h}`);
    } else {
      svg.setAttribute("viewBox", "0 0 1280 720");
    }
    $("zoom").textContent = zoomed ? "Whole picture" : "Zoom to road";
    draw();
  });
  $("refresh").addEventListener("click", () => $("frame").setAttribute("href", "/frame.jpg?t=" + Date.now()));
  $("frame").addEventListener("error", () => { $("noframe").hidden = false; $("frame").style.visibility = "hidden"; });
  $("frame").addEventListener("load", () => { $("noframe").hidden = true; $("frame").style.visibility = ""; });
  for (const d of DIST.concat(["corr", "ncorr"])) $("d-" + d).addEventListener("change", preview);

  $("recalc").addEventListener("click", async () => {
    $("recalc-msg").textContent = "Working…";
    try {
      const r = await api("POST", "/api/calibration/recalculate");
      show(r);
      $("recalc-msg").textContent = `${r.recalculated} vehicles recalculated.`;
    } catch (e) {
      $("recalc-msg").textContent = e.message;
    }
  });
  $("save-road").addEventListener("click", () => act("PUT", "/api/calibration/road", { road }, "road-msg"));
  $("reset-road").addEventListener("click", () => act("DELETE", "/api/calibration/road", null, "road-msg"));
  $("save-speed").addEventListener("click", async () => {
    const recalc = $("save-recalc").checked;
    $("speed-msg").textContent = recalc ? "Saving and recalculating…" : "Saving…";
    try {
      const r = await api("PUT", "/api/calibration/speed", { ...speedBody(), recalculate: recalc });
      show(r);
      $("speed-msg").textContent = recalc
        ? `Saved, and ${r.recalculated} stored vehicles recalculated.`
        : "Saved. The car-size check starts again from now.";
    } catch (e) {
      $("speed-msg").textContent = e.message;
    }
  });
  $("reset-size").addEventListener("click", async () => {
    try {
      show(await api("POST", "/api/calibration/size-check/reset"));  // shows "Counting cars since …"
    } catch (e) {
      $("size-msg").textContent = e.message;
    }
  });
  $("reset-speed").addEventListener("click", () => {
    if (confirm("Remove the speed calibration? Vehicles will be counted but not timed until it is set again.")) {
      act("DELETE", "/api/calibration/speed", null, "speed-msg");
    }
  });

  api("GET", "/api/calibration").then(show).catch((e) => { $("speed-state").textContent = "Couldn't load: " + e.message; });
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".speed-card").forEach(initSpeedChart);
  if ($("calib")) initCalibrate();
});

// ---------------------------------------------------------------------------
// Validation page: average measured vehicle length by direction, a histogram of the
// lengths (red Reading Road, green Basingbourne Park, side by side), and the latest vehicles.

function drawHistogram(box, data) {
  const R = "to_reading_road", Lf = "to_basingbourne_park";
  const n = data.bins.length - 1, hr = data.histogram[R], hl = data.histogram[Lf];
  const W = 900, H = 240, L = 40, Rm = 8, T = 10, B = 28, pw = W - L - Rm, ph = H - T - B;
  const { step, top } = niceAxis(Math.max(0, ...hr, ...hl));
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "bars", role: "img",
    "aria-label": "Histogram of measured wheelbases by direction" });
  for (let i = 0; i <= top / step; i++) {
    const v = step * i, y = T + ph - (v / top) * ph;
    svg.append(svgEl("line", { x1: L, x2: W - Rm, y1: y, y2: y, class: i ? "grid" : "base" }));
    svg.append(svgEl("text", { x: L - 6, y: y + 4, class: "ytick" }, v));
  }
  const slot = pw / n, bw = Math.max(2, (slot - 6) / 2), hits = [];
  for (let i = 0; i < n; i++) {
    const x0 = L + slot * i;
    if (i % 2 === 0) svg.append(svgEl("text", { x: x0, y: H - 10, class: "xtick" }, data.bins[i].toFixed(1) + " m"));
    [[hr[i], SERIES_COLOUR[R], 0], [hl[i], SERIES_COLOUR[Lf], 1]].forEach(([v, c, k]) => {
      if (!v) return;
      const h = Math.max(1, (v / top) * ph);
      svg.append(svgEl("rect", { x: x0 + 3 + k * bw, y: T + ph - h, width: bw - 1, height: h, fill: c, rx: 2 }));
    });
    const hit = svgEl("rect", { x: x0, y: T, width: slot, height: ph, class: "hit", tabindex: 0,
      "aria-label": `${data.bins[i]}–${data.bins[i + 1]} m: ${hr[i] + hl[i]} cars` });
    const say = () => {
      const r = hit.getBoundingClientRect();
      showTip(`${i === 0 ? "under " + data.bins[1] : data.bins[i] + "–" + data.bins[i + 1]}${i === n - 1 ? "+" : ""} m\nTo Reading Road: ${hr[i]}\nTo Basingbourne Park: ${hl[i]}`,
        r.left + r.width / 2, r.top + 20);
    };
    hit.addEventListener("mouseenter", say); hit.addEventListener("focus", say);
    hit.addEventListener("mouseleave", hideTip); hit.addEventListener("blur", hideTip);
    hits.push(hit);
  }
  const rx = L + ((data.reference_m - data.bins[0]) / (data.bins[n] - data.bins[0])) * pw;
  svg.append(svgEl("line", { x1: rx, x2: rx, y1: T, y2: T + ph, stroke: "#e6e8ec", "stroke-dasharray": "4 3" }));
  svg.append(svgEl("text", { x: rx + 4, y: T + 12, class: "ytick", style: "text-anchor:start" }, `typical ${data.reference_m} m`));
  hits.forEach((h) => svg.append(h));
  box.replaceChildren(svg);
}

function initValidation() {
  api("GET", "/api/validation/switches").then((w) => {
    const pct = (v) => (v === null ? "–" : v > 0 ? `${v} % high` : v < 0 ? `${-v} % low` : "the same");
    $("switches").innerHTML = w.switches.length
      ? w.switches.map((r) => `<tr><td>${r.date}</td><td>${r.kind} ${r.time}</td>` +
        `<td>${r.day_mph ?? "–"} (${r.day_cars})</td><td>${r.night_mph ?? "–"} (${r.night_cars})</td>` +
        `<td>${pct(r.night_off_pct)}</td></tr>`).join("")
      : `<tr><td colspan="5" class="muted">No switches with night speeds yet: the first comes at the next dusk.</td></tr>`;
    $("switch-sum").innerHTML = w.suggested_night_pct === null
      ? `Night correction now ${w.night_correction_pct} %. ${w.compared} switch${w.compared === 1 ? "" : "es"} compared so far — 2 needed for a suggestion.`
      : `From ${w.compared} switches, the night correction should be <b>${w.suggested_night_pct > 0 ? "+" : ""}${w.suggested_night_pct} %</b> (now ${w.night_correction_pct} %).`;
  }).catch((e) => { $("switches").innerHTML = `<tr><td colspan="5">${e.message}</td></tr>`; });
  let period = "7d";
  async function load() {
    try {
      const d = await api("GET", `/api/validation?period=${period}`);
      document.querySelectorAll(".val-tiles .tile").forEach((t) => {
        const g = d.summary[t.dataset.key], s = g.wheelbase, l = g.length;
        const offText = (o) => o > 0 ? `reads ${o} % short` : o < 0 ? `reads ${-o} % long` : "matches";
        const lenText = l.count
          ? `length: middle ${l.median_m} m from ${l.count} cars (typical ${d.reference_length_m} m) · box ${g.mean_px} px wide`
          : "";
        if (!s.count) {
          t.querySelector(".num").textContent = "–";
          t.querySelector(".detail").innerHTML = "No wheelbases measured in this period yet." + (lenText ? "<br>" + lenText : "");
          return;
        }
        t.querySelector(".num").textContent = s.median_m + " m";
        t.querySelector(".detail").innerHTML =
          `most ${s.p10_m}–${s.p90_m} m · ${s.count} cars · against a typical car it ${offText(s.off_pct)}` +
          (lenText ? "<br>" + lenText : "");
      });
      drawHistogram($("hist"), d);
      const lo = d.left_out, parts = [];
      if (lo["van/lorry"]) parts.push(`${lo["van/lorry"]} vans/lorries`);
      if (lo.bus) parts.push(`${lo.bus} buses`);
      if (lo["no type"]) parts.push(`${lo["no type"]} from before types were recorded`);
      $("left-out").textContent = parts.length ? "Left out of the averages: " + parts.join(", ") + "." : "";
      const names = { to_reading_road: "Reading Road", to_basingbourne_park: "Basingbourne Park" };
      $("recent").innerHTML = d.recent.length ? d.recent.map((r) =>
        `<tr class="${r.kind === "car" ? "" : "muted"}"><td>${r.time}</td><td>${names[r.direction]}</td><td>${r.kind ?? "–"}</td><td>${r.px_width ?? "–"}</td><td>${r.wheelbase_m ?? "–"}</td><td>${r.length_m ?? "–"}</td><td>${r.speed_mph ?? "–"}</td></tr>`).join("")
        : `<tr><td colspan="7" class="muted">No measured vehicles in this period.</td></tr>`;
    } catch (e) {
      $("hist").textContent = "Couldn't load: " + e.message;
    }
  }
  document.querySelectorAll("#period button").forEach((b) => b.addEventListener("click", () => {
    period = b.dataset.p;
    document.querySelectorAll("#period button").forEach((x) => x.setAttribute("aria-checked", x === b));
    load();
  }));
  load();
}

document.addEventListener("DOMContentLoaded", () => {
  if ($("hist")) initValidation();
});
