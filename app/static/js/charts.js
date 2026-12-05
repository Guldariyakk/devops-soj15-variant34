/* CourseCheck — сыртқы тәуелділіксіз жеңіл SVG графиктер (CSP: script-src 'self'). */
(function (global) {
  "use strict";
  var NS = "http://www.w3.org/2000/svg";
  var PALETTE = ["#4f46e5", "#8b5cf6", "#3b82f6", "#06b6d4", "#22c55e", "#f59e0b", "#ef4444", "#ec4899"];
  var STATUS_COLORS = { success: "#16a34a", warning: "#f59e0b", danger: "#dc2626", info: "#3b82f6", muted: "#94a3b8" };

  function el(name, attrs, parent) {
    var node = document.createElementNS(NS, name);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(node);
    return node;
  }
  function svg(container, w, h) {
    container.innerHTML = "";
    return el("svg", { viewBox: "0 0 " + w + " " + h, role: "img", preserveAspectRatio: "xMidYMid meet" }, container);
  }
  function title(node, text) { var t = el("title", {}, node); t.textContent = text; }
  function text(parent, x, y, value, attrs) {
    var t = el("text", Object.assign({ x: x, y: y, "font-size": "11", fill: "#64748b" }, attrs || {}), parent);
    t.textContent = value;
    return t;
  }
  function empty(container, message) {
    container.innerHTML = '<div class="chart-empty"></div>';
    container.firstChild.textContent = message || "Деректер әлі жоқ";
  }
  /* Бүтін сандар үшін «әдемі» шкала: [жоғарғы_шек, қадам_саны] */
  function niceScale(max, fixedMax) {
    if (fixedMax) return [fixedMax, 4];
    if (max <= 4) return [Math.max(1, Math.ceil(max)), Math.max(1, Math.ceil(max))];
    var step = Math.ceil(max / 4);
    return [step * 4, 4];
  }
  function legend(target, items) {
    if (!target) return;
    target.innerHTML = "";
    items.forEach(function (it) {
      var span = document.createElement("span");
      var sw = document.createElement("i");
      sw.style.background = it.color;
      span.appendChild(sw);
      span.appendChild(document.createTextNode(it.label + " — " + it.value));
      target.appendChild(span);
    });
  }

  /* Сақиналы диаграмма */
  function donut(container, items, opts) {
    opts = opts || {};
    var total = items.reduce(function (s, i) { return s + i.value; }, 0);
    legend(opts.legend, items);
    if (!total) return empty(container);
    var size = 200, r = 78, cx = 100, cy = 100, stroke = 26, c = 2 * Math.PI * r, offset = 0;
    var s = svg(container, size, size);
    el("circle", { cx: cx, cy: cy, r: r, fill: "none", stroke: "#f1f5f9", "stroke-width": stroke }, s);
    items.forEach(function (it) {
      if (!it.value) return;
      var len = (it.value / total) * c;
      var seg = el("circle", {
        cx: cx, cy: cy, r: r, fill: "none", stroke: it.color, "stroke-width": stroke,
        "stroke-dasharray": len + " " + (c - len), "stroke-dashoffset": -offset,
        transform: "rotate(-90 " + cx + " " + cy + ")", class: "bar"
      }, s);
      title(seg, it.label + ": " + it.value);
      offset += len;
    });
    text(s, cx, cy - 2, String(total), { "text-anchor": "middle", "font-size": "30", "font-weight": "800", fill: "#0f172a" });
    text(s, cx, cy + 22, opts.caption || "барлығы", { "text-anchor": "middle", "font-size": "13" });
  }

  /* Тік бағаналы диаграмма */
  function bars(container, items, opts) {
    opts = opts || {};
    if (!items.length || items.every(function (i) { return !i.value; })) return empty(container, opts.emptyText);
    var w = 520, h = 240, pl = 36, pr = 10, pt = 18, pb = 44;
    var scale = niceScale(Math.max.apply(null, items.map(function (i) { return i.value; })), opts.max);
    var max = scale[0], steps = scale[1];
    var s = svg(container, w, h), cw = w - pl - pr, ch = h - pt - pb;
    for (var g = 0; g <= steps; g++) {
      var gy = pt + ch - (ch * g) / steps;
      el("line", { x1: pl, x2: w - pr, y1: gy, y2: gy, stroke: "#eef2f7" }, s);
      text(s, pl - 6, gy + 4, Math.round((max * g) / steps), { "text-anchor": "end" });
    }
    var slot = cw / items.length, bw = Math.min(56, slot * 0.6);
    items.forEach(function (it, i) {
      var bh = Math.max(0, (it.value / max) * ch), x = pl + slot * i + (slot - bw) / 2, y = pt + ch - bh;
      var color = it.color || PALETTE[i % PALETTE.length];
      var r = el("rect", { x: x, y: y, width: bw, height: Math.max(bh, 0.5), rx: 7, fill: color, class: "bar" }, s);
      title(r, it.label + ": " + it.value + (opts.suffix || ""));
      if (it.value) text(s, x + bw / 2, y - 6, it.value + (opts.suffix || ""), { "text-anchor": "middle", "font-weight": "700", fill: "#334155" });
      var lbl = it.label.length > 14 ? it.label.slice(0, 13) + "…" : it.label;
      text(s, x + bw / 2, h - pb + 18, lbl, { "text-anchor": "middle" });
    });
  }

  /* Көлденең бағаналы диаграмма */
  function hbars(container, items, opts) {
    opts = opts || {};
    if (!items.length) return empty(container);
    var rowH = 34, w = 520, pl = 190, pr = 50, h = items.length * rowH + 10;
    var max = Math.max.apply(null, items.map(function (i) { return i.value; })) || 1;
    var s = svg(container, w, h);
    items.forEach(function (it, i) {
      var y = 6 + i * rowH, bw = ((w - pl - pr) * it.value) / max;
      var lbl = it.label.length > 28 ? it.label.slice(0, 27) + "…" : it.label;
      text(s, pl - 10, y + 17, lbl, { "text-anchor": "end", fill: "#334155", "font-size": "12" });
      el("rect", { x: pl, y: y + 4, width: w - pl - pr, height: 18, rx: 9, fill: "#f1f5f9" }, s);
      var r = el("rect", { x: pl, y: y + 4, width: Math.max(bw, 4), height: 18, rx: 9, fill: PALETTE[i % PALETTE.length], class: "bar" }, s);
      title(r, it.label + ": " + it.value);
      text(s, pl + Math.max(bw, 4) + 8, y + 17, String(it.value), { "font-weight": "700", fill: "#334155", "font-size": "12" });
    });
  }

  /* Сызықтық (аудандық) диаграмма */
  function line(container, items) {
    if (!items.length) return empty(container);
    var w = 520, h = 240, pl = 30, pr = 12, pt = 16, pb = 40;
    var scale = niceScale(Math.max.apply(null, items.map(function (i) { return i.value; })));
    var max = scale[0], steps = scale[1];
    var s = svg(container, w, h), cw = w - pl - pr, ch = h - pt - pb;
    var defs = el("defs", {}, s), grad = el("linearGradient", { id: "lg-area", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    el("stop", { offset: "0", "stop-color": "#6366f1", "stop-opacity": ".35" }, grad);
    el("stop", { offset: "1", "stop-color": "#8b5cf6", "stop-opacity": "0" }, grad);
    for (var g = 0; g <= steps; g++) {
      var gy = pt + ch - (ch * g) / steps;
      el("line", { x1: pl, x2: w - pr, y1: gy, y2: gy, stroke: "#eef2f7" }, s);
      text(s, pl - 6, gy + 4, Math.round((max * g) / steps), { "text-anchor": "end" });
    }
    var step = items.length > 1 ? cw / (items.length - 1) : 0;
    var pts = items.map(function (it, i) { return [pl + step * i, pt + ch - (it.value / max) * ch]; });
    var d = pts.map(function (p, i) { return (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1); }).join(" ");
    el("path", { d: d + " L" + pts[pts.length - 1][0] + " " + (pt + ch) + " L" + pl + " " + (pt + ch) + " Z", fill: "url(#lg-area)" }, s);
    el("path", { d: d, fill: "none", stroke: "#6366f1", "stroke-width": 3, "stroke-linejoin": "round", "stroke-linecap": "round" }, s);
    pts.forEach(function (p, i) {
      var dot = el("circle", { cx: p[0], cy: p[1], r: 4, fill: "#fff", stroke: "#6366f1", "stroke-width": 2.5 }, s);
      title(dot, items[i].label + ": " + items[i].value);
      if ((items.length - 1 - i) % 2 === 0 || items.length < 8) text(s, p[0], h - pb + 18, items[i].short || items[i].label, { "text-anchor": "middle" });
    });
  }

  global.CCCharts = { donut: donut, bars: bars, hbars: hbars, line: line, PALETTE: PALETTE, STATUS_COLORS: STATUS_COLORS };
})(window);
