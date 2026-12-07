// Track-record page: charts, countdowns and the list filter. Everything here is
// an enhancement; the numbers are all on the page as tables without it.
(function () {
  "use strict";
  var el = document.getElementById("tr-data");
  if (!el) return;
  var D = JSON.parse(el.textContent);
  var NS = "http://www.w3.org/2000/svg";
  var DAY = 864e5;
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function t(s) { return Date.parse(s + "T00:00:00Z"); }
  var ASOF = t(D.as_of);

  function svg(tag, attrs, parent) {
    var n = document.createElementNS(NS, tag);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function text(parent, x, y, s, cls, anchor) {
    var n = svg("text", { x: x, y: y, "class": cls || "lbl", "text-anchor": anchor || "start" }, parent);
    n.textContent = s;
    return n;
  }
  function fmtDate(ms, year) {
    var d = new Date(ms);
    return d.getUTCDate() + " " + MON[d.getUTCMonth()] + (year ? " " + d.getUTCFullYear() : "");
  }
  function num(x) { return Math.abs(x - Math.round(x)) < 0.05 ? String(Math.round(x)) : x.toFixed(1); }
  function niceMax(v) {
    var steps = [2, 4, 5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100];
    for (var i = 0; i < steps.length; i++) if (steps[i] >= v) return steps[i];
    return Math.ceil(v / 50) * 50;
  }
  function yTicks(max) {
    var step = max <= 5 ? 1 : max <= 10 ? 2 : max <= 20 ? 5 : max <= 50 ? 10 : 20;
    var out = [];
    for (var v = 0; v <= max + 1e-9; v += step) out.push(v);
    return out;
  }
  function monthTicks(x0, x1, minGap, scale) {
    var d = new Date(x0), out = [], last = -1e9;
    d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() + 1);
    while (d.getTime() <= x1) {
      var px = scale(d.getTime());
      if (px - last >= minGap) {
        out.push({ ms: d.getTime(), label: MON[d.getUTCMonth()] + (d.getUTCMonth() === 0 ? " " + d.getUTCFullYear() : "") });
        last = px;
      }
      d.setUTCMonth(d.getUTCMonth() + 1);
    }
    return out;
  }
  // A step path: holds each value until the next date.
  function stepPath(pts, x, y, xEnd) {
    if (!pts.length) return "";
    var s = "M" + x(pts[0][0]) + "," + y(pts[0][1]);
    for (var i = 1; i < pts.length; i++) s += "H" + x(pts[i][0]) + "V" + y(pts[i][1]);
    return s + "H" + x(xEnd);
  }
  function tooltip(fig) {
    var tip = fig.querySelector(".ctip");
    if (!tip) { tip = document.createElement("div"); tip.className = "ctip"; tip.setAttribute("role", "status"); fig.appendChild(tip); }
    return tip;
  }
  function showTip(fig, tip, px, py, rows, title) {
    tip.textContent = "";
    var h = document.createElement("div"); h.className = "ct-h"; h.textContent = title; tip.appendChild(h);
    rows.forEach(function (r) {
      var row = document.createElement("div"); row.className = "ct-r";
      var k = document.createElement("span"); k.className = r.key ? "ct-k " + r.key : "ct-k none"; row.appendChild(k);
      var v = document.createElement("b"); v.textContent = r.value; row.appendChild(v);
      var l = document.createElement("span"); l.textContent = " " + r.label; row.appendChild(l);
      tip.appendChild(row);
    });
    tip.style.display = "block";
    var fw = fig.clientWidth, tw = tip.offsetWidth;
    var left = px + 14; if (left + tw > fw) left = Math.max(0, px - tw - 14);
    tip.style.left = left + "px"; tip.style.top = Math.max(0, py - 10) + "px";
  }
  function hideTip(tip) { tip.style.display = "none"; }

  // ---------------------------------------------------------------- cohort
  var range = "near";
  function drawCohort() {
    var fig = document.getElementById("c-cohort");
    if (!fig) return;
    var plot = fig.querySelector(".plot");
    plot.textContent = "";
    var W = plot.clientWidth, narrow = W < 520;
    var H = narrow ? 260 : 320, m = { l: 34, r: narrow ? 64 : 96, t: 22, b: 30 };
    var S = D.steps;
    if (!S.length) return;
    var first = t(S[0].date), last = t(S[S.length - 1].date);
    var x0 = Math.min(first, ASOF) - 14 * DAY;
    var x1 = range === "near" ? Math.min(last, ASOF + 122 * DAY) : last;
    x1 = Math.max(x1, ASOF + 30 * DAY);
    var vis = S.filter(function (s) { return t(s.date) <= x1; });
    var ymax = niceMax(Math.max(2, vis.reduce(function (a, s) { return Math.max(a, s.hi, s.obs || 0); }, 0)));
    var x = function (ms) { return m.l + (ms - x0) / (x1 - x0) * (W - m.l - m.r); };
    var y = function (v) { return H - m.b - v / ymax * (H - m.t - m.b); };
    var g = svg("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, "aria-hidden": "true" }, plot);

    yTicks(ymax).forEach(function (v) {
      svg("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), "class": v ? "grid" : "axis" }, g);
      text(g, m.l - 8, y(v) + 4, String(v), "tick", "end");
    });
    monthTicks(x0, x1, narrow ? 46 : 40, x).forEach(function (tk) {
      text(g, x(tk.ms), H - m.b + 18, tk.label, "tick", "middle");
    });

    var exp = [[x0, 0]], lo = [[x0, 0]], hi = [[x0, 0]];
    vis.forEach(function (s) { exp.push([t(s.date), s.exp]); lo.push([t(s.date), s.lo]); hi.push([t(s.date), s.hi]); });
    var past = [[x0, 0]];
    S.forEach(function (s) { if (s.past) past.push([t(s.date), s.obs]); });

    var defs = svg("defs", {}, g);
    var id = "cl" + Math.random().toString(36).slice(2, 7);
    svg("rect", { x: 0, y: 0, width: x(ASOF), height: H }, svg("clipPath", { id: id + "a" }, defs));
    svg("rect", { x: x(ASOF), y: 0, width: W, height: H }, svg("clipPath", { id: id + "b" }, defs));

    ["a", "b"].forEach(function (side) {
      var grp = svg("g", { "clip-path": "url(#" + id + side + ")", "class": side === "b" ? "future" : "" }, g);
      // Range wash: upper step path, then back along the lower one.
      var up = stepPath(hi, x, y, x1), down = "";
      for (var i = lo.length - 1; i >= 0; i--) {
        var nx = i === lo.length - 1 ? x(x1) : x(lo[i + 1][0]);
        down += "L" + nx + "," + y(lo[i][1]) + "L" + x(lo[i][0]) + "," + y(lo[i][1]);
      }
      svg("path", { d: up + down + "Z", "class": "rng" }, grp);
      svg("path", { d: stepPath(exp, x, y, x1), "class": "ln-exp" }, grp);
    });

    // Today.
    svg("line", { x1: x(ASOF), x2: x(ASOF), y1: m.t - 6, y2: H - m.b, "class": "today" }, g);
    text(g, x(ASOF) + 5, m.t - 8, "Now", "tick");

    // What happened.
    svg("path", { d: stepPath(past, x, y, ASOF), "class": "ln-obs" }, g);
    var endV = past[past.length - 1][1];
    svg("circle", { cx: x(ASOF), cy: y(endV), r: 4.5, "class": "dot-obs" }, g);
    var lastExp = vis.length ? vis[vis.length - 1] : null;
    text(g, x(ASOF) + 8, y(endV) - 22, endV + " of " + D.scored + " went as expected", "dlabel halo");
    if (D.waiting) text(g, x(ASOF) + 8, y(endV) - 8, D.waiting + (narrow ? " more resolved early" :
      " more resolved early, counted on their deadlines"), "tick halo");
    if (lastExp) {
      var ly = y(lastExp.exp);
      if (narrow) {
        text(g, W - m.r + 6, ly + 4, num(lastExp.exp), "dlabel sm");
        text(g, W - m.r + 6, ly + 18, "expected", "tick");
        text(g, W - m.r + 6, ly + 31, "by " + fmtDate(t(lastExp.date)), "tick");
      } else {
        text(g, W - m.r + 6, ly + 4, num(lastExp.exp) + " expected", "dlabel sm");
        text(g, W - m.r + 6, ly + 18, "by " + fmtDate(t(lastExp.date)), "tick");
      }
    }

    // Hover and keyboard: snap to the nearest deadline.
    var tip = tooltip(fig);
    var cross = svg("line", { y1: m.t, y2: H - m.b, "class": "cross", visibility: "hidden" }, g);
    var hit = svg("rect", { x: m.l, y: 0, width: W - m.l - m.r, height: H, fill: "transparent" }, g);
    var idx = -1;
    function at(i) {
      if (i < 0 || i >= vis.length) return;
      idx = i;
      var s = vis[i], px = x(t(s.date));
      cross.setAttribute("x1", px); cross.setAttribute("x2", px); cross.setAttribute("visibility", "visible");
      var rows = [];
      if (s.obs !== null) rows.push({ key: "k-obs", value: s.obs, label: "went as expected" });
      rows.push({ key: "k-exp", value: num(s.exp), label: "should, given the bands" });
      rows.push({ key: "k-rng", value: s.lo + " to " + s.hi, label: "range (90%)" });
      rows.push({ key: "", value: s.n, label: (s.past ? "scored by then" : "will be scored by then") });
      showTip(fig, tip, px, y(s.hi), rows, fmtDate(t(s.date), true) + " · " + s.due + " due");
    }
    function near(px) {
      var best = 0, bd = 1e9;
      vis.forEach(function (s, i) { var dd = Math.abs(x(t(s.date)) - px); if (dd < bd) { bd = dd; best = i; } });
      return best;
    }
    hit.addEventListener("pointermove", function (ev) {
      var r = g.getBoundingClientRect(); at(near(ev.clientX - r.left));
    });
    hit.addEventListener("pointerleave", function () { cross.setAttribute("visibility", "hidden"); hideTip(tip); });
    plot.tabIndex = 0;
    plot.setAttribute("aria-label", "Chart. Use the arrow keys to step through deadlines.");
    plot.onkeydown = function (ev) {
      if (ev.key === "ArrowRight") { at(Math.min(vis.length - 1, idx + 1)); ev.preventDefault(); }
      if (ev.key === "ArrowLeft") { at(Math.max(0, idx - 1)); ev.preventDefault(); }
    };
    plot.onfocus = function () { at(Math.max(0, vis.findIndex(function (s) { return !s.past; }) - 1)); };
    plot.onblur = function () { cross.setAttribute("visibility", "hidden"); hideTip(tip); };
  }

  // ---------------------------------------------------------------- progress
  function drawProgress() {
    var box = document.getElementById("c-progress");
    if (!box) return;
    box.textContent = "";
    var P = D.progress;
    var x0 = t(D.first), x1 = 0;
    P.forEach(function (p) { x1 = Math.max(x1, t(p.dates[p.dates.length - 1])); });
    x1 += 10 * DAY;
    var ymax = niceMax(Math.max(D.target + 3, Math.max.apply(null, P.map(function (p) { return p.total; }))));
    P.forEach(function (p) {
      var fig = document.createElement("figure");
      fig.className = "chart panel";
      var cap = document.createElement("figcaption"); cap.className = "ctitle";
      cap.textContent = p.band; fig.appendChild(cap);
      var sub = document.createElement("div"); sub.className = "psub";
      sub.textContent = p.scored + " scored now · " + p.total + " by " + fmtDate(t(p.dates[p.dates.length - 1]), true);
      fig.appendChild(sub);
      var plot = document.createElement("div"); plot.className = "plot"; fig.appendChild(plot);
      box.appendChild(fig);
      var W = plot.clientWidth, H = 150, m = { l: 26, r: 10, t: 10, b: 24 };
      var x = function (ms) { return m.l + (ms - x0) / (x1 - x0) * (W - m.l - m.r); };
      var y = function (v) { return H - m.b - v / ymax * (H - m.t - m.b); };
      var g = svg("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, "aria-hidden": "true" }, plot);
      yTicks(ymax).forEach(function (v) {
        if (v % 10 && v) return;
        svg("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), "class": v ? "grid" : "axis" }, g);
        text(g, m.l - 6, y(v) + 4, String(v), "tick", "end");
      });
      monthTicks(x0, x1, 52, x).forEach(function (tk) { text(g, x(tk.ms), H - m.b + 16, tk.label, "tick", "middle"); });
      svg("line", { x1: m.l, x2: W - m.r, y1: y(D.target), y2: y(D.target), "class": "target" }, g);
      text(g, m.l + 4, y(D.target) - 5, "about " + D.target + " to show a large error", "tick");
      var pts = [[x0, 0]], c = 0;
      p.dates.forEach(function (ds) { c += 1; pts.push([t(ds), c]); });
      var id = "pc" + Math.random().toString(36).slice(2, 7);
      var defs = svg("defs", {}, g);
      svg("rect", { x: 0, y: 0, width: x(ASOF), height: H }, svg("clipPath", { id: id + "a" }, defs));
      svg("rect", { x: x(ASOF), y: 0, width: W, height: H }, svg("clipPath", { id: id + "b" }, defs));
      svg("path", { d: stepPath(pts, x, y, x1), "class": "ln-prog", "clip-path": "url(#" + id + "a)" }, g);
      svg("path", { d: stepPath(pts, x, y, x1), "class": "ln-prog future", "clip-path": "url(#" + id + "b)" }, g);
      svg("circle", { cx: x(ASOF), cy: y(p.scored), r: 4, "class": "dot-prog" }, g);
      // Hover: how many scored by the date under the pointer.
      var tip = tooltip(fig);
      var cross = svg("line", { y1: m.t, y2: H - m.b, "class": "cross", visibility: "hidden" }, g);
      var hit = svg("rect", { x: m.l, y: 0, width: W - m.l - m.r, height: H, fill: "transparent" }, g);
      hit.addEventListener("pointermove", function (ev) {
        var r = g.getBoundingClientRect(), px = ev.clientX - r.left;
        var ms = x0 + (px - m.l) / (W - m.l - m.r) * (x1 - x0), n = 0;
        p.dates.forEach(function (ds) { if (t(ds) <= ms) n++; });
        cross.setAttribute("x1", px); cross.setAttribute("x2", px); cross.setAttribute("visibility", "visible");
        showTip(fig, tip, px, 30, [{ key: "k-prog", value: n, label: ms <= ASOF ? "scored" : "scored, from set deadlines" }], fmtDate(ms, true));
      });
      hit.addEventListener("pointerleave", function () { cross.setAttribute("visibility", "hidden"); hideTip(tip); });
    });
  }

  // ---------------------------------------------------------------- weekly columns
  function columns(id, series, keys, labelCaps) {
    var fig = document.getElementById(id);
    if (!fig) return;
    var plot = fig.querySelector(".plot");
    plot.textContent = "";
    var W = plot.clientWidth, H = 180, m = { l: 24, r: 6, t: 16, b: 26 };
    var W8 = D.weeks;
    var tot = W8.map(function (w) { return keys.reduce(function (a, k) { return a + w[k.k]; }, 0); });
    var ymax = niceMax(Math.max(2, Math.max.apply(null, tot)));
    var band = (W - m.l - m.r) / W8.length, bw = Math.min(24, band * 0.62);
    var y = function (v) { return H - m.b - v / ymax * (H - m.t - m.b); };
    var g = svg("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, "aria-hidden": "true" }, plot);
    yTicks(ymax).forEach(function (v) {
      if (ymax > 6 && v % 2) return;
      svg("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), "class": v ? "grid" : "axis" }, g);
      text(g, m.l - 6, y(v) + 4, String(v), "tick", "end");
    });
    var tip = tooltip(fig);
    W8.forEach(function (w, i) {
      var cx = m.l + band * i + band / 2;
      if (i % (band < 26 ? 3 : band < 40 ? 2 : 1) === 0 || i === W8.length - 1)
        text(g, cx, H - m.b + 16, String(w.issue).padStart(2, "0"), "tick", "middle");
      var base = 0, segs = keys.filter(function (k) { return w[k.k] > 0; });
      segs.forEach(function (k, j) {
        var v = w[k.k], top = y(base + v), bot = y(base);
        var h = bot - top - (j > 0 ? 2 : 0);   // 2px surface gap between stacked parts
        var isTop = j === segs.length - 1, r = Math.min(4, h / 2, bw / 2);
        var xL = cx - bw / 2, xR = cx + bw / 2, yB = bot - (j > 0 ? 2 : 0), yT = yB - h;
        var d = isTop
          ? "M" + xL + "," + yB + "V" + (yT + r) + "Q" + xL + "," + yT + " " + (xL + r) + "," + yT +
            "H" + (xR - r) + "Q" + xR + "," + yT + " " + xR + "," + (yT + r) + "V" + yB + "Z"
          : "M" + xL + "," + yB + "V" + yT + "H" + xR + "V" + yB + "Z";
        svg("path", { d: d, "class": "bar " + k.cls }, g);
        base += v;
      });
      if (labelCaps && tot[i] > 0) text(g, cx, y(tot[i]) - 5, String(tot[i]), "cap", "middle");
      var hit = svg("rect", { x: cx - band / 2, y: m.t, width: band, height: H - m.t - m.b, fill: "transparent", tabindex: 0, "class": "hit" }, g);
      var show = function () {
        hit.classList.add("on");
        showTip(fig, tip, cx, y(tot[i]),
          keys.map(function (k) { return { key: k.cls, value: w[k.k], label: k.label }; }),
          "Issue " + String(w.issue).padStart(2, "0") + " · week of " + fmtDate(t(w.date)));
      };
      var hide = function () { hit.classList.remove("on"); hideTip(tip); };
      hit.addEventListener("pointerenter", show); hit.addEventListener("focus", show);
      hit.addEventListener("pointerleave", hide); hit.addEventListener("blur", hide);
    });
  }

  function drawAll() {
    drawCohort();
    drawProgress();
    columns("c-added", null, [{ k: "added", cls: "sw-added", label: "published" }], true);
    columns("c-resolved", null, [
      { k: "true", cls: "sw-true", label: "held" },
      { k: "false", cls: "sw-false", label: "did not hold" },
      { k: "void", cls: "sw-void", label: "voided or reworded" }], false);
  }

  document.querySelectorAll(".ctl button[data-range]").forEach(function (b) {
    b.addEventListener("click", function () {
      range = b.getAttribute("data-range");
      document.querySelectorAll(".ctl button[data-range]").forEach(function (o) {
        o.setAttribute("aria-pressed", o === b ? "true" : "false");
      });
      drawCohort();
    });
  });
  var lastW = 0, pending = null;
  function onResize() {
    var w = document.querySelector(".wrap").clientWidth;
    if (w === lastW) return;
    lastW = w; drawAll();
  }
  addEventListener("resize", function () { clearTimeout(pending); pending = setTimeout(onResize, 120); });
  onResize();
  document.documentElement.classList.add("tr-js");

  // ---------------------------------------------------------------- countdowns
  var today = new Date(); today = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  document.querySelectorAll(".countdown[data-date]").forEach(function (c) {
    var n = Math.round((t(c.getAttribute("data-date")) - today) / DAY);
    c.textContent = n > 1 ? "in " + n + " days" : n === 1 ? "tomorrow" : n === 0 ? "today" : "deadline passed";
    if (n <= 0) c.classList.add("passed");
  });

  // ---------------------------------------------------------------- list filter
  var reg = document.querySelector(".tablewrap.reg tbody");
  var f = {};
  document.querySelectorAll("[data-f]").forEach(function (i) { f[i.getAttribute("data-f")] = i; });
  function apply() {
    if (!reg) return;
    var q = (f.q && f.q.value || "").trim().toLowerCase(), shown = 0, all = 0;
    reg.querySelectorAll("tr").forEach(function (r) {
      all++;
      var ok = (!f.status.value || r.dataset.status === f.status.value) &&
               (!f.band.value || r.dataset.band === f.band.value) &&
               (!f.axis.value || r.dataset.axis === f.axis.value) &&
               (!q || r.textContent.toLowerCase().indexOf(q) !== -1);
      r.hidden = !ok; if (ok) shown++;
    });
    var fc = document.querySelector(".fcount");
    if (fc) fc.textContent = shown === all ? all + " judgments" : shown + " of " + all;
  }
  Object.keys(f).forEach(function (k) { f[k].addEventListener("input", apply); });
  apply();

  // Reader events, counted anonymously by GoatCounter, once per page view each.
  var seen = {};
  function count(path) {
    if (seen[path]) return; seen[path] = true;
    var gc = window.goatcounter;
    if (gc && gc.count) gc.count({ path: path, title: path, event: true });
  }
  document.addEventListener("pointerover", function (ev) {
    var fig = ev.target.closest && ev.target.closest("figure.chart[data-chart], .multiples");
    if (fig) count("track-record/hover-" + (fig.getAttribute("data-chart") || "chart"));
  });
  document.querySelectorAll(".ctl button").forEach(function (b) {
    b.addEventListener("click", function () { count("track-record/range-" + b.getAttribute("data-range")); });
  });
  Object.keys(f).forEach(function (k) { f[k].addEventListener("change", function () { count("track-record/filter-" + k); }); });
  document.querySelectorAll("details.tv").forEach(function (dt) {
    dt.addEventListener("toggle", function () { if (dt.open) count("track-record/table-view"); });
  });
})();
