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
      $("state").textContent = c.state + (c.detail ? " — " + c.detail : "") + (c.gpu ? " · " + c.gpu : "") + (c.fps ? " · " + c.fps + " fps" : "");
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
// One series at a time (total or one direction), so no legend; colour follows the series.

const SERIES_COLOUR = {          // dataviz palette, dark-surface steps, fixed order
  total: "#338ced",              // slot 1 blue
  to_reading_road: "#e76624",    // slot 2 orange
  to_basingbourne_park: "#00a888", // slot 3 aqua
};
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

function drawBars(box, data, key) {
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
  // Group dividers (the weekly chart's days): before each labelled bar after the first
  if (data.group) {
    for (let i = data.group; i < n; i += data.group) {
      const x = L + (pw / n) * i;
      svg.append(svgEl("line", { x1: x, x2: x, y1: T, y2: T + ph, class: "divider" }));
    }
  }

  const slot = pw / n, bw = Math.min(24, Math.max(2, slot - 2));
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
      svg.append(svgEl("path", { fill: colour,
        d: `M${x},${T + ph} V${y + r} Q${x},${y} ${x + r},${y} H${x + bw - r} Q${x + bw},${y} ${x + bw},${y + r} V${T + ph} Z` }));
    }
    // Hit target: the whole column, bigger than the bar
    const hit = svgEl("rect", { x: L + slot * i, y: T, width: slot, height: ph, class: "hit", tabindex: 0,
      "aria-label": `${data.tips[i]}: ${v === null ? "no data" : v}` });
    const say = () => {
      // Above the bar's top (or the baseline for an empty slot)
      const r = hit.getBoundingClientRect(), scale = r.height / ph;
      const barTop = v ? ph - (v / top) * ph : ph;
      showTip(`${data.tips[i]} · ${v === null ? "no data" : vehicles(v)}`,
        r.left + r.width / 2, r.top + barTop * scale);
    };
    hit.addEventListener("mouseenter", say);
    hit.addEventListener("focus", say);
    hit.addEventListener("mouseleave", hideTip);
    hit.addEventListener("blur", hideTip);
    svg.append(hit);
  });
  box.replaceChildren(svg);
}

function initChart(card) {
  const kind = card.dataset.kind;
  const input = card.querySelector("input");
  const param = kind === "month" ? "month" : "date";
  let data = null, key = "total";

  function render() {
    if (!data) return;
    drawBars(card.querySelector(".chart"), data, key);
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
