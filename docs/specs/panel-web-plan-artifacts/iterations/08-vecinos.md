# Iteración 8 — Vecinos

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** Ninguna (no hicieron falta tokens nuevos ni cambios de arquitectura).

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| VC-085..088 (padrón, alta, edición, baja, texto) | `.venv/bin/pytest tests/web/test_vecinos.py -q` | PASS: 15 passed |
| VC-124 y VC-136/137 (vecinos) + reglas | `.venv/bin/pytest tests/web/test_reglas.py -q` | PASS: 34 passed, 1 skipped (VC-125 c) |
| Capa web completa | `.venv/bin/pytest tests/web -q` | PASS: 191 passed, 1 skipped |
| Regresión edificio activo y padrón | `.venv/bin/pytest tests/web/test_edificio_activo.py tests/test_padron.py -q` | PASS: 49 passed |
| Artefactos | revisión | PASS: `CONTEXT.md`, este registro, SHA `af3f187` en `07-edificio.md` |

## Archivos

- **Agregados:** `eliseo/web/rutas/vecinos.py`, `eliseo/web/templates/pages/vecinos.html`,
  `eliseo/web/templates/partials/vecinos_contenido.html`, `eliseo/web/templates/partials/vecinos_panel.html`,
  `eliseo/web/static/css/pages/vecinos.css`, `tests/web/test_vecinos.py`, este registro.
- **Cambiados:** `eliseo/web/app.py` (incluye `vecinos.router`), `eliseo/web/rutas/provisorias.py`
  (se saca `/vecinos`), `eliseo/web/templates/components/data_table.html` y `data_table.css`
  (celda `tipo="icono"` admite `accion` con `<form method="post">` + `hidden_field` + `icon_button`
  `tipo="submit"`), `eliseo/web/locales/es_AR/LC_MESSAGES/messages.po`,
  `tests/web/test_reglas.py` (VC-124 vecinos, VC-136 y VC-137 baja de vecino),
  `tests/web/test_edificio_activo.py` (VC-011 verifica vecinos reales de Corrientes 1200 en `/vecinos`),
  `iterations/07-edificio.md` (SHA `af3f187`), `CONTEXT.md`.
- **Borrados:** ninguno. Nada fuera de `eliseo/web/`, `tests/web/` y `docs/`.

## Desvíos del plan y diferencias con el canvas

- Sin commit ni cambio de rama (instrucción del usuario).
- **`icon_button` ya existía** desde la iteración 1 (D-005); se reutilizó tal cual (44×44, `--tap`,
  ícono `chevron` ya agregado en la 7) y se documentó su interfaz completa en `CONTEXT.md`.
- **Nota "Mudanzas y bajas" (FR-088):** el canvas usa un bloque gris con texto `#2e2b3a` sobre `#f0eff4`;
  para respetar BR-014/BR-020 sin sumar tokens ni un componente ad hoc, se dibujó con el componente
  existente `alert(..., tipo="info", titulo=_("Mudanzas y bajas"))`.
- **Teléfonos en la tabla:** se muestran en el formato normalizado que devuelve `servicio.vecinos`
  (`+54911…`, en fuente monoespaciada), igual que `eliseo/panel/app.py` y VC-086.

## Problemas encontrados

- En el primer borrador de `vecinos_contenido.html` se pasó `icono="personas"` a `empty_state`, que no
  existe en `components/icon.html`; se dejó el ícono por defecto (`"info"`).

## For the next iteration

- **`icon_button` (`components/icon_button.html`):**
  ```jinja
  icon_button(icono, etiqueta, href=None, tipo="button", activo=False, attrs={})
  ```
  Botón o enlace de solo ícono (18 px) de 44 × 44 px (`--tap`), circular (`--radius-pill`). `etiqueta`
  (traducida) es `aria-label`. Si `href` se pasa, dibuja `<a>` (con `aria-current="page"` si `activo`);
  si no, `<button type="{{ tipo }}">`.
- **`data_table` con POST por fila:** en celdas `tipo="icono"`, pasar `accion` (más `ocultos`, `form_attrs`,
  `activo`) envuelve el `icon_button` en `<form method="post" action="…">`. Para botones de texto por fila
  en `/documentos` (Original, Dar de baja), `data_table` ya soporta `tipo="boton"` y `tipo="enlace"`.
- **Componentes listos para documentos (9):** `segmented` (tipo Reglamento/Acta), `confirm_dialog`
  (`data-confirm-dialog="manual"` + `data-abre-dialogo` para baja de acta, y `con_spinner=True` para
  `Confirmar` / `Reintentar indexación` en BR-042), `formularios.error_dato_invalido` (422) y `field`
  con `tipo="file"`.
- **Limpieza en iteración 9:** al implementar `/documentos`, `rutas/provisorias.py` y
  `templates/pages/en_construccion.html` quedan sin uso y se pueden retirar.
- **Catálogo de textos:** correr `.venv/bin/python -m eliseo.web.i18n` después de agregar textos nuevos.
