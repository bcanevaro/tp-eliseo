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

  /* FR-041: el botón de envío del formulario ([data-envio]) queda deshabilitado mientras el campo
     marcado con data-habilita-envio está vacío. El servidor lo dibuja ya deshabilitado. */
  document.addEventListener("input", function (evento) {
    var campo = evento.target;
    if (!campo.hasAttribute || !campo.hasAttribute("data-habilita-envio") || !campo.form) {
      return;
    }
    var boton = campo.form.querySelector("[data-envio]");
    if (boton) {
      boton.disabled = !campo.value.trim();
    }
  });

  /* building_picker (FR-006): el botón abre y cierra la lista; Escape y un clic fuera la cierran.
     Elegir una opción envía el formulario (POST /edificio-activo) sin JS propio. */
  function selectores() {
    return document.querySelectorAll("[data-building-picker]");
  }

  function cerrarSelector(selector, devolverFoco) {
    var boton = selector.querySelector('[aria-haspopup="listbox"]');
    var menu = selector.querySelector("form");
    if (!boton || !menu || menu.hidden) {
      return;
    }
    menu.hidden = true;
    boton.setAttribute("aria-expanded", "false");
    if (devolverFoco) {
      boton.focus();
    }
  }

  function abrirSelector(selector) {
    var boton = selector.querySelector('[aria-haspopup="listbox"]');
    var menu = selector.querySelector("form");
    menu.hidden = false;
    boton.setAttribute("aria-expanded", "true");
    var elegida = menu.querySelector('[aria-selected="true"]') || menu.querySelector('[role="option"]');
    if (elegida) {
      elegida.focus();
    }
  }

  document.addEventListener("click", function (evento) {
    Array.prototype.forEach.call(selectores(), function (selector) {
      var boton = selector.querySelector('[aria-haspopup="listbox"]');
      if (boton && boton.contains(evento.target)) {
        if (boton.getAttribute("aria-expanded") === "true") {
          cerrarSelector(selector, false);
        } else {
          abrirSelector(selector);
        }
      } else if (!selector.contains(evento.target)) {
        cerrarSelector(selector, false);
      }
    });
  });

  document.addEventListener("keydown", function (evento) {
    if (evento.key !== "Escape") {
      return;
    }
    Array.prototype.forEach.call(selectores(), function (selector) {
      if (selector.contains(document.activeElement) || selector.querySelector("form:not([hidden])")) {
        cerrarSelector(selector, true);
      }
    });
  });
})();
