/* Dependency-free SVG charts with hover tooltips. Colours come from CSS custom properties. */
"use strict";

const Charts = (() => {
  const NS = "http://www.w3.org/2000/svg";
  let W = 820; // set per chart to the container's pixel width so text stays at true size
  const fit = (container) => { W = Math.max(300, Math.floor(container.clientWidth || 820)); };

  function el(tag, attrs = {}, parent) {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (parent) parent.appendChild(node);
    return node;
  }

  function text(parent, x, y, str, attrs = {}) {
    const t = el("text", { x, y, ...attrs }, parent);
    t.textContent = str;
    return t;
  }

  // Tooltip: rows are [label, value] pairs rendered as text nodes (never HTML).
  const tip = () => document.getElementById("tooltip");
  function showTip(evt, title, rows) {
    const t = tip();
    t.replaceChildren();
    const h = document.createElement("strong");
    h.textContent = title;
    t.appendChild(h);
    for (const [k, v] of rows) {
      const line = document.createElement("div");
      line.textContent = `${k}: ${v}`;
      t.appendChild(line);
    }
    t.hidden = false;
    const x = Math.min(evt.clientX + 14, window.innerWidth - t.offsetWidth - 8);
    const y = Math.min(evt.clientY + 14, window.innerHeight - t.offsetHeight - 8);
    t.style.left = `${x}px`;
    t.style.top = `${y}px`;
  }
  function hideTip() { tip().hidden = true; }

  function niceMax(v) {
    if (v <= 0) return 1;
    const p = 10 ** Math.floor(Math.log10(v));
    const m = v / p;
    return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p;
  }

  function legend(container, items) {
    if (items.length < 2) return;
    const box = document.createElement("div");
    box.className = "legend";
    for (const it of items) {
      const s = document.createElement("span");
      const sw = document.createElement("i");
      sw.style.background = `var(${it.color})`;
      if (it.line) sw.className = "line";
      s.append(sw, document.createTextNode(it.name));
      box.appendChild(s);
    }
    container.appendChild(box);
  }

  function yAxis(svg, m, h, max, fmt, ticks = 4) {
    const g = el("g", { class: "axis" }, svg);
    for (let i = 0; i <= ticks; i++) {
      const v = (max * i) / ticks;
      const y = m.t + h - (h * i) / ticks;
      el("line", { x1: m.l, x2: W - m.r, y1: y, y2: y }, g);
      text(g, m.l - 6, y + 4, fmt(v), { "text-anchor": "end" });
    }
  }

  /**
   * Vertical bars. opts: labels, values, color(i) -> css var, overlay {name, values},
   * yFmt, tipRows(i), marker {index, label}, height, legendItems, xEvery.
   */
  function bars(container, opts) {
    container.replaceChildren();
    fit(container);
    if (opts.legendItems) legend(container, opts.legendItems);
    const H = opts.height || 260;
    const m = { t: 12, r: 12, b: 34, l: 64 };
    const h = H - m.t - m.b;
    const n = opts.values.length;
    const all = opts.values.concat(opts.overlay ? opts.overlay.values : []);
    const max = niceMax(Math.max(...all));
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
      "aria-label": opts.ariaLabel || "Bar chart" }, container);
    yAxis(svg, m, h, max, opts.yFmt);
    const step = (W - m.l - m.r) / n;
    const bw = Math.max(2, step - 2); // 2px surface gap between adjacent bars
    const every = Math.max(opts.xEvery || 1, Math.ceil(n / Math.max(4, Math.floor(W / 70))));
    opts.values.forEach((v, i) => {
      const x = m.l + i * step + 1;
      const bh = (h * Math.max(v, 0)) / max;
      el("rect", { x, y: m.t + h - bh, width: bw, height: Math.max(bh, 0), rx: Math.min(4, bw / 3),
        fill: `var(${opts.color ? opts.color(i) : "--series-1"})` }, svg);
      if (i % every === 0) {
        text(svg, x + bw / 2, H - m.b + 16, opts.labels[i], { "text-anchor": "middle" });
      }
      const hit = el("rect", { x: m.l + i * step, y: m.t, width: step, height: h,
        fill: "transparent" }, svg);
      hit.addEventListener("mousemove", (e) => showTip(e, opts.tipTitle ? opts.tipTitle(i) :
        opts.labels[i], opts.tipRows(i)));
      hit.addEventListener("mouseleave", hideTip);
    });
    if (opts.overlay) {
      const pts = opts.overlay.values.map((v, i) =>
        [m.l + i * step + step / 2, m.t + h - (h * v) / max]);
      el("polyline", { points: pts.map((p) => p.join(",")).join(" "), fill: "none",
        stroke: "var(--text-primary)", "stroke-width": 2, "pointer-events": "none" }, svg);
      for (const [x, y] of pts) {
        el("circle", { cx: x, cy: y, r: 4, fill: "var(--text-primary)",
          stroke: "var(--surface-1)", "stroke-width": 2, "pointer-events": "none" }, svg);
      }
    }
    if (opts.marker) {
      const x = m.l + opts.marker.index * step;
      el("line", { x1: x, x2: x, y1: m.t - 4, y2: m.t + h, stroke: "var(--text-primary)",
        "stroke-dasharray": "4 3", "stroke-width": 1.5, "pointer-events": "none" }, svg);
      text(svg, x + 4, m.t + 8, opts.marker.label, { class: "label" });
    }
    if (opts.xTitle) text(svg, W / 2, H - 2, opts.xTitle, { "text-anchor": "middle" });
  }

  /** Horizontal ranked bars with direct value labels. opts: labels, values, fmt, tipRows, onClick */
  function hbars(container, opts) {
    container.replaceChildren();
    fit(container);
    const row = 24;
    const m = { t: 4, r: 64, b: 4, l: Math.min(250, Math.round(W * 0.42)) };
    const maxChars = Math.floor((m.l - 10) / 7.4);
    const H = m.t + m.b + row * opts.values.length;
    const max = Math.max(...opts.values, 1);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
      "aria-label": opts.ariaLabel || "Ranked bar chart" }, container);
    opts.values.forEach((v, i) => {
      const y = m.t + i * row;
      const bw = ((W - m.l - m.r) * v) / max;
      const label = opts.labels[i].length > maxChars ?
        `${opts.labels[i].slice(0, maxChars - 1)}…` : opts.labels[i];
      text(svg, m.l - 8, y + 16, label, { "text-anchor": "end", class: "label" });
      el("rect", { x: m.l, y: y + 4, width: Math.max(bw, 1), height: row - 8, rx: 4,
        fill: "var(--series-1)" }, svg);
      text(svg, m.l + bw + 6, y + 16, opts.fmt(v));
      const hit = el("rect", { x: 0, y, width: W, height: row, fill: "transparent",
        style: opts.onClick ? "cursor:pointer" : "" }, svg);
      hit.addEventListener("mousemove", (e) => showTip(e, opts.labels[i], opts.tipRows(i)));
      hit.addEventListener("mouseleave", hideTip);
      if (opts.onClick) hit.addEventListener("click", () => opts.onClick(i));
    });
  }

  /** Line with crosshair. opts: points [[x,y]], logX, xFmt, yFmt, xTitle, tipRows(point) */
  function line(container, opts) {
    container.replaceChildren();
    fit(container);
    const H = opts.height || 260;
    const m = { t: 12, r: 16, b: 38, l: 56 };
    const h = H - m.t - m.b;
    const w = W - m.l - m.r;
    const xs = opts.points.map((p) => p[0]);
    const tx = opts.logX ? Math.log10 : (v) => v;
    const x0 = tx(Math.min(...xs));
    const x1 = tx(Math.max(...xs));
    const px = (v) => m.l + (w * (tx(v) - x0)) / (x1 - x0 || 1);
    const py = (v) => m.t + h - h * v;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
      "aria-label": opts.ariaLabel || "Line chart" }, container);
    yAxis(svg, m, h, 1, opts.yFmt);
    const g = el("g", { class: "axis" }, svg);
    for (const t of opts.xTicks) text(g, px(t), H - m.b + 16, opts.xFmt(t), { "text-anchor": "middle" });
    el("polyline", { points: opts.points.map((p) => `${px(p[0])},${py(p[1])}`).join(" "),
      fill: "none", stroke: "var(--series-1)", "stroke-width": 2 }, svg);
    if (opts.xTitle) text(svg, m.l + w / 2, H - 4, opts.xTitle, { "text-anchor": "middle" });
    const cross = el("line", { y1: m.t, y2: m.t + h, stroke: "var(--text-secondary)",
      "stroke-width": 1, visibility: "hidden" }, svg);
    const dot = el("circle", { r: 4, fill: "var(--series-1)", stroke: "var(--surface-1)",
      "stroke-width": 2, visibility: "hidden" }, svg);
    const hit = el("rect", { x: m.l, y: m.t, width: w, height: h, fill: "transparent" }, svg);
    hit.addEventListener("mousemove", (e) => {
      const box = svg.getBoundingClientRect();
      const sx = ((e.clientX - box.left) / box.width) * W;
      let best = opts.points[0];
      for (const p of opts.points) if (Math.abs(px(p[0]) - sx) < Math.abs(px(best[0]) - sx)) best = p;
      cross.setAttribute("x1", px(best[0]));
      cross.setAttribute("x2", px(best[0]));
      dot.setAttribute("cx", px(best[0]));
      dot.setAttribute("cy", py(best[1]));
      cross.setAttribute("visibility", "visible");
      dot.setAttribute("visibility", "visible");
      showTip(e, opts.tipTitle(best), opts.tipRows(best));
    });
    hit.addEventListener("mouseleave", () => {
      cross.setAttribute("visibility", "hidden");
      dot.setAttribute("visibility", "hidden");
      hideTip();
    });
  }

  return { bars, hbars, line, legend };
})();
