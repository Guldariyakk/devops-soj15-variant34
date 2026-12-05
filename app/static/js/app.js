/* CourseCheck — жалпы интерфейс логикасы */
(function () {
  "use strict";

  /* ---- Бүйір мәзір (мобильді) ---- */
  var sidebar = document.getElementById("sidebar");
  var backdrop = document.getElementById("sidebar-backdrop");
  var toggle = document.getElementById("menu-toggle");
  function setMenu(open) {
    if (!sidebar) return;
    sidebar.classList.toggle("open", open);
    backdrop.hidden = !open;
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
  }
  if (toggle) toggle.addEventListener("click", function () { setMenu(!sidebar.classList.contains("open")); });
  if (backdrop) backdrop.addEventListener("click", function () { setMenu(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { setMenu(false); closeModal(); } });

  /* ---- Хабарламалар (toast) ---- */
  function dismiss(t) { t.classList.add("hide"); setTimeout(function () { t.remove(); }, 300); }
  document.querySelectorAll(".toast").forEach(function (t) {
    t.querySelector(".toast-close").addEventListener("click", function () { dismiss(t); });
    if (t.classList.contains("toast-success")) setTimeout(function () { dismiss(t); }, 6000);
  });
  window.ccToast = function (message, kind) {
    var box = document.getElementById("toasts");
    var t = document.createElement("div");
    t.className = "toast toast-" + (kind === "error" ? "error" : "success");
    var span = document.createElement("span");
    span.textContent = message;
    var close = document.createElement("button");
    close.type = "button"; close.className = "toast-close"; close.setAttribute("aria-label", "Жабу"); close.textContent = "×";
    close.addEventListener("click", function () { dismiss(t); });
    t.appendChild(span); t.appendChild(close); box.appendChild(t);
    setTimeout(function () { dismiss(t); }, 4000);
  };

  /* ---- Жоюды растау модалы ---- */
  var modal = document.getElementById("confirm-modal");
  var pendingForm = null;
  function closeModal() { if (modal) modal.hidden = true; pendingForm = null; }
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (form.dataset.confirmed === "1") return;
      e.preventDefault();
      pendingForm = form;
      document.getElementById("confirm-text").textContent = form.dataset.confirm;
      modal.hidden = false;
      modal.querySelector("[data-modal-confirm]").focus();
    });
  });
  if (modal) {
    modal.querySelector("[data-modal-cancel]").addEventListener("click", closeModal);
    modal.addEventListener("click", function (e) { if (e.target === modal) closeModal(); });
    modal.querySelector("[data-modal-confirm]").addEventListener("click", function () {
      if (!pendingForm) return;
      var f = pendingForm;
      f.dataset.confirmed = "1";
      this.classList.add("loading");
      this.textContent = "Жойылуда…";
      f.submit();
    });
  }

  /* ---- Сүзгілер: таңдау өзгергенде автоматты жіберу ---- */
  document.querySelectorAll("select[data-autosubmit]").forEach(function (s) {
    s.addEventListener("change", function () { s.form.submit(); });
  });

  /* ---- Жүктеу кезіндегі батырма күйі ---- */
  document.querySelectorAll("button[data-loading]").forEach(function (b) {
    b.form && b.form.addEventListener("submit", function () { b.classList.add("loading"); });
  });

  /* ---- Буферге көшіру ---- */
  document.querySelectorAll("[data-copy]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var value = btn.dataset.copy;
      var done = function () { window.ccToast("Көшірілді: " + value); };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(value).then(done, function () { window.ccToast("Көшіру мүмкін болмады", "error"); });
      } else {
        var ta = document.createElement("textarea");
        ta.value = value; document.body.appendChild(ta); ta.select();
        try { document.execCommand("copy"); done(); } catch (err) { window.ccToast("Көшіру мүмкін болмады", "error"); }
        ta.remove();
      }
    });
  });

  /* ---- Бүйір мәзірдегі жүйе күйі индикаторы ---- */
  var dot = document.getElementById("sidebar-health-dot");
  var label = document.getElementById("sidebar-health-text");
  function pollHealth() {
    fetch("/health", { cache: "no-store" })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); })
      .then(function (res) {
        dot.className = "dot " + (res.ok ? "dot-ok" : "dot-error");
        label.textContent = res.ok ? "Жүйе жұмыс істейді" : "Ақау: ДҚ немесе қойма";
      })
      .catch(function () { dot.className = "dot dot-error"; label.textContent = "Сервер жауап бермейді"; });
  }
  if (dot) { pollHealth(); setInterval(pollHealth, 30000); }

  /* ---- Drag-and-drop файл жүктеу ---- */
  var form = document.getElementById("upload-form");
  if (!form) return;
  var zone = document.getElementById("dropzone");
  var input = document.getElementById("file");
  var chip = document.getElementById("dz-file");
  var errBox = document.getElementById("dz-error");
  var maxBytes = parseInt(form.dataset.maxMb, 10) * 1024 * 1024;
  var allowed = form.dataset.allowed.split(",");

  function fmtSize(n) { return n < 1024 * 1024 ? (n / 1024).toFixed(1) + " КБ" : (n / 1024 / 1024).toFixed(2) + " МБ"; }
  function showError(msg) {
    errBox.hidden = !msg;
    errBox.querySelector("span").textContent = msg || "";
    zone.parentElement.classList.toggle("has-error", !!msg);
  }
  function validate(file) {
    if (!file) return "Файл таңдалмаған";
    var ext = (file.name.split(".").pop() || "").toLowerCase();
    if (file.name.indexOf(".") === -1 || allowed.indexOf(ext) === -1) return "«." + ext + "» форматына рұқсат жоқ. Тек PDF, DOCX, TXT.";
    if (file.size === 0) return "Файл бос (0 байт).";
    if (file.size > maxBytes) return "Файл өлшемі " + form.dataset.maxMb + " МБ-тан аспауы керек (" + fmtSize(file.size) + ").";
    return "";
  }
  function showFile() {
    var file = input.files[0];
    if (!file) { chip.classList.remove("show"); showError(""); return; }
    var ext = (file.name.split(".").pop() || "").toLowerCase();
    document.getElementById("dz-name").textContent = file.name;
    document.getElementById("dz-size").textContent = fmtSize(file.size);
    var extEl = document.getElementById("dz-ext");
    extEl.textContent = ext.toUpperCase();
    extEl.className = "ext ext-" + ext;
    chip.classList.add("show");
    showError(validate(file));
  }
  ["dragenter", "dragover"].forEach(function (ev) {
    zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.add("dragover"); });
  });
  ["dragleave", "dragend", "drop"].forEach(function (ev) {
    zone.addEventListener(ev, function () { zone.classList.remove("dragover"); });
  });
  zone.addEventListener("drop", function (e) {
    e.preventDefault();
    if (e.dataTransfer && e.dataTransfer.files.length) {
      input.files = e.dataTransfer.files;
      showFile();
    }
  });
  input.addEventListener("change", showFile);
  document.getElementById("dz-clear").addEventListener("click", function (e) {
    e.preventDefault(); e.stopPropagation();
    input.value = ""; showFile();
  });
  document.getElementById("reset-btn").addEventListener("click", function () {
    setTimeout(showFile, 0);
  });
  form.addEventListener("submit", function (e) {
    var msg = validate(input.files[0]);
    var missing = ["student_name", "group_name", "topic", "discipline"].filter(function (id) {
      return !document.getElementById(id).value.trim();
    });
    if (msg || missing.length) {
      e.preventDefault();
      if (msg) showError(msg);
      missing.forEach(function (id) { document.getElementById(id).parentElement.classList.add("has-error"); });
      window.ccToast(missing.length ? "Барлық міндетті өрістерді толтырыңыз." : msg, "error");
      return;
    }
    var btn = document.getElementById("submit-btn");
    btn.classList.add("loading");
    btn.querySelector("span").textContent = "Тексерілуде…";
  });
})();
