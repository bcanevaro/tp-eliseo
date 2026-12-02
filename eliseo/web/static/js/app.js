/* Panel Eliseo: solo lo que HTMX no hace (spec panel-web §7.1). Sin textos propios: los textos
   llegan del servidor (encabezados o atributos data-*). */
(function () {
  "use strict";

  /* FR-118: las respuestas 422 traen el formulario con sus errores y se dibujan como las 2xx.
     El resto de 4xx/5xx no reemplaza contenido (FR-116). */
  htmx.config.responseHandling = [
    { code: "204", swap: false },
    { code: "[23]..", swap: true },
    { code: "422", swap: true, error: false },
    { code: "[45]..", swap: false, error: true },
    { code: "...", swap: false }
  ];

  /* BR-004: el token CSRF de la sesión viaja en cada pedido de HTMX. */
  document.addEventListener("htmx:configRequest", function (evento) {
    var meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && meta.content) {
      evento.detail.headers["X-CSRF-Token"] = meta.content;
    }
  });

  /* BR-043: toasts. El servidor manda HX-Trigger: {"toast": {"mensaje": "..."}} o dibuja el aviso
     pendiente dentro de la región (#toasts); cada uno se va solo a los data-toast-ms. */
  function region() {
    return document.getElementById("toasts");
  }

  function programarSalida(item) {
    var r = region();
    var ms = r ? parseInt(r.getAttribute("data-toast-ms"), 10) || 6000 : 6000;
    window.setTimeout(function () {
      if (item.parentNode) {
        item.parentNode.removeChild(item);
      }
    }, ms);
  }

  function mostrarToast(mensaje) {
    var r = region();
    if (!r || !mensaje) {
      return;
    }
    var item = document.createElement("p");
    item.className = "c-toast__item";
    item.textContent = mensaje;
    r.appendChild(item);
    programarSalida(item);
  }

  document.addEventListener("toast", function (evento) {
    mostrarToast(evento.detail && evento.detail.mensaje);
  });

  document.addEventListener("DOMContentLoaded", function () {
    var r = region();
    if (r) {
      Array.prototype.forEach.call(r.querySelectorAll(".c-toast__item"), programarSalida);
    }
  });
})();
