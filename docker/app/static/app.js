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
      $("last").textContent = c.last_vehicle ? " · last vehicle " + c.last_vehicle.time + " towards " + c.last_vehicle.towards : "";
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
