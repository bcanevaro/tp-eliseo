# Iteración 5 — Página del caso (lectura)

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** Ninguna (se siguieron las reglas existentes; no hicieron falta tokens nuevos).

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| VC-050..055, VC-064 (+ VC-010/011, BR-003) | `.venv/bin/pytest tests/web/test_caso.py -q` | PASS: 10 passed |
| Capa web + reglas | `.venv/bin/pytest tests/web -q` | PASS: 146 passed, 1 skipped (VC-125 c) |
| Artefactos | revisión | PASS: `CONTEXT.md`, este registro, SHA `324ea4c` en `04-corte.md`; `Known gaps` anota el placeholder de decisión para la iteración 6 |

## Archivos

- **Agregados:** `eliseo/web/rutas/casos.py`; componentes `breadcrumbs`, `case_header`, `citation`,
  `hypothesis_card`, `message_box`, `photo_strip` (`.html` + `.css`); `templates/pages/caso.html`,
  `static/css/pages/caso.css`; `tests/web/test_caso.py`; este registro.
- **Cambiados:** `eliseo/web/app.py` (registra router `casos`), `eliseo/web/corte.py` (`grilla_columna`),
  `templates/components/building_elevation.html` y `static/css/components/building_elevation.css` (rama
  `compact` con `con_etiquetas` para la columna de FR-055), `templates/components/unit_cell.html` y
  `static/css/components/unit_cell.css` (celda estática `<div>` cuando `href=None`),
  `locales/es_AR/LC_MESSAGES/messages.po`, `tests/web/conftest.py` (fixture `caso_esperando_decision`),
  `iterations/04-corte.md` (SHA `324ea4c`), `CONTEXT.md`.
- **Borrados:** ninguno. Nada fuera de `eliseo/web/`, `tests/web/` y `docs/`.

## Desvíos del plan y diferencias con el canvas

- Sin commit ni cambio de rama (instrucción del usuario).
- **Cita `ref` sin violeta:** el canvas pinta el código de cita (`REG-16`) en `#5b21d6` (`--color-brand-strong`),
  pero BR-022 / VC-131 prohíben `--color-brand*` en `citation.css`; se usa `--color-text` en monospace
  semibold (y `--color-danger-text` en citas rechazadas).
- **Tarjeta Ubicación sin SVG ad hoc:** el canvas dibuja un bloque isométrico SVG; por BR-015 (sin `<svg>`
  fuera de `icon.html`) y el plan (reusar `building_elevation` variante `compact` + `corte.grilla`), se
  dibuja la columna con `building_elevation(..., variante="compact")` + `unit_cell` estática (`selected` y
  `arriba`).
- **Componentes de soporte extra (§7.2 los permite):** `case_header`, `message_box` y `photo_strip` para
  cumplir BR-014 (sin tipografía/colores/bordes en `pages/caso.css`).

## Problemas encontrados

- Ninguno bloqueante. Todos los chequeos de `test_reglas.py` y `test_caso.py` pasaron en el primer intento.

## For the next iteration

- **Estructura de `pages/caso.html`:** encabezado (`case_header`), columna izquierda (`.p-caso__principal`:
  reclamo + dictamen) y columna derecha sticky (`.p-caso__lateral`: tarjeta Ubicación + contenedor
  `<div id="caso-decision" class="p-caso__decision">`).
- **Contenedor a reemplazar en iteración 6:** `#caso-decision`. Hoy, cuando `esperando`
  (`det.esperando_decision and det.caso.estado is EstadoCaso.PENDIENTE_APROBACION`) es True, dibuja una
  `card` con `section_header(_("Tu decisión"), ...)` y `alert(_("Decisión: en la iteración 6"), tipo="info")`;
  si no espera decisión, dibuja el registro de FR-064 (`decisiones_vista`, `pedidos_vista`, `det.precedente`).
  Conviene extraer `#caso-decision` a un parcial (p. ej. `partials/caso_decision.html`) para devolverlo por
  HTMX tras `POST /casos/{id}/decision`.
- **Rutas:** sumar `POST /casos/{caso_id}/vista-previa` y `POST /casos/{caso_id}/decision` en
  `eliseo/web/rutas/casos.py`. El componente `message_box` ya está listo para reutilizar en la vista previa.
- **Fixture reutilizable:** `caso_esperando_decision` en `tests/web/conftest.py` (limpia caches de `runtime`,
  simula el reclamo completo de Sofía Lagos en 4°B sin LLM y devuelve el `caso_id` pausado en el nodo `panel`
  con `esperando_decision=True` y `PENDIENTE_APROBACION`).
- **Catálogo de textos:** correr `.venv/bin/python -m eliseo.web.i18n` después de agregar textos nuevos.
