(function () {
  "use strict";
  var toasts = document.getElementById("toasts");

  function toast(text, isError) {
    if (!toasts) return;
    var el = document.createElement("div");
    el.className = "toast" + (isError ? " toast-error" : " toast-success");
    el.textContent = text;
    toasts.appendChild(el);
    setTimeout(function () { el.classList.add("leaving"); }, 2600);
    setTimeout(function () { el.remove(); }, 3100);
  }

  // Mensajes del servidor: se ocultan solos.
  Array.prototype.forEach.call(document.querySelectorAll(".toast"), function (el) {
    setTimeout(function () { el.classList.add("leaving"); }, 3500);
    setTimeout(function () { el.remove(); }, 4000);
  });

  document.addEventListener("submit", function (event) {
    var form = event.target.closest("form[data-ajax]");
    if (!form || !window.fetch) return;
    event.preventDefault();
    if (form.classList.contains("is-loading")) return;
    var data = new FormData(form);
    var submitter = event.submitter;
    if (submitter && submitter.name) data.append(submitter.name, submitter.value);
    form.classList.add("is-loading");
    if (submitter) submitter.classList.add("is-pressed");

    fetch(form.action, {
      method: "POST",
      body: data,
      credentials: "same-origin",
      headers: { "X-Requested-With": "fetch", "Accept": "application/json" }
    }).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.json();
    }).then(function (payload) {
      Object.keys(payload.replace || {}).forEach(function (selector) {
        var target = document.querySelector(selector);
        if (!target) return;
        var tpl = document.createElement("template");
        tpl.innerHTML = payload.replace[selector].trim();
        var fresh = tpl.content.firstElementChild;
        if (fresh) {
          fresh.classList.add("flash");
          target.replaceWith(fresh);
        }
      });
      if (payload.toast) toast(payload.toast, false);
    }).catch(function () {
      form.classList.remove("is-loading");
      toast("No se pudo guardar. Revisa tu conexión e intenta de nuevo.", true);
    });
  });
})();
