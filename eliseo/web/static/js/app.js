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
      if (!item.parentNode) {
        return;
      }
      item.classList.add("c-toast__item--saliendo");
      window.setTimeout(function () {
        if (item.parentNode) {
          item.parentNode.removeChild(item);
        }
      }, 200);
    }, Math.max(0, ms - 200));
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

  /* Decisión del caso (FR-056 a FR-058): alterna los paneles según el radio elegido en
     [data-decision-form] y deshabilita "Revisar y confirmar" en Rechazar mientras el motivo
     esté vacío. El servidor sigue validando con armar_decision (422). */
  function actualizarFormularioDecision(form) {
    var elegida = form.querySelector('input[name="accion"]:checked');
    var accion = elegida ? elegida.value : "APROBAR";
    Array.prototype.forEach.call(form.querySelectorAll("[data-decision-panel]"), function (panel) {
      panel.hidden = panel.getAttribute("data-decision-panel") !== accion;
    });
    var boton = form.querySelector("[data-decision-submit]");
    var motivo = form.querySelector("[data-motivo-rechazo]");
    if (boton) {
      boton.disabled = accion === "RECHAZAR" && (!motivo || !motivo.value.trim());
    }
  }

  document.addEventListener("change", function (evento) {
    var form = evento.target.closest && evento.target.closest("[data-decision-form]");
    if (form && evento.target.name === "accion") {
      actualizarFormularioDecision(form);
    }
  });

  document.addEventListener("input", function (evento) {
    var form = evento.target.closest && evento.target.closest("[data-decision-form]");
    if (form && evento.target.hasAttribute("data-motivo-rechazo")) {
      actualizarFormularioDecision(form);
    }
  });

  /* confirm_dialog (FR-059 a FR-063, BR-040, NFR-005): abre <dialog> con showModal(), atrapa
     el foco con Tab/Shift+Tab, cierra con Escape, botón Cancelar o clic en el fondo, y devuelve
     el foco al elemento que disparó la apertura. */
  var ultimoDisparador = null;
  var FOCABLES = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

  function focablesEn(contenedor) {
    return Array.prototype.filter.call(contenedor.querySelectorAll(FOCABLES), function (el) {
      return !el.hidden && el.offsetParent !== null;
    });
  }

  function enviandoDialogo(dialogo) {
    return !!dialogo.querySelector(".c-button:disabled[hx-disabled-elt]");
  }

  function abrirDialogo(dialogo) {
    if (!dialogo || typeof dialogo.showModal !== "function") {
      return;
    }
    if (dialogo.open) {
      if (dialogo.matches(":modal")) {
        return;
      }
      dialogo.removeAttribute("open");
    }
    dialogo.showModal();
    var lista = focablesEn(dialogo);
    if (lista.length) {
      lista[lista.length - 1].focus();
    }
  }

  function cerrarDialogo(dialogo) {
    if (!dialogo || !dialogo.open || enviandoDialogo(dialogo)) {
      return;
    }
    dialogo.close();
  }

  function activarDialogos(raiz) {
    var scope = raiz || document;
    var lista = scope.matches && scope.matches("[data-confirm-dialog]")
      ? [scope]
      : scope.querySelectorAll("[data-confirm-dialog]");
    Array.prototype.forEach.call(lista, function (dialogo) {
      if (dialogo.getAttribute("data-confirm-dialog") === "auto") {
        abrirDialogo(dialogo);
      }
    });
  }

  document.addEventListener("htmx:beforeRequest", function (evento) {
    var activo = document.activeElement;
    if (activo && (!activo.closest || !activo.closest("dialog"))) {
      ultimoDisparador = activo;
    }
  });

  document.addEventListener("htmx:afterSwap", function (evento) {
    activarDialogos(evento.detail && evento.detail.target ? evento.detail.target : document);
    Array.prototype.forEach.call(document.querySelectorAll("[data-decision-form]"), actualizarFormularioDecision);
  });

  document.addEventListener("DOMContentLoaded", function () {
    activarDialogos(document);
    Array.prototype.forEach.call(document.querySelectorAll("[data-decision-form]"), actualizarFormularioDecision);
  });

  document.addEventListener("click", function (evento) {
    var abridor = evento.target.closest && evento.target.closest("[data-abre-dialogo]");
    if (abridor) {
      ultimoDisparador = abridor;
      abrirDialogo(document.getElementById(abridor.getAttribute("data-abre-dialogo")));
      return;
    }
    var cerrador = evento.target.closest && evento.target.closest("[data-dialog-cerrar]");
    if (cerrador) {
      cerrarDialogo(cerrador.closest("dialog"));
      return;
    }
    if (evento.target && evento.target.tagName === "DIALOG" && evento.target.hasAttribute("data-confirm-dialog")) {
      cerrarDialogo(evento.target);
    }
  });

  document.addEventListener("cancel", function (evento) {
    var dialogo = evento.target;
    if (dialogo && dialogo.tagName === "DIALOG" && enviandoDialogo(dialogo)) {
      evento.preventDefault();
    }
  }, true);

  document.addEventListener("close", function (evento) {
    var dialogo = evento.target;
    if (dialogo && dialogo.tagName === "DIALOG" && dialogo.hasAttribute("data-confirm-dialog")) {
      if (ultimoDisparador && document.contains(ultimoDisparador) && typeof ultimoDisparador.focus === "function") {
        ultimoDisparador.focus();
      }
    }
  }, true);

  document.addEventListener("keydown", function (evento) {
    if (evento.key !== "Tab") {
      return;
    }
    var dialogo = document.querySelector("dialog[open][data-confirm-dialog]");
    if (!dialogo) {
      return;
    }
    var lista = focablesEn(dialogo);
    if (!lista.length) {
      return;
    }
    var primero = lista[0];
    var ultimo = lista[lista.length - 1];
    if (evento.shiftKey && (document.activeElement === primero || !dialogo.contains(document.activeElement))) {
      evento.preventDefault();
      ultimo.focus();
    } else if (!evento.shiftKey && (document.activeElement === ultimo || !dialogo.contains(document.activeElement))) {
      evento.preventDefault();
      primero.focus();
    }
  });

  /* Tabla editable de unidades y total de coeficientes en vivo (FR-080, FR-081):
     clona filas desde <template data-tabla-plantilla>, quita filas con [data-tabla-quitar]
     y recalcula [data-coef-total] y [data-coef-barra] dentro de [data-unidades-scope]. */
  function recalcularCoeficientes(scope) {
    if (!scope) {
      return;
    }
    var inputs = scope.querySelectorAll("[data-coef-input]");
    var suma = 0;
    var pesos = [];
    Array.prototype.forEach.call(inputs, function (inp) {
      var texto = (inp.value || "").trim().replace(",", ".");
      var num = parseFloat(texto);
      if (!isNaN(num) && num > 0) {
        suma += num;
        pesos.push(num * 100);
      }
    });
    var totalEl = scope.querySelector("[data-coef-total]");
    if (totalEl) {
      totalEl.textContent = suma.toFixed(4).replace(".", ",");
      var ok = Math.abs(suma - 1) <= 0.0001;
      totalEl.classList.toggle("c-coefficient-bar__total--error", !ok);
    }
    var barra = scope.querySelector("[data-coef-barra]");
    if (barra) {
      barra.innerHTML = "";
      pesos.forEach(function (peso) {
        var seg = document.createElement("span");
        seg.className = "c-coefficient-bar__segmento";
        seg.style.flex = String(Math.round(peso * 10000) / 10000);
        seg.setAttribute("data-peso", String(Math.round(peso * 10000) / 10000));
        barra.appendChild(seg);
      });
    }
  }

  document.addEventListener("input", function (evento) {
    if (evento.target && evento.target.hasAttribute && evento.target.hasAttribute("data-coef-input")) {
      recalcularCoeficientes(evento.target.closest("[data-unidades-scope]"));
    }
  });

  document.addEventListener("click", function (evento) {
    var btnAgregar = evento.target.closest && evento.target.closest("[data-tabla-agregar]");
    if (btnAgregar) {
      var idTabla = btnAgregar.getAttribute("data-tabla-agregar");
      var tabla = idTabla ? document.getElementById(idTabla) : btnAgregar.closest("[data-unidades-scope]");
      if (!tabla) {
        return;
      }
      var tpl = tabla.querySelector("template[data-tabla-plantilla]");
      var cuerpo = tabla.querySelector("[data-tabla-cuerpo]");
      if (!tpl || !cuerpo) {
        return;
      }
      var frag = tpl.content.cloneNode(true);
      var primera = frag.querySelector("input");
      cuerpo.appendChild(frag);
      if (primera) {
        primera.focus();
      }
      recalcularCoeficientes(tabla.closest("[data-unidades-scope]"));
      return;
    }

    var btnQuitar = evento.target.closest && evento.target.closest("[data-tabla-quitar]");
    if (btnQuitar) {
      var scope = btnQuitar.closest("[data-unidades-scope]");
      var fila = btnQuitar.closest("tr");
      if (fila && fila.parentNode) {
        fila.parentNode.removeChild(fila);
      }
      recalcularCoeficientes(scope);
    }
  });

  /* Documentos (FR-100): al cambiar el tipo (Reglamento/Acta/Otro), actualiza el enlace de descarga de
     plantilla usando las URLs y textos que dibujó el servidor en atributos data-*. */
  document.addEventListener("change", function (evento) {
    var form = evento.target.closest && evento.target.closest("[data-doc-subida-form]");
    if (!form || evento.target.name !== "tipo") {
      return;
    }
    var bloque = form.closest("#documentos-subida");
    var enlace = bloque && bloque.querySelector("[data-plantilla-enlace]");
    if (!enlace) {
      return;
    }
    var clave = evento.target.value.toLowerCase();
    var href = enlace.getAttribute("data-href-" + clave);
    var texto = enlace.getAttribute("data-texto-" + clave);
    if (href) {
      enlace.setAttribute("href", href);
    }
    if (texto) {
      var span = enlace.querySelector(".c-button__texto");
      if (span) {
        span.textContent = texto;
      }
    }
  });

  /* Chat de un pedido de hablar con la administración: la lista de mensajes ([data-al-final]) muestra
     siempre lo último, al cargar y cada vez que llega un mensaje nuevo (el sondeo devuelve 204 si no
     hay nada nuevo, así que no mueve el scroll mientras se lee lo anterior). */
  function bajarAlFinal(scope) {
    var listas = scope.matches && scope.matches("[data-al-final]") ? [scope]
      : (scope.querySelectorAll ? scope.querySelectorAll("[data-al-final]") : []);
    Array.prototype.forEach.call(listas, function (lista) { lista.scrollTop = lista.scrollHeight; });
  }
  document.addEventListener("htmx:afterSwap", function (evento) {
    bajarAlFinal(document);
  });
  document.addEventListener("DOMContentLoaded", function () { bajarAlFinal(document); });

  /* "Mejorar con IA" en un mensaje a un vecino (partials/mejorar_ia.html): la respuesta trae la
     sugerencia en un <template data-texto-ia> y la pasamos al campo; "Volver a mi versión"
     ([data-restaurar-ia]) devuelve lo que había escrito la administración. El evento input deja
     habilitado o no el botón de enviar, como si lo hubiera escrito a mano. */
  function ponerEnCampo(campo, texto) {
    campo.value = texto;
    campo.dispatchEvent(new Event("input", { bubbles: true }));
  }
  document.addEventListener("htmx:afterSwap", function (evento) {
    var zona = evento.detail.target;  // el evento sale del botón; la zona es el destino del swap
    var sugerencia = zona.querySelector && zona.querySelector("template[data-texto-ia]");
    if (!sugerencia) return;
    var campo = document.getElementById(zona.getAttribute("data-campo"));
    if (campo) {
      ponerEnCampo(campo, sugerencia.content.textContent);
      campo.focus();
    }
    sugerencia.remove();
  });
  document.addEventListener("click", function (evento) {
    var boton = evento.target.closest && evento.target.closest("[data-restaurar-ia]");
    if (!boton) return;
    var id = boton.getAttribute("data-restaurar-ia");
    var campo = document.getElementById(id);
    var original = document.getElementById(id + "-ia-original");
    if (campo && original) ponerEnCampo(campo, original.value);
    var zona = document.getElementById(id + "-ia");
    if (zona) zona.innerHTML = "";
    if (campo) campo.focus();
  });
})();
