(function () {
  "use strict";
  var toasts = document.getElementById("toasts");

  function toast(text, kind, ms) {
    if (!toasts) return;
    var el = document.createElement("div");
    el.className = "toast toast-" + (kind || "success");
    el.textContent = text;
    toasts.appendChild(el);
    var life = ms || 2800;
    setTimeout(function () { el.classList.add("leaving"); }, life);
    setTimeout(function () { el.remove(); }, life + 500);
  }

  Array.prototype.forEach.call(document.querySelectorAll(".toast"), function (el) {
    setTimeout(function () { el.classList.add("leaving"); }, 3800);
    setTimeout(function () { el.remove(); }, 4300);
  });

  // Tema claro / oscuro
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-theme-toggle]");
    if (!btn) return;
    var root = document.documentElement;
    var next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    try { localStorage.setItem("rg-theme", next); } catch (err) {}
  });

  function snapshotBars() {
    var map = {};
    Array.prototype.forEach.call(document.querySelectorAll("[data-attr] [data-attr-bar]"), function (bar) {
      var key = bar.closest("[data-attr]").getAttribute("data-attr");
      map[key] = bar.style.width;
    });
    return map;
  }

  function animateBars(old) {
    Array.prototype.forEach.call(document.querySelectorAll("[data-attr] [data-attr-bar]"), function (bar) {
      var key = bar.closest("[data-attr]").getAttribute("data-attr");
      if (!old[key] || old[key] === bar.style.width) return;
      var target = bar.style.width;
      bar.style.transition = "none";
      bar.style.width = old[key];
      void bar.offsetWidth;
      bar.style.transition = "";
      requestAnimationFrame(function () { bar.style.width = target; });
    });
  }

  function bump(changes) {
    (changes || []).forEach(function (c) {
      var cls = c.diff > 0 ? "bump-up" : "bump-down";
      Array.prototype.forEach.call(document.querySelectorAll('[data-attr="' + c.attr + '"]'), function (el) {
        el.classList.remove("bump-up", "bump-down");
        void el.offsetWidth;
        el.classList.add(cls);
        setTimeout(function () { el.classList.remove(cls); }, 1200);
      });
    });
  }

  document.addEventListener("submit", function (event) {
    var form = event.target.closest("form[data-ajax]");
    if (!form || !window.fetch) return;
    event.preventDefault();
    if (form.classList.contains("is-loading")) return;
    var data = new FormData(form);
    var submitter = event.submitter;
    if (submitter && submitter.name) data.append(submitter.name, submitter.value);
    form.classList.add("is-loading");
    var oldBars = snapshotBars();

    fetch(form.action, {
      method: "POST",
      body: data,
      credentials: "same-origin",
      headers: { "X-Requested-With": "fetch", "Accept": "application/json" }
    }).then(function (res) {
      return res.json().then(function (payload) { return { ok: res.ok, payload: payload }; },
                            function () { return { ok: res.ok, payload: {} }; });
    }).then(function (r) {
      if (!r.ok) throw new Error(r.payload.error || "No se pudo guardar.");
      var payload = r.payload;
      Object.keys(payload.replace || {}).forEach(function (selector) {
        var target = document.querySelector(selector);
        if (!target) return;
        var tpl = document.createElement("template");
        tpl.innerHTML = payload.replace[selector].trim();
        var fresh = tpl.content.firstElementChild;
        if (fresh) {
          if (selector.indexOf("#habit-") === 0) fresh.classList.add("flash");
          target.replaceWith(fresh);
        }
      });
      animateBars(oldBars);
      bump(payload.changes);
      if (payload.toast) toast(payload.toast, "success");
      (payload.changes || []).slice(0, 4).forEach(function (c, i) {
        setTimeout(function () { toast(c.text, c.diff > 0 ? "gain" : "loss", 2400); }, 250 + i * 180);
      });
    }).catch(function (err) {
      form.classList.remove("is-loading");
      toast(err && err.message ? err.message : "No se pudo guardar. Revisa tu conexión.", "error", 3500);
    });
  });

  // Vista previa del jugador
  var pform = document.querySelector("[data-player-form]");
  var stage = document.querySelector("[data-kit-preview]");
  if (pform && stage) {
    var kit = stage.querySelector(".kit");
    var nameEl = stage.querySelector("[data-kit-name]");
    var numEl = stage.querySelector("[data-kit-number]");
    var posEl = stage.querySelector("[data-prev-pos]");
    var flagEl = stage.querySelector("[data-prev-flag]");
    function flagOf(code) {
      if (!code || code.length !== 2) return "";
      return String.fromCodePoint(0x1F1E6 + code.charCodeAt(0) - 65, 0x1F1E6 + code.charCodeAt(1) - 65);
    }
    function update() {
      var fd = new FormData(pform);
      var name = (fd.get("name") || "").toString().toUpperCase();
      nameEl.textContent = name.length > 14 ? name.slice(0, 13) + "…" : name;
      numEl.textContent = fd.get("number") || "";
      if (fd.get("kit_primary")) stage.style.setProperty("--kp", fd.get("kit_primary"));
      if (fd.get("kit_secondary")) stage.style.setProperty("--ks", fd.get("kit_secondary"));
      if (fd.get("kit_style")) kit.setAttribute("data-style", fd.get("kit_style"));
      if (posEl && fd.get("position")) posEl.textContent = fd.get("position");
      if (flagEl) flagEl.textContent = flagOf((fd.get("country") || "").toString());
    }
    pform.addEventListener("input", update);
    pform.addEventListener("change", update);
    update();
  }
})();
