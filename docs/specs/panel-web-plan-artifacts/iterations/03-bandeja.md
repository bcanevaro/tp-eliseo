# Iteración 3 — Bandeja (lista, filtros, detalle y respuestas)

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** D-012, D-013.

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| VC-020..029 | `.venv/bin/pytest tests/web/test_bandeja.py -q` | PASS (VC-025 sin la celda `selected`: iteración 4) |
| VC-040..044 | `.venv/bin/pytest tests/web/test_detalle_bandeja.py -q` | PASS |
| VC-139 (HX-Trigger + toast tras redirección), VC-137 parcial | `.venv/bin/pytest tests/web/test_reglas.py -q` | PASS: 27 passed, 1 skipped |
| `servicio.Item.unidad_id` no rompe nada | `.venv/bin/pytest tests/test_panel_ejecucion.py -q` | PASS: 19 passed |
| tests/web | `.venv/bin/pytest tests/web -q` | PASS: 127 passed, 1 skipped (VC-125 c) |
| Humo manual | uvicorn :8765 con base descartable en el scratchpad, curl de `/` | PASS: 200, Server-Timing 45,7 ms, 0 `https://`; servidor detenido |
| Suite completa / capturas | — | NO CORRIDAS (el usuario pidió cortar para ahorrar uso) |

## Archivos

- **Agregados:** `eliseo/web/bandeja.py`; componentes `avatar`, `badge`, `detail_header`, `filter_tile`,
  `inbox_row`, `summary_band` (`.html` + `.css`); `partials/bandeja_{resumen,filas,lista,seleccion,detalle}.html`,
  `partials/detalle_{derivacion,caso,incompleto,vacio,sin_eleccion}.html`; `tests/web/test_bandeja.py`,
  `tests/web/test_detalle_bandeja.py`; este registro.
- **Cambiados:** `eliseo/panel/servicio.py` (`Item.unidad_id`, §7.4, regla 8), `rutas/inicio.py` (bandeja real),
  `pages/bandeja.{html,css}`, `alert`, `card`, `section_header`, `field.css`, `tokens.css`, `app.js`,
  `messages.po`, `tests/web/{conftest,test_reglas,test_ingreso}.py`, spec v0.6 (§7.3, BR-022, NFR-003),
  `iterations/02-edificio-activo.md` (SHA `3a9b7c4`), artefactos.
- **Borrados:** ninguno (`rutas/inicio.py` se conserva con el nombre de antes).

## Desvíos y diferencias con el canvas

- Sin commit (instrucción del usuario). Sin suite completa ni capturas (pedido del usuario).
- Saludo "Hola, <nombre>" en vez de "Buenas tardes" (evita depender de la zona horaria); bajada = nombre del
  edificio (sin "La más urgente: …", que inventaría un resumen). Corte: tarjeta con el título (iteración 4).
- Etiqueta del textarea con el estilo de `field` (el canvas la hace chica y gris). Sin avatar en la barra.
- Detalle: el badge usa el tipo de derivación ("Pide hablar con una persona", "El bot no entendió") para
  cubrir FR-040 "tipo".

## Problemas

- `responder_derivacion` valida el texto antes que la pertenencia: con texto vacío la ruta igual pide
  `servicio.derivacion` para dar 404 si es ajena (VC-010).

## For the next iteration

- `sel=<tipo>-<id>` (`caso`, `derivacion`); iteración 4 suma `unidad-<unidad_id>` en `bandeja.PATRON_SEL` y
  `_detalle` (`partials/detalle_unidad.html`). Resolución en `bandeja.armar`.
- Unidad de cada elemento: `Item.unidad_id`; prioridad para el corte: `bandeja.grupos_en_orden()`; variante de
  estado por grupo: `bandeja.ESTADOS` (mismos nombres que `badge`/`avatar`, para `unit_cell`).
- Llenar `#bandeja-corte` en `pages/bandeja.html` (hoy card flush + `section_header` panel). Para que la celda
  `selected` siga a la selección al elegir una fila, sumar el corte fuera de banda a `partials/bandeja_seleccion.html`.
- Ids HTMX: `#bandeja`, `#bandeja-resumen`, `#bandeja-filas` (innerHTML), `#bandeja-detalle`, `#bandeja-corte`.
- Fixture `bandeja_demo` (conftest): un elemento por grupo en R4520 (2°A urgencia, 4°B por aprobar, 6°A sin
  fuente, 3°A hablar, 1°B incompleto); helpers `bandeja_html` = (filas, fila_elegida, detalle).
- Catálogo: `.venv/bin/python -m eliseo.web.i18n`. Correr la suite completa (no se corrió en la iteración 3).
