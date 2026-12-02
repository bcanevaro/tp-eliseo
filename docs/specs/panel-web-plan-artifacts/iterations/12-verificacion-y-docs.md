# Iteración 12 — Verificación de punta a punta y documentación

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** Ninguna nueva en `DECISIONS.md` (solo correcciones de CSS detectadas por `verificar_panel.py` y documentación).

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| VC-140 (NFR-001..010), VC-038 y VC-080 (navegador) | `env -u PLAYWRIGHT_BROWSERS_PATH .venv/bin/python scripts/verificar_panel.py` | PASS (exit 0): p95 0.9–6.0 ms; CSS 55.53 KB / JS 63.61 KB / 0 externos; contraste mín. 4.71:1; 9/9 tap targets; foco + diálogo + 0 scroll a 375/1440 px; VC-038 doc 375/375 corte 1000/295; VC-080 `0,9900` rojo 0 pedidos; 200 % sin cortes; reduced-motion `none`; cookie + secreto OK; pytest OK |
| Suite completa | `.venv/bin/pytest -q` | PASS: 497 passed, 1 skipped, 4 deselected |
| Capa web + reglas | `.venv/bin/pytest tests/web -q` | PASS: 212 passed |
| Sin referencias a Streamlit en `.py` | `grep -rni "streamlit" --include='*.py' eliseo tests scripts` | PASS: 0 resultados |
| Evaluación E2E sin LLM | `.venv/bin/python evaluation/e2e/correr.py` | PASS: 12/12 (uso 3/3, borde 4/4, neg 5/5) |
| Documentación sin referencias a plan/spec/VCs | `grep -rniE "panel-web-plan\|panel-web\.md\|VC-[0-9]\|iteraci[oó]n [0-9]" docs/panel README.md` | PASS: 0 resultados; existen `docs/panel/{README,empezar,arquitectura,operacion}.md` y `README.md` actualizado |
| Comandos de `docs/panel/empezar.md` | corridos tal cual (seed + uvicorn en `/tmp` y puerto libre, `i18n`, `pytest`, `verificar_panel.py`) | PASS: secreto 64 chars, seed OK, `GET /ingreso` 200, 353 mensajes i18n, pytest 212 y 497 passed, `verificar_panel.py` exit 0. Docker no verificable en sandbox |
| Clasificación de `DECISIONS.md` + artefactos | revisión | PASS: D-001..D-017 clasificadas abajo; `CONTEXT.md` terminado y `11-retiro-streamlit.md` con SHA `9975441` |

## Correcciones encontradas por `scripts/verificar_panel.py`

1. **NFR-004 (`min-width: var(--tap)`):** `filter_tile.css`, `inbox_row.css` y `unit_cell.css` declaraban `min-height: var(--tap)` pero no `min-width: var(--tap)`. Corregido en los tres.
2. **NFR-006 (375 px) y NFR-007 (200 %):** en `/edificios/nuevo`, `/edificios/R4520`, `/vecinos` y `/documentos`, los encabezados `<span class="u-sr-only">` (`position: absolute`) dentro de `<th>` escapaban de `.c-data-table` porque `.c-data-table` no tenía `position: relative`, ensanchando `document.documentElement.scrollWidth` hasta 1107 px (375 px) y 1880 px (200 %). Agregado `position: relative` + `min-width: 0; max-width: 100%` en `data_table.css`, `max-width: 100%` en `field.css` y `min-width: 0` en contenedores flex de `base.css` y `pages/{edificio,edificio_nuevo,vecinos,documentos}.css`. No requirió cambios en `tokens.css`.

## Archivos

- **Agregados:** `scripts/verificar_panel.py`, `docs/panel/README.md`, `docs/panel/empezar.md`, `docs/panel/arquitectura.md`, `docs/panel/operacion.md`, este registro (`docs/specs/panel-web-plan-artifacts/iterations/12-verificacion-y-docs.md`).
- **Cambiados:** `requirements.txt` (`playwright==1.65.3`, `greenlet==3.5.6`), `README.md`, `eliseo/web/static/css/base.css`, `eliseo/web/static/css/components/{data_table,field,filter_tile,inbox_row,unit_cell}.css`, `eliseo/web/static/css/pages/{documentos,edificio,edificio_nuevo,vecinos}.css`, `docs/specs/panel-web-plan-artifacts/CONTEXT.md`, `docs/specs/panel-web-plan-artifacts/iterations/11-retiro-streamlit.md` (SHA `9975441`).
- **Borrados:** ninguno.

## Clasificación de `DECISIONS.md` (D-001 a D-017)

| Entrada | Clasificación |
|---|---|
| D-001 (Sesión en cookie + registro en memoria) | documentada en `docs/panel/arquitectura.md` y `docs/panel/operacion.md` |
| D-002 (CSRF como dependencia global) | documentada en `docs/panel/arquitectura.md` |
| D-003 (`components.css` y `messages.mo` al arrancar) | documentada en `docs/panel/arquitectura.md` y `docs/panel/operacion.md` |
| D-004 (Middleware propio `Errores`) | documentada en `docs/panel/arquitectura.md` |
| D-005 (Componentes extra de iteración 1) | interna |
| D-006 (Interpretaciones de `test_reglas.py`) | interna |
| D-007 (Tokens del canvas y §7.3) | interna |
| D-008 (Edificio activo validado por pedido; Bienvenida por excepción) | documentada en `docs/panel/arquitectura.md` |
| D-009 (Componentes extra y rutas provisorias) | interna |
| D-010 (Tokens de iteración 2) | interna |
| D-011 (Código de avisos por HTMX sin cookie) | documentada en `docs/panel/arquitectura.md` y `docs/panel/operacion.md` |
| D-012 (Bandeja con fragmentos que conservan desplazamiento) | documentada en `docs/panel/arquitectura.md` |
| D-013 (Componentes y tokens de bandeja) | interna |
| D-014 (Corte del edificio: PB sin texto y scroll horizontal) | documentada en `docs/panel/arquitectura.md` |
| D-015 (Decisión viaja en campos ocultos entre vista previa y confirmación) | documentada en `docs/panel/arquitectura.md` |
| D-016 (Diálogo modal y 422 con `HX-Retarget`) | documentada en `docs/panel/arquitectura.md` |
| D-017 (Archivo revisado de Documentos en memoria del servidor) | documentada en `docs/panel/arquitectura.md` y `docs/panel/operacion.md` |

## Desvíos y lo no verificable en el sandbox

- Sin commit ni cambio de rama (instrucción del usuario).
- **Playwright / Chromium en el sandbox:** el sandbox de macOS bloquea `MachPortRendezvousServer` (`Permission denied 1100`) y sobreescribe `PLAYWRIGHT_BROWSERS_PATH`; `scripts/verificar_panel.py` se ejecutó completo y con éxito fuera del sandbox (`env -u PLAYWRIGHT_BROWSERS_PATH .venv/bin/python scripts/verificar_panel.py`).
- **Docker (`docker compose up --build`):** no verificado en este entorno porque el daemon de Docker no está accesible desde el sandbox (y `.env` no existe en el directorio de trabajo). Conviene probarlo manualmente fuera del sandbox con `.env` configurado.

## For the next iteration

Ninguna: última iteración completada.
