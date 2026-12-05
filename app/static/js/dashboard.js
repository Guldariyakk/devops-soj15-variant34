/* Басты бет пен Статистика беттерінің графиктері: деректер REST API-дан (/api/v1/stats) алынады. */
(function () {
  "use strict";
  var C = window.CCCharts;
  function q(name) { return document.querySelector('[data-chart="' + name + '"]'); }
  function lg(name) { return document.querySelector('[data-legend="' + name + '"]'); }

  function render(data) {
    var status = data.by_status.map(function (s) {
      return { label: s.label, value: s.count, color: C.STATUS_COLORS[s.css] };
    });
    if (q("status")) C.donut(q("status"), status, { legend: lg("status"), caption: "жұмыс" });

    if (q("histogram")) {
      var colors = ["#dc2626", "#f97316", "#f59e0b", "#84cc16", "#16a34a"];
      C.bars(q("histogram"), data.originality_histogram.map(function (b, i) {
        return { label: b.label, value: b.count, color: colors[i] };
      }), { emptyText: "Тексерілген жұмыс әлі жоқ" });
    }
    if (q("timeline")) {
      C.line(q("timeline"), data.timeline.map(function (d) {
        var parts = d.date.split("-");
        return { label: d.date, short: parts[2] + "." + parts[1], value: d.count };
      }));
    }
    if (q("filetypes")) {
      var ft = { PDF: "#ef4444", DOCX: "#2563eb", TXT: "#64748b" };
      C.donut(q("filetypes"), data.by_file_type.map(function (f) {
        return { label: f.ext, value: f.count, color: ft[f.ext] || "#8b5cf6" };
      }), { legend: lg("filetypes"), caption: "файл" });
    }
    if (q("groups")) {
      C.bars(q("groups"), data.by_group.filter(function (g) { return g.avg_originality !== null; }).map(function (g) {
        return { label: g.group, value: g.avg_originality };
      }), { max: 100, suffix: "%", emptyText: "Тексерілген жұмыс әлі жоқ" });
    }
    if (q("disciplines")) {
      C.hbars(q("disciplines"), data.by_discipline.map(function (d) { return { label: d.discipline, value: d.count }; }));
    }
  }

  fetch("/api/v1/stats", { headers: { Accept: "application/json" } })
    .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then(render)
    .catch(function () {
      document.querySelectorAll("[data-chart]").forEach(function (c) {
        c.innerHTML = '<div class="chart-empty">Статистиканы жүктеу мүмкін болмады</div>';
      });
    });
})();
