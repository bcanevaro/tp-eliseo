# Iteración 4 — Corte del edificio en la bandeja

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** D-014 en `DECISIONS.md`.

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| VC-030..037 (+ VC-025 celda selected) | `.venv/bin/pytest tests/web/test_corte.py -q` | PASS: 9 passed |
| Capa web + reglas | `.venv/bin/pytest tests/web -q` | PASS: 136 passed, 1 skipped (VC-125 c) |
| Suite completa | `.venv/bin/pytest -q` | PASS: 431 passed, 2 skipped, 4 deselected |
| Artefactos | revisión | PASS: `CONTEXT.md`, `DECISIONS.md`, este registro; `Known gaps` anota VC-038 para la iteración 12 |

## Archivos

- **Agregados:** componentes `unit_cell`, `legend` (`.html` + `.css`); `templates/partials/bandeja_corte.html`,
  `templates/partials/detalle_unidad.html`; `tests/web/test_corte.py`; este registro.
- **Cambiados:** `eliseo/web/corte.py` (`etiqueta_piso`, `leyenda`, `grilla_bandeja`), `eliseo/web/bandeja.py`
  (`PATRON_SEL_UNIDAD`, `clave_unidad`, `Vista.unidad_elegida`), `eliseo/web/rutas/inicio.py` (corte,
  leyenda, bajada de unidades, detalle de unidad), `components/building_elevation.{html,css}` (rama
  `completa`), `pages/bandeja.{html,css}`, `partials/bandeja_{seleccion,lista}.html` (`#bandeja-corte`
  OOB), `static/css/tokens.css`, `locales/es_AR/LC_MESSAGES/messages.po`, `docs/specs/panel-web.md` v0.7
  (§7.3 y Changelog), `iterations/03-bandeja.md` (SHA `809d08f`), `CONTEXT.md`, `DECISIONS.md`.
- **Borrados:** ninguno. Nada fuera de `eliseo/web/`, `tests/web/` y `docs/`.

## Desvíos del plan y diferencias con el canvas

- Sin commit ni cambio de rama (instrucción del usuario).
- **PB sin piso 0:** el canvas muestra "Hall y portería", pero FR-031/VC-031 exigen franja neutra con la
  etiqueta "PB" y sin texto adicional; se siguió la spec (D-014).
- **Detalle de unidad sin elementos:** el texto principal es exactamente "Nada pendiente en esta unidad"
  (FR-035/VC-035; el canvas dice "No hay nada pendiente de esta unidad en la bandeja."), y `detail_header`
  usa el estado `ok` para avatar y badge (en el canvas el avatar es neutral y el badge es `ok`).
- **Tokens nuevos (D-014):** `--color-cell-border`, `--color-elevation-roof`, `--color-elevation-pb`,
  `--radius-swatch`, `--radius-roof`, `--radius-cell`, `--shadow-cell-selected`.

## Problemas encontrados

- En `test_vc033`, la fixture `edificios_extra` deja como edificio activo por defecto a Acoyte 455 (primero
  por nombre) y no a Rivadavia 4520; el test ahora verifica Acoyte 455 primero y luego activa Rivadavia.

## For the next iteration

- **Reuso del corte para FR-055 (tarjeta Ubicación del caso):** `eliseo.web.corte.grilla(unidades)` sigue
  recibiendo una `list[dict]` con la forma de `padron.unidades(sesion, consorcio_id)` y devuelve
  `{"deptos": [...], "filas": [{"piso": int, "celdas": [unidad | None]}]}`. Para la columna de una unidad
  (hasta 2 pisos arriba y 1 abajo), filtrar `unidades` al mismo `depto` y `piso_caso - 1 <= piso <= piso_caso + 2`
  y pasar el resultado a `corte.grilla(...)` con `building_elevation(grilla, variante="compact")`.
- **Formato de `sel` para unidad sin elementos:** `sel=unidad-<unidad_id>` (`bandeja.clave_unidad(uid)`,
  `bandeja.PATRON_SEL_UNIDAD`), validado contra las unidades del edificio activo en `bandeja.armar`.
- **Catálogo de textos:** correr `.venv/bin/python -m eliseo.web.i18n` después de agregar textos nuevos.
