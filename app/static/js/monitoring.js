/* Жүйе мониторингі: /health эндпоинтін әр 10 секунд сайын сұрап, карточкаларды жаңартады. */
(function () {
  "use strict";
  var pre = document.getElementById("health-json");
  if (!pre) return;

  function setCard(name, ok) {
    var card = document.querySelector('[data-check="' + name + '"]');
    if (!card) return;
    card.classList.toggle("ok", ok);
    card.classList.toggle("error", !ok);
    var badge = card.querySelector("[data-badge]");
    badge.className = "badge " + (ok ? "badge-success" : "badge-danger");
    badge.textContent = ok ? "Қолжетімді" : "Қолжетімсіз";
  }
  function field(name, value) {
    var node = document.querySelector('[data-field="' + name + '"]');
    if (node) node.textContent = value;
  }
  function fmtUptime(sec) {
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return (h ? h + " сағ " : "") + (m ? m + " мин " : "") + s + " с";
  }

  function apply(code, data) {
    var c = data.checks || {};
    var ok = code === 200;
    var overall = document.getElementById("overall-badge");
    overall.className = "badge " + (ok ? "badge-success" : "badge-danger");
    overall.textContent = ok ? "Барлығы жұмыс істейді" : "Ақау анықталды";
    document.getElementById("http-code").textContent = code;
    document.getElementById("last-check").textContent = new Date().toLocaleTimeString("kk-KZ");
    setCard("application", true);
    if (c.database) {
      setCard("database", c.database.status === "ok");
      field("db-latency", c.database.latency_ms + " мс");
      field("db-info", c.database.version || c.database.error || "—");
    }
    if (c.storage) {
      setCard("storage", c.storage.status === "ok");
      field("files", c.storage.files !== undefined ? c.storage.files : "—");
      field("writable", c.storage.writable ? "Иә" : "Жоқ");
      field("free", (c.storage.free_mb !== undefined ? c.storage.free_mb : "—") + " МБ");
    }
    field("uptime", fmtUptime(data.uptime_seconds || 0));
    field("pid", (data.python || "") + " / " + (data.pid || ""));
    pre.textContent = JSON.stringify(data, null, 2);
  }

  function refresh(manual) {
    fetch("/health", { cache: "no-store" })
      .then(function (r) { return r.json().then(function (j) { apply(r.status, j); }); })
      .then(function () { if (manual) window.ccToast("Күй жаңартылды"); })
      .catch(function () {
        setCard("application", false);
        document.getElementById("http-code").textContent = "—";
        window.ccToast("Веб-қосымша жауап бермейді", "error");
      });
  }
  document.getElementById("refresh-health").addEventListener("click", function () { refresh(true); });
  setInterval(refresh, 10000);
  refresh(false);
})();
