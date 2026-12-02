# Iteración 9 — Documentos

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** D-017 (archivo revisado en `app.state.revisiones` entre `/revisar` y `/confirmar`). Sin tokens nuevos.

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| VC-095..103 (documentos, aislamiento, CSRF) | `.venv/bin/pytest tests/web/test_documentos.py -q` | PASS: 10 passed |
| VC-122 completo + VC-136..138 (documentos) + reglas | `.venv/bin/pytest tests/web/test_reglas.py -q` | PASS: 38 passed, 1 skipped (VC-125 c) |
| Capa web completa | `.venv/bin/pytest tests/web -q` | PASS: 205 passed, 1 skipped |
| Regresión documentos | `.venv/bin/pytest tests/test_documentos.py -q` | PASS: 23 passed |
| Artefactos | revisión | PASS: `CONTEXT.md`, `DECISIONS.md` (D-017), este registro, SHA `631540c` en `08-vecinos.md` |

## Archivos

- **Agregados:** `eliseo/web/rutas/documentos.py`, `eliseo/web/templates/components/stepper.html`,
  `eliseo/web/static/css/components/stepper.css`, `eliseo/web/templates/pages/documentos.html`,
  `eliseo/web/templates/partials/documentos_contenido.html`, `eliseo/web/templates/partials/documentos_subida.html`,
  `eliseo/web/static/css/pages/documentos.css`, `tests/web/test_documentos.py`, este registro.
- **Cambiados:** `eliseo/web/app.py` (registra `documentos.router` y `app.state.revisiones`, retira `provisorias`),
  `eliseo/web/templates/components/alert.html` y `alert.css` (slot opcional `caller()` para acciones/errores),
  `eliseo/web/templates/components/data_table.html` y `data_table.css` (`tipo="botones"` y `envolver`),
  `eliseo/web/static/css/components/field.css` (estética de `.c-field--file` con tokens),
  `eliseo/web/static/js/app.js` (actualización del enlace de plantilla al cambiar tipo),
  `eliseo/web/locales/es_AR/LC_MESSAGES/messages.po`,
  `tests/web/test_reglas.py` (VC-122 completo, VC-136/137/138 de documentos),
  `tests/web/test_edificio_activo.py` (`ruta_caso_de_prueba` usa `pages/bienvenida.html`),
  `iterations/08-vecinos.md` (SHA `631540c`), `CONTEXT.md`, `DECISIONS.md`.
- **Borrados:** `eliseo/web/rutas/provisorias.py`, `eliseo/web/templates/pages/en_construccion.html`,
  `eliseo/web/static/css/pages/en_construccion.css`. Nada fuera de `eliseo/web/`, `tests/web/` y `docs/`.

## Desvíos del plan y diferencias con el canvas

- Sin commit ni cambio de rama (instrucción del usuario).
- **Sin tokens nuevos:** `stepper` y `.c-field--file` usan tokens ya existentes (`--color-neutral-bg`,
  `--color-surface-alt`, `--color-text`, `--color-brand-soft`, `--radius-md`, `--space-2-5`, etc.).
- **Lista de documentos como `data_table`:** el canvas muestra tarjetas por documento sin columna de
  fecha ni de estado de indexación por separado; se usó `data_table` (como pide §7.2 y FR-095/VC-095)
  para mostrar explícitamente tipo, referencia, fecha, estado, indexado, autor/fecha de subida y acciones.

## Problemas encontrados

- En `partials/documentos_*.html`, `hx-include: "closest form"` disparó VC-133 (`_parece_texto` lo
  confunde con prosa de dos palabras); se usó selector de clase (`closest .p-documentos__reintentar` y
  `closest .p-documentos__confirmar`), igual que `confirm_dialog.html`.

## For the next iteration

- **Archivo entre `/revisar` y `/confirmar` (D-017):** vive en `app.state.revisiones` (`RevisionesPendientes`,
  en memoria del proceso), indexado por `(sid, revision_id)` con TTL de 30 min y tope de 5 por sesión.
  Solo viaja un `revision_id` opaco en campo oculto; la cookie no guarda el archivo. El simulador de la
  iteración 10 puede seguir el mismo patrón (`app.state.<store>` indexado por `sid`).
- **Cómo se simula Pinecone en los tests de documentos (`tests/web/test_documentos.py`):**
  monkeypatch sobre `eliseo.vectores.hay_pinecone` (`lambda: True`) y `eliseo.vectores.get_index`
  (`lambda crear=False: IndiceFalso({})` importado de `tests.test_padron`), o `hay_pinecone` → `False`
  para simular índice caído/ausente.
- **VC-122 (`test_reglas.py`):** cubre todas las páginas GET actuales, fragmentos y descargas; al agregar
  `/simulador` en la iteración 10 (con `ELISEO_DEMO=1`), sumarlo a la cobertura de BR-003.
- **Limpieza hecha:** `rutas/provisorias.py` y `en_construccion.*` ya fueron eliminados.
