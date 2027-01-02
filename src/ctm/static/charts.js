// Small dependency-free SVG charts: stacked bars (hourly energy), horizontal bars (cost stack), line (meter readings).
// Colors come from CSS variables --series-1..4 (validated categorical slots), assigned in fixed order by entity.
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const tip = () => document.getElementById("tip");
  const el = (n, a = {}) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); return e; };
  const fmt = (v, d = 1) => v == null ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: d });
  function niceMax(v) { if (v <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))); for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= v) return m * p; return 10 * p; }
  function showTip(evt, html) { const t = tip(); t.innerHTML = html; t.hidden = false; const x = Math.min(evt.clientX + 14, innerWidth - t.offsetWidth - 8); t.style.left = x + "px"; t.style.top = (evt.clientY + 14) + "px"; }
  function hideTip() { tip().hidden = true; }
  function legend(series) {
    const d = document.createElement("div"); d.className = "legend";
    series.forEach(s => { const sp = document.createElement("span"); sp.innerHTML = `<i style="background:${s.color}"></i>`; sp.append(s.name); d.append(sp); });
    return d;
  }
  // series: [{name, color, values[]}] aligned with labels[]
  function stackedBars(host, labels, series, unit) {
    host.innerHTML = ""; host.classList.add("chart");
    if (series.length > 1) host.append(legend(series));
    const W = 900, H = 260, L = 48, R = 10, T = 10, B = 26;
    const totals = labels.map((_, i) => series.reduce((a, s) => a + (s.values[i] || 0), 0));
    const max = niceMax(Math.max(...totals, 0));
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "stacked bar chart" });
    for (let k = 0; k <= 5; k++) {
      const y = T + (H - T - B) * (1 - k / 5);
      svg.append(el("line", { x1: L, x2: W - R, y1: y, y2: y, class: "grid" }));
      const tx = el("text", { x: L - 6, y: y + 4, "text-anchor": "end" }); tx.textContent = fmt(max * k / 5, max >= 10 ? 0 : 1); svg.append(tx);
    }
    const n = labels.length, slot = (W - L - R) / Math.max(n, 1), bw = Math.max(2, Math.min(28, slot - 3));
    labels.forEach((lab, i) => {
      const x = L + i * slot + (slot - bw) / 2; let y0 = H - B;
      series.forEach(s => {
        const v = s.values[i] || 0; if (v <= 0) return;
        const h = (H - T - B) * v / max; const gap = 2;
        svg.append(el("rect", { x, y: y0 - h + gap / 2, width: bw, height: Math.max(0, h - gap), rx: 2, fill: s.color }));
        y0 -= h;
      });
      if (n <= 48 ? i % Math.ceil(n / 12) === 0 : i % Math.ceil(n / 10) === 0) {
        const tx = el("text", { x: x + bw / 2, y: H - 8, "text-anchor": "middle" }); tx.textContent = lab.short; svg.append(tx);
      }
      const hit = el("rect", { x: L + i * slot, y: T, width: slot, height: H - T - B, fill: "transparent" });
      hit.addEventListener("mousemove", e => showTip(e, `<b>${lab.long}</b><br>` + series.map(s => `<i style="display:inline-block;width:8px;height:8px;background:${s.color};margin-right:4px"></i>${s.name}: ${fmt(s.values[i], 2)} ${unit}`).join("<br>") + `<br>Σ ${fmt(totals[i], 2)} ${unit}`));
      hit.addEventListener("mouseleave", hideTip);
      svg.append(hit);
    });
    host.append(svg);
  }
  // items: [{name, value}], one color (magnitude), value labels at bar ends
  function hbars(host, items, unit, color) {
    host.innerHTML = ""; host.classList.add("chart");
    const W = 900, rowH = 26, L = 250, R = 110, H = items.length * rowH + 8;
    const max = niceMax(Math.max(...items.map(i => i.value), 0));
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "bar chart" });
    items.forEach((it, i) => {
      const y = 4 + i * rowH, w = (W - L - R) * it.value / max;
      const name = el("text", { x: L - 8, y: y + 16, "text-anchor": "end" }); name.textContent = it.name; svg.append(name);
      const r = el("rect", { x: L, y: y + 4, width: Math.max(1, w), height: rowH - 10, rx: 3, fill: color || "var(--series-1)" });
      r.addEventListener("mousemove", e => showTip(e, `<b>${it.name}</b><br>${fmt(it.value, 2)} ${unit}${it.note ? "<br>" + it.note : ""}`));
      r.addEventListener("mouseleave", hideTip);
      svg.append(r);
      const v = el("text", { x: L + w + 6, y: y + 16 }); v.textContent = `${fmt(it.value, 0)} ${unit}${it.note ? " · " + it.note : ""}`; svg.append(v);
    });
    host.append(svg);
  }
  function line(host, labels, values, unit, color) {
    host.innerHTML = ""; host.classList.add("chart");
    const W = 900, H = 220, L = 48, R = 10, T = 10, B = 26;
    const max = niceMax(Math.max(...values, 0));
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "line chart" });
    for (let k = 0; k <= 5; k++) {
      const y = T + (H - T - B) * (1 - k / 5);
      svg.append(el("line", { x1: L, x2: W - R, y1: y, y2: y, class: "grid" }));
      const tx = el("text", { x: L - 6, y: y + 4, "text-anchor": "end" }); tx.textContent = fmt(max * k / 5, max >= 10 ? 0 : 2); svg.append(tx);
    }
    const n = values.length, X = i => L + (W - L - R) * (n <= 1 ? 0.5 : i / (n - 1)), Y = v => T + (H - T - B) * (1 - v / max);
    svg.append(el("path", { d: values.map((v, i) => `${i ? "L" : "M"}${X(i)},${Y(v)}`).join(""), fill: "none", stroke: color || "var(--series-1)", "stroke-width": 2 }));
    labels.forEach((lab, i) => { if (i % Math.ceil(n / 10) === 0) { const tx = el("text", { x: X(i), y: H - 8, "text-anchor": "middle" }); tx.textContent = lab.short; svg.append(tx); } });
    const cross = el("line", { y1: T, y2: H - B, stroke: "var(--text-secondary)", "stroke-dasharray": "3 3", visibility: "hidden" });
    const dot = el("circle", { r: 4.5, fill: color || "var(--series-1)", stroke: "var(--surface-1)", "stroke-width": 2, visibility: "hidden" });
    svg.append(cross, dot);
    const hit = el("rect", { x: L, y: T, width: W - L - R, height: H - T - B, fill: "transparent" });
    hit.addEventListener("mousemove", e => {
      const box = svg.getBoundingClientRect(), x = (e.clientX - box.left) * W / box.width;
      const i = Math.max(0, Math.min(n - 1, Math.round((x - L) / ((W - L - R) / Math.max(n - 1, 1)))));
      cross.setAttribute("x1", X(i)); cross.setAttribute("x2", X(i)); cross.setAttribute("visibility", "visible");
      dot.setAttribute("cx", X(i)); dot.setAttribute("cy", Y(values[i])); dot.setAttribute("visibility", "visible");
      showTip(e, `<b>${labels[i].long}</b><br>${fmt(values[i], 3)} ${unit}`);
    });
    hit.addEventListener("mouseleave", () => { hideTip(); cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); });
    svg.append(hit);
    host.append(svg);
  }
  window.Charts = { stackedBars, hbars, line, fmt };
})();
