# Iteración 7 — Historial de casos, ficha y alta de edificio

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** Ninguna (no hicieron falta tokens nuevos ni cambios de arquitectura).

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| VC-070, VC-071 (historial) | `.venv/bin/pytest tests/web/test_casos.py -q` | PASS: 3 passed |
| VC-077..084, VC-118 (ficha y alta; VC-080 servidor) | `.venv/bin/pytest tests/web/test_edificio.py -q` | PASS: 10 passed |
| VC-136, VC-137, VC-139 + reglas | `.venv/bin/pytest tests/web/test_reglas.py -q` | PASS: 31 passed, 1 skipped (VC-125 c) |
| Capa web completa | `.venv/bin/pytest tests/web -q` | PASS: 173 passed, 1 skipped |
| Regresión padrón | `.venv/bin/pytest tests/test_padron.py -q` | PASS: 23 passed |
| Artefactos | revisión | PASS: `CONTEXT.md`, este registro, SHA `f78f3ed` en `06-decision.md` |

## Archivos

- **Agregados:** `eliseo/web/formularios.py`; componentes `data_table`, `coefficient_bar`,
  `danger_disclosure` (`.html` + `.css`); `templates/pages/casos.html`, `static/css/pages/casos.css`,
  `templates/pages/edificio_nuevo.html`, `static/css/pages/edificio_nuevo.css`;
  `templates/partials/edificio_{datos,unidades,reparto,unidades_resultado,nuevo_form}.html`;
  `tests/web/test_casos.py`, `tests/web/test_edificio.py`; este registro.
- **Cambiados:** `eliseo/web/rutas/casos.py` (`GET /casos`), `eliseo/web/rutas/provisorias.py` (se saca
  `/casos`), `eliseo/web/rutas/edificios.py` (`GET/POST /edificios/nuevo` y `/edificios`, `GET /edificios/{id}`,
  `POST /edificios/{id}/datos|unidades|baja`), `templates/pages/edificio.html`, `static/css/pages/edificio.css`,
  `templates/components/icon.html` (`chevron`), `templates/components/field.html` y `field.css`
  (`etiqueta_oculta`, `tamano="corto"|"mono"`), `static/js/app.js` (filas editables y total de coeficientes en
  vivo), `locales/es_AR/LC_MESSAGES/messages.po`, `tests/web/test_errores.py` (VC-115/116 ahora sobre
  `GET /edificios/R4520`), `tests/web/test_edificio_activo.py` (`p-edificio-nuevo`), `tests/web/test_reglas.py`
  (VC-136, VC-137, VC-139 completo), `iterations/06-decision.md` (SHA `f78f3ed`), `CONTEXT.md`.
- **Borrados:** ninguno. Nada fuera de `eliseo/web/`, `tests/web/` y `docs/`.

## Desvíos del plan y diferencias con el canvas

- Sin commit ni cambio de rama (instrucción del usuario).
- **Sin tokens nuevos:** la barra `coefficient_bar` alterna `--color-border-strong` y `--color-neutral-bg`
  (y el hover de `data_table` usa `--color-surface-hover`) en lugar de agregar tonos casi idénticos.
- **Componente extra `danger_disclosure` (§7.2 lo permite):** encapsula el `<details>` rojo de
  "Dar de baja este edificio" para cumplir BR-014 (sin color ni tipografía en `pages/edificio.css`).
- **VC-080 en navegador:** probado del lado servidor en `test_edificio.py`; la prueba interactiva en
  navegador queda anotada en `CONTEXT.md` (Known gaps) para Playwright en la iteración 12.

## Problemas encontrados

- En `coefficient_bar.html`, `title="{{ s.etiqueta }}: {{ s.valor_texto }}"` disparó VC-133 por el `:`
  fuera de `{{ }}`; se pasó a `_('%(u)s: %(c)s', ...)`.

## For the next iteration

- **Macro `data_table` (`components/data_table.html`):**
  ```jinja
  data_table(columnas, filas=[], variante="estandar", etiqueta=None, fila_plantilla=None, attrs={})
  ```
  - `columnas`: lista de `{"texto": str, "sr_only": bool?, "alineacion": "right"?}`.
  - `filas`: lista de `{"celdas": [...], "ocultos": [(nombre, valor), ...]?, "attrs": {...}?}`.
  - Cada celda es un dict con `tipo`: `"texto"` (`valor`, `fuerte`, `apagado`, `mono`), `"enlace"` (`texto`,
    `href`), `"badge"` (`texto`, `variante`), `"icono"` (`icono`, `etiqueta`, `href`, `tipo_boton`, `attrs`),
    `"campo"` (`nombre`, `etiqueta`, `valor`, `tipo_campo`, `id`, `tamano`, `attrs`) o `"boton"`.
  - En `variante="editable"`, los campos de cada fila comparten nombre (`unidad_id`, `piso`, `depto`,
    `coeficiente`) para que el POST los reciba como listas paralelas (`form.getlist(...)`). `fila_plantilla`
    se dibuja en `<template data-tabla-plantilla>`, que `app.js` clona con `[data-tabla-agregar="<id>"]` y
    elimina con `[data-tabla-quitar]`.
- **Helper `DatoInvalido` → 422 (`eliseo/web/formularios.py`):**
  ```python
  formularios.error_dato_invalido(
      request, exc, plantilla_parcial=..., plantilla_pagina=..., contexto=...,
      clave_error="error", campo=None, clave_errores="errores", retarget=None, reswap=None,
  )
  ```
  Devuelve 422 con `str(exc)` tal cual (BR-032) en `campo` (si se pasa) o `clave_error`, renderizando el
  parcial con HTMX o la página entera sin HTMX. Listo para reutilizar en vecinos (8) y documentos (9).
- **Ícono `chevron`** ya está en `components/icon.html` y se puede usar directo con `icon_button` en `/vecinos`.
- **Catálogo de textos:** correr `.venv/bin/python -m eliseo.web.i18n` después de agregar textos nuevos.
