# Iteración 10 — Simulador de vecino y texto del bot para teléfonos no registrados

- **SHA:** (pending — user commits). Rama `feat/panel-web`.
- **Decisiones:** Ninguna (el simulador reutiliza el patrón en memoria de D-017; sin tokens nuevos).

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| VC-110..113 (simulador, CSRF, aislamiento) | `.venv/bin/pytest tests/web/test_simulador.py -q` | PASS: 5 passed |
| VC-090, VC-091 (bot teléfonos no registrados) | `.venv/bin/pytest tests/test_canal_intake.py tests/test_grafo.py -q` | PASS: 42 passed |
| VC-122 (`/simulador`), VC-131 (`chat_bubble`), VC-138 (`Enviar`) | `.venv/bin/pytest tests/web/test_reglas.py -q` | PASS: 39 passed, 1 skipped (VC-125 c) |
| Capa web completa | `.venv/bin/pytest tests/web -q` | PASS: 211 passed, 1 skipped |
| Suite completa | `.venv/bin/pytest -q` | PASS: 507 passed, 2 skipped, 4 deselected |
| Artefactos | revisión | PASS: `CONTEXT.md`, este registro, SHA `e001bac` en `09-documentos.md` |

## Archivos

- **Agregados:** `eliseo/web/rutas/simulador.py`, `eliseo/web/templates/components/chat_bubble.html`, `eliseo/web/static/css/components/chat_bubble.css`, `eliseo/web/templates/pages/simulador.html`, `eliseo/web/templates/partials/simulador_chat.html`, `eliseo/web/static/css/pages/simulador.css`, `tests/web/test_simulador.py`, `tests/web/__init__.py`, este registro.
- **Cambiados:** `eliseo/textos.py` (FR-090), `eliseo/grafo/conversacion.py` (FR-091), `eliseo/web/app.py` (registra `simulador.router` y `app.state.simulador`), `eliseo/web/locales/es_AR/LC_MESSAGES/messages.po`, `tests/test_grafo.py` (actualizado para FR-090/091), `tests/test_canal_intake.py` (`test_vc090_vc091_telefono_no_registrado_no_deriva_y_usa_texto_nuevo`), `tests/web/test_reglas.py` (VC-122 suma `/simulador`, VC-138 suma botón `Enviar`), `iterations/09-documentos.md` (SHA `e001bac`), `CONTEXT.md`.
- **Borrados:** ninguno. Fuera de `eliseo/web/`, solo `eliseo/textos.py`, `eliseo/grafo/conversacion.py`, `tests/` y `docs/` (regla 8).

## Desvíos del plan y diferencias con el canvas

- Sin commit ni cambio de rama (instrucción del usuario).
- **Colores de `chat_bubble`:** el canvas pinta la burbuja del vecino con violeta `#6d35e8` y la de administración con `#efe9ff`, pero BR-022/VC-131 prohíben `--color-brand*` en `chat_bubble.css`. Se usó `--color-inverse-bg`/`--color-inverse-fg` para `vecino` (como pide BR-022) y `--color-persona-bg`/`--color-persona-border`/`--color-persona-fg` + `--color-text` para `administracion`. Sin tokens nuevos.
- **Outbox en el simulador:** lee `escritura.outbox_pendientes(get_conn())` filtrado por `vecino:<tel>` (cero SQL en `eliseo/web/rutas/`, BR-001).
- **Aviso demo en `<aside>`:** se dibujó con el componente `alert(..., tipo="warning")`.
- **`tests/web/__init__.py`:** agregado vacío para evitar colisión de basename entre `tests/test_documentos.py` y `tests/web/test_documentos.py` al correr `pytest -q`.

## Problemas encontrados

- `for _, destino, msg in escritura.outbox_pendientes(...)` sombreó `_` de gettext en `_outbox_vecino`; se renombró a `_id`.
- El comentario inicial de `chat_bubble.css` nombraba `--color-brand` y disparó `test_vc131`; se cambió el comentario.
- `empty_state` recibe `texto=`, no `descripcion=`; corregido en `pages/simulador.html`.

## For the next iteration

Inventario completo de tests `AppTest` de Streamlit hoy en `tests/` y su cobertura en `tests/web/`:

| Archivo y test `AppTest` | Equivalente en `tests/web/` | Acción en iteración 11 |
|---|---|---|
| `tests/test_cuentas.py::test_panel_sin_sesion_muestra_solo_el_ingreso` | `tests/web/test_ingreso.py` (VC-001) | Borrar |
| `tests/test_cuentas.py::test_panel_ingreso_por_formulario` | `tests/web/test_ingreso.py` (VC-002, VC-003) | Borrar |
| `tests/test_cuentas.py::test_cerrar_sesion` | `tests/web/test_ingreso.py` (VC-004) | Borrar |
| `tests/test_cuentas.py::test_panel_de_otra_administracion` | `tests/web/test_edificio_activo.py` (VC-007) | Borrar |
| `tests/test_cuentas.py::test_panel_no_pide_quien_decide` | `tests/web/test_decision.py` (autor sale de `sesion.email`) | Opcional: agregar aserción explícita `"Quién decide" not in html` en `test_decision.py`, luego borrar |
| `tests/test_cuentas.py::test_cuenta_nueva_sin_consorcios` (solo líneas `_app_de`) | `tests/web/test_edificio_activo.py` (VC-009) | Conservar la parte de servicio/cuentas y quitar `_app_de` |
| `tests/test_panel_ejecucion.py::test_panel_aprobar_con_confirmacion` | `tests/web/test_decision.py` (VC-059..062) | Borrar |
| `tests/test_panel_ejecucion.py::test_panel_rechazo_bloqueado_sin_motivo` | `tests/web/test_decision.py` (VC-058) | Borrar |
| `tests/test_panel_ejecucion.py::test_simulador_de_vecino` | `tests/web/test_simulador.py` (VC-111..113) | Borrar |
| `tests/test_padron.py::test_vistas_edificios_y_vecinos` | `tests/web/test_edificio.py` + `tests/web/test_vecinos.py` | Borrar |
| `tests/test_documentos.py::test_vista_documentos` | `tests/web/test_documentos.py` (VC-095, VC-096) | Borrar |
| `tests/test_canal_administracion.py::test_urgencia_sin_chat_vinculado_queda_pendiente` (solo bloque `app_logueada`) | `tests/web/test_bandeja.py` (VC-025) + `test_configuracion.py` | Quitar solo el bloque `app_logueada` |
| `tests/test_canal_administracion.py::test_panel_genera_el_codigo` | `tests/web/test_configuracion.py` (VC-106) | Borrar |

- **`tests/cuentas_demo.py`:** quitar solo `app_logueada` (NO borrar el archivo: `sesion_demo` y `vincular_chat_demo` se usan en `tests/web/*`, `tests/test_cuentas.py`, `tests/test_datos.py`, etc.). Limpiar imports huérfanos de `app_logueada` en `tests/test_canal_intake.py` y `tests/test_precedentes.py`.
- **VC-125 (c):** todos los componentes de §7.2 ya existen (`chat_bubble` era el último); quitar `@pytest.mark.skip` en `tests/web/test_reglas.py`.
