// Small page scripts: no framework, no build step.
"use strict";

const $ = (id) => document.getElementById(id);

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
