# Iteración 6 — Decisión del caso con confirmación

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** D-015 y D-016 en `DECISIONS.md`.

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| VC-056..063, VC-117, VC-118 (vista previa) | `.venv/bin/pytest tests/web/test_decision.py -q` | PASS: 10 passed |
| VC-136 (decisión) y VC-138 (confirmar) + reglas | `.venv/bin/pytest tests/web/test_reglas.py -q` | PASS: 29 passed, 1 skipped (VC-125 c) |
| Capa web completa | `.venv/bin/pytest tests/web -q` | PASS: 158 passed, 1 skipped |
| Regresión panel/ejecución | `.venv/bin/pytest tests/test_panel_ejecucion.py -q` | PASS: 19 passed |
| Artefactos | revisión | PASS: `CONTEXT.md`, `DECISIONS.md` (D-015, D-016), este registro, SHA `c864af5` en `05-caso.md` |

## Archivos

- **Agregados:** componentes `segmented` y `confirm_dialog` (`.html` + `.css`);
  `templates/partials/caso_decision.html`, `templates/partials/caso_confirmacion.html`,
  `templates/partials/caso_decision_resultado.html`; `tests/web/test_decision.py`; este registro.
- **Cambiados:** `eliseo/web/rutas/casos.py` (`POST /casos/{id}/vista-previa`, `POST /casos/{id}/decision`),
  `templates/pages/caso.html` (`#caso-encabezado`, include `caso_decision.html`, `#caso-confirmacion`),
  `static/css/pages/caso.css` (disposición de formulario y paneles), `static/js/app.js` (alternancia de
  paneles de decisión, apertura modal/trampa de foco/cierre/retorno de foco de `confirm_dialog`),
  `static/css/tokens.css`, `docs/specs/panel-web.md` v0.8 (§7.3 y Changelog),
  `locales/es_AR/LC_MESSAGES/messages.po`, `tests/web/test_caso.py` (reemplazo del test del placeholder),
  `tests/web/test_reglas.py` (VC-136 y VC-138), `iterations/05-caso.md` (SHA `c864af5`), `CONTEXT.md`,
  `DECISIONS.md`.
- **Borrados:** ninguno. Nada fuera de `eliseo/web/`, `tests/web/` y `docs/`.

## Desvíos del plan y diferencias con el canvas

- Sin commit ni cambio de rama (instrucción del usuario).
- **Tokens nuevos (D-016):** `--color-backdrop` y `--shadow-dialog` en `tokens.css` y §7.3 (spec v0.8).
- **Cuerpo del diálogo compuesto con componentes:** en lugar de HTML ad hoc del canvas, la vista previa
  compone `message_box`, `alert` y `status_header` dentro de `confirm_dialog` (BR-013/014).
- **Nombres de textareas en el formulario:** `mensaje_modificar` y `mensaje_rechazar` (D-015) para evitar
  que el textarea oculto precargado de Modificar se envíe al rechazar sin respuesta.

## Problemas encontrados

- En `rutas/casos.py`, desempaquetar `estado_texto, _ = _estado_caso(...)` sombreó la función `_()` de
  i18n en `decidir`; renombrado a `_variante`.
- En `components/confirm_dialog.html`, el literal `"closest form"` disparó el chequeo heurístico de texto
  sin traducir (VC-133); se reemplazó por el selector específico `"closest .c-confirm-dialog__form"`.

## For the next iteration

- **Macro `confirm_dialog` (`components/confirm_dialog.html`):**
  ```jinja
  confirm_dialog(id, titulo, accion, csrf, cuerpo=None, texto_confirmar=None, texto_cancelar=None,
                 metodo="post", campos_ocultos=[], destructivo=False, con_spinner=False,
                 abierto=False, hx_target=None, hx_swap=None, confirm_attrs={}, attrs={})
  ```
  - Admite texto simple (`cuerpo`) y/o contenido rico por `{% call confirm_dialog(...) %}...{% endcall %}`.
  - `campos_ocultos`: lista de `(nombre, valor)` que viajan junto con `csrf_token` en el POST.
  - `destructivo=True`: pinta el botón de confirmar con variante `destructive` (BR-041, para bajas en 7–9).
  - `con_spinner=True`: agrega `spinner`, `hx-disabled-elt="this"` y `hx-indicator="find .c-spinner"`.
  - **Cómo abrirlo con HTMX:** un botón o form con `hx-get`/`hx-post` apunta a un contenedor (p. ej.
    `#caso-confirmacion`) y el servidor devuelve el `confirm_dialog` (por defecto lleva
    `data-confirm-dialog="auto"`). En `htmx:afterSwap`, `app.js` llama a `showModal()`, atrapa Tab/Shift+Tab,
    cierra con Escape/Cancelar/clic en el fondo y devuelve el foco al disparador.
  - **Cómo abrirlo sin pedirle al servidor (bajas simples en 7–9):** dibujar el `confirm_dialog` en la página
    con `attrs={"data-confirm-dialog": "manual"}` y un `button(..., attrs={"data-abre-dialogo": "<id>"})`.
- **Macro `segmented` (`components/segmented.html`, reusado en iteración 9 para tipo de documento):**
  `segmented(nombre, opciones, seleccionada=None, etiqueta=None, id_prefijo=None, attrs={})`, donde
  `opciones` es `[(valor, texto), ...]` con textos ya traducidos.
- **Catálogo de textos:** correr `.venv/bin/python -m eliseo.web.i18n` después de agregar textos nuevos.
