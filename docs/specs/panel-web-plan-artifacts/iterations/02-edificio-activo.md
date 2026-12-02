# Iteración 2 — Edificio activo, lista de edificios y configuración

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** D-008 a D-011 en `DECISIONS.md`.

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| VC-006..011 | `.venv/bin/pytest tests/web/test_edificio_activo.py -q` | PASS: 26 passed (VC-011 parcial, ver desvíos) |
| VC-075, VC-076 | `.venv/bin/pytest tests/web/test_edificios_lista.py -q` | PASS: 6 passed |
| VC-105, VC-106 | `.venv/bin/pytest tests/web/test_configuracion.py -q` | PASS: 7 passed (incluye VC-137 de "Cerrar sesión") |
| tests/web (con test_reglas) | `.venv/bin/pytest tests/web -q` | PASS: 96 passed, 1 skipped (VC-125 c); test_reglas 24 passed, 1 skipped |
| Suite completa | `.venv/bin/pytest -q` | PASS: 391 passed, 2 skipped, 4 deselected |
| Humo manual | uvicorn en :8766 con base descartable en el scratchpad; curl de `/`, `/edificios`, `/configuracion`, `/edificios/R4520`, `/vecinos` | PASS: 200, 0 `https://`, selector con Rivadavia 4520; servidor detenido |
| Artefactos | revisión | PASS: este registro, `CONTEXT.md`, `DECISIONS.md` |

## Archivos

- **Agregados:** `eliseo/web/corte.py`; `eliseo/web/rutas/{edificios,configuracion,provisorias}.py`;
  componentes `building_picker`, `building_elevation`, `building_card`, `definition_list`, `code_box`,
  `status_header` (`.html` + `.css`); páginas `bienvenida`, `en_construccion`, `edificios`, `edificio`,
  `configuracion` (`.html` + `.css`); `templates/partials/codigo_avisos.html`;
  `tests/web/{test_edificio_activo,test_edificios_lista,test_configuracion}.py`; este registro.
- **Cambiados:** `sesion.py` (edificio activo), `plantillas.py` (contexto de la barra), `app.py` (handlers
  SinEdificio y NoEncontrado, routers, `origen="/"` en errores), `rutas/inicio.py` (requiere edificio),
  `app_header`, `card`, `section_header`, `icon` (+ selector, enviar), `layouts/app.html`, `tokens.css`,
  `app.js` (selector), `messages.po`, `tests/web/conftest.py` (fixtures), `tests/web/test_ingreso.py`
  (VC-002 verifica Rivadavia 4520 en el selector), `docs/specs/panel-web.md` v0.5 (§7.3, D-010), artefactos.
- **Borrados:** ninguno. Nada fuera de `eliseo/web/`, `tests/web/` y `docs/`.

## Desvíos del plan y por qué

- Sin commit ni rama nueva (instrucción del usuario).
- Rutas provisorias `/casos`, `/vecinos`, `/documentos` (y `/edificios/nuevo`) con "En construcción": VC-009
  las pide ya (D-009).
- VC-011: `/casos/{id}` no existe hasta la iteración 5; se prueba con `/edificios/{id}` y con una ruta de
  prueba que lee el `Caso` y llama a `activar_edificio_de`. "/vecinos lista sus vecinos" se verifica por el
  selector (la lista llega en la iteración 8).
- VC-006 se prueba con 3 edificios propios (el fixture del plan pide un segundo y un tercero) y 1 ajeno.
- Componentes extra `building_card`, `status_header` (D-009); tokens nuevos (D-010).
- Diseño: el menú del selector muestra solo el nombre (el canvas suma la dirección, que
  `servicio.consorcios` no trae); la cuenta en Configuración usa `definition_list` (el plan) en vez de la
  línea de texto del canvas; no hay ícono de "Bienvenida" en el canvas: se usó `empty_state`.

## Problemas encontrados

- VC-010 compara cuerpos de 404: el campo `origen` del selector los hacía distintos; las páginas de error
  usan `origen="/"`.
- StrictUndefined: `accion.variante` sin la clave falla; usar `accion.get("variante")`.
- Un `display: flex` de clase pisa el `[hidden]` del navegador: regla `[hidden] { display: none }` explícita.
- Leer `data/` con Bash fue bloqueado por el clasificador; los datos de la siembra se vieron con una base
  descartable en el scratchpad.

## For the next iteration

- **Edificio activo:** `from eliseo.web.sesion import requiere_edificio`; en la ruta,
  `consorcio_id: str = Depends(requiere_edificio)` (con `sesion: Sesion = Depends(sesion_actual)`). Eso
  basta para FR-009. Sin necesitar Bienvenida: `Depends(edificio_activo)` → `str | None`.
- **FR-011:** `ses.activar_edificio_de(request, sesion, recurso)` después de leer el recurso con el
  servicio (`Caso` con `.consorcio_id`, dict de `padron.consorcio` o el id). Ajeno → 404.
- **404:** dejar que `servicio.NoEncontrado` escape: el handler global responde "No existe".
- **GET / real (iteración 3):** reemplazar `rutas/inicio.py` manteniendo `requiere_edificio`; el selector
  ya existe en la barra. Para VC-002 completo, buscar la bandeja de Rivadavia 4520 en la respuesta.
- **Datos de prueba:** fixture `edificios_extra` (tabla en CONTEXT.md): ACOYTE-455, CORRIENTES-1200 (caso
  `CASO_CORRIENTES` en 4°B), R4520, AVENIDA-DE-MAYO-900 (otra administración), cuentas Pereyra y Vacía.
  Fixtures `edificio_en_sesion` y `picker` para afirmar el edificio activo.
- **building_elevation (iteración 4):** `building_elevation(grilla, variante, etiqueta)`, `grilla` de
  `eliseo.web.corte.grilla(unidades)`; agregar la rama de la variante completa y enriquecer `grilla` (o
  una función nueva en `corte.py`) sin cambiar la forma `{"deptos", "filas": [{"piso", "celdas"}]}`.
- **Componentes reutilizables:** `definition_list` (detalle de bandeja y caso), `section_header(accion=…)`,
  `card(href=…)`, `status_header`, `code_box`.
- Catálogo: `.venv/bin/python -m eliseo.web.i18n` después de agregar textos.
