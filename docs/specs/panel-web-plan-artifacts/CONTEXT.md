# CONTEXT — panel-web (estado del código)

Última actualización: Iteración 11 (Retiro de Streamlit). Rama `feat/panel-web` (el plan dice `panel-web`; el usuario la creó con otro nombre y hace los commits a mano).

## Current state

- `eliseo/web/` es el único panel del proyecto. Levanta con `uvicorn eliseo.web.app:crear_app --factory --workers 1 --port 8000` (local y Docker). Hay ingreso, salida, página "No existe" (404) y de error (500 con id, 403 de CSRF, 405).
- Streamlit fue retirado por completo: `eliseo/panel/app.py` borrado (quedan `servicio.py`, `padron.py` y `documentos.py`), tests `AppTest` y `app_logueada` eliminados (se conservan `sesion_demo` y `vincular_chat_demo` en `tests/cuentas_demo.py`), `streamlit` y sus 12 dependencias exclusivas retiradas de `requirements.txt`, `Dockerfile` y `docker-compose.yml` apuntan a `uvicorn` en el puerto 8000, `.env.example` documenta `ELISEO_SESSION_SECRET`, y `openspec/config.yaml` nombra `FastAPI + Jinja + HTMX para el panel`.
- Edificio activo: guardado en la sesión, validado en cada pedido contra `servicio.consorcios` (BR-002), por defecto el primero por nombre (FR-008). Selector `building_picker` en la barra de toda página autenticada (sin edificios no se dibuja); `POST /edificio-activo` con las redirecciones de FR-007.
- FR-009: las páginas que dependen del edificio (`/`, `/casos`, `/vecinos`, `/documentos`, `/simulador`) muestran solo "Bienvenida" si la administración no tiene edificios.
- `/edificios`: una tarjeta por edificio (nombre, dirección, unidades, vecinos, miniatura compacta) con "Nuevo edificio".
- `/edificios/{id}` (FR-011, FR-077..082, FR-084): activa su edificio, muestra breadcrumbs, encabezado con `nav_pills`, tabla editable de unidades (`data_table` variante `editable`, total en vivo en `app.js`), "Datos del edificio", "Reparto de expensas" (`coefficient_bar`) y "Dar de baja este edificio" (`danger_disclosure` + `confirm_dialog` manual destructivo).
- `/edificios/nuevo` y `POST /edificios` (FR-083): alta con 1°A `1,0000`, `coefficient_bar` en vivo, activa el edificio y redirige 303 a su ficha con toast de un solo uso (VC-139).
- `/vecinos` (FR-085 a FR-088, BR-005): tabla de `servicio.vecinos` con `data_table` y filas activables por `icon_button` (`chevron`, 44×44, `<form method="post" action="/vecinos/seleccion">` con teléfono en campo oculto, exento de CSRF), estado vacío si no hay vecinos, panel lateral `#vecinos-panel` que alterna entre "Agregar vecino" (`POST /vecinos`) y "Editar vecino" (`POST /vecinos/edicion` + "Dar de baja" destructivo con `confirm_dialog` → `POST /vecinos/baja`), errores `DatoInvalido` en 422 junto al campo conservando lo escrito (`formularios.error_dato_invalido`, FR-118), y aviso "Mudanzas y bajas".
- `/documentos` (FR-095 a FR-103, BR-003, BR-040..042): lista de `documentos.listar` (`data_table`), avisos de edificio sin reglamento (`warning`, FR-096) y documentos pendientes de indexar (`info` con `POST /documentos/reintentar` con `spinner`, FR-097), descargas `GET /documentos/plantilla/{tipo}` y `GET /documentos/{doc_id}/original` (iguales con y sin `HX-Request`), baja de actas activas con `confirm_dialog` destructivo (`POST /documentos/{doc_id}/baja`, FR-099; el reglamento no ofrece baja), y bloque "Subir un documento" con `stepper`, `segmented` (Reglamento/Acta), `field` variante `file`, `POST /documentos/revisar` (422 con errores y su línea si falla; si ok, vista previa con tabla y aviso de reemplazo de reglamento) y `POST /documentos/confirmar` (con `spinner`, bytes en `app.state.revisiones` según D-017).
- `/simulador` y `POST /simulador/mensaje` (FR-110 a FR-113, BR-022, BR-042): disponibles solo con `ELISEO_DEMO=1` (si no, 404 y fuera de `nav_pills`). Conversaciones en memoria del proceso (`app.state.simulador`, `ConversacionesSimulador`) indexadas por `(sid, telefono)` con vinculación inicial `telefono_compartido`, selector de vecino por índice `?vecino=<i>` (sin teléfonos en la URL, BR-005; por defecto 4°B), burbujas `chat_bubble` (`vecino` con `--color-inverse-*`, `bot`, `administracion` con `--color-persona-*` y prefijo "De la administración:"), respuestas rápidas, "Mandar foto", outbox al final (`escritura.outbox_pendientes`), y progreso con `spinner` + `hx-disabled-elt="this"`.
- Bot para teléfonos no registrados (FR-090, FR-091): `eliseo/textos.py` (`TELEFONO_NO_REGISTRADO`) actualizado y `eliseo/grafo/conversacion.py` ya no crea derivación `telefono_no_registrado`.
- `/casos` (FR-070, FR-071): historial de hasta 20 casos fuera de la bandeja con `data_table` o `empty_state`.
- `/configuracion`: estado del chat de avisos, "Vincular chat de avisos"/"Cambiar de chat" que genera `/admin <código>`, datos de la cuenta y "Cerrar sesión".
- `/` es la bandeja real con el corte del edificio (FR-020 a FR-044): franja de resumen con `filter_tile`, lista con refresco de 30 s, corte interactivo (`building_elevation` completa) y detalle.
- `/casos/{id}`, `/casos/{id}/fotos/{n}`, `POST /casos/{id}/vista-previa` y `POST /casos/{id}/decision` (FR-050 a FR-064): caso completo, dictamen con hipótesis y citas, Ubicación, registro y "Tu decisión".
- Componentes (todos los de §7.2 existen y VC-125 c está activo): `alert`, `app_header`, `avatar`, `badge`, `brand_panel`, `breadcrumbs`, `building_card`, `building_elevation` (`compact`, `compact` + `columna`, `completa`), `building_picker`, `button`, `card`, `case_header`, `chat_bubble`, `citation`, `code_box`, `coefficient_bar`, `confirm_dialog`, `danger_disclosure`, `data_table` (`estandar`, `editable`), `definition_list`, `detail_header`, `empty_state`, `field`, `filter_tile`, `hidden_field`, `hypothesis_card`, `icon`, `icon_button`, `inbox_row`, `legend`, `message_box`, `nav_pills`, `photo_strip`, `section_header`, `segmented`, `spinner`, `status_header`, `stepper`, `summary_band`, `toast`, `unit_cell`.
- Tokens = canvas; `tokens.css` y la spec §7.3 (v0.8) coinciden y un test lo verifica (D-007, D-010, D-013, D-014, D-016).
- `tests/web`: 212 passed, 0 skipped; suite completa: 497 passed, 1 skipped (RLS Postgres), 4 deselected.

## File map

```
babel.cfg                         extracción de textos (python: eliseo/web/**.py, jinja2: templates/**.html)
Dockerfile                        imagen Python 3.12, EXPOSE 8000, HEALTHCHECK /ingreso, CMD uvicorn (--factory --workers 1)
docker-compose.yml                seed + panel (puerto 8000, ELISEO_SESSION_SECRET desde .env) + bot (profile bot)
.env.example                      incluye ELISEO_SESSION_SECRET= con instrucción de generación
eliseo/panel/                     servicio.py, padron.py, documentos.py (sin app.py)
eliseo/web/
  app.py                          crear_app(): middlewares, handlers, Jinja, estáticos, revisiones, simulador, routers
  sesion.py                       cookie, SesionesAbiertas, sesion_actual, edificio activo, CSRF, toasts
  i18n.py                         Babel es_AR: _, ngettext, filtros, compilar/cargar catálogo; CLI de mantenimiento
  plantillas.py                   entorno Jinja y render() (agrega edificios/edificio/origen para la barra)
  formularios.py                  error_dato_invalido (422), campo_error_consorcio, leer_filas_unidades,
                                  a_unidades_nuevas, decimal_seguro
  corte.py                        grilla(unidades), grilla_columna(unidades, uid), etiqueta_piso(), leyenda(), grilla_bandeja(...)
  bandeja.py                      presentación de la bandeja: armar() → Vista, url(), clave(), clave_unidad(), ESTADOS
  rutas/ingreso.py                GET/POST /ingreso, POST /salir
  rutas/inicio.py                 bandeja: GET /, /bandeja/lista, /bandeja/detalle; POST /derivaciones/{id}/respuesta|descartar
  rutas/casos.py                  GET /casos, GET /casos/{id}, GET /casos/{id}/fotos/{n}, POST /casos/{id}/vista-previa|decision
  rutas/edificios.py              POST /edificio-activo, GET /edificios, GET /edificios/nuevo, POST /edificios,
                                  GET /edificios/{id}, POST /edificios/{id}/datos|unidades|baja
  rutas/vecinos.py                GET /vecinos, POST /vecinos/seleccion, POST /vecinos, /vecinos/edicion, /vecinos/baja
  rutas/documentos.py             RevisionesPendientes, GET /documentos, /plantilla/{tipo}, /{doc_id}/original,
                                  POST /documentos/revisar, /confirmar, /{doc_id}/baja, /reintentar
  rutas/configuracion.py          GET /configuracion, POST /configuracion/codigo-avisos
  rutas/simulador.py              ConversacionesSimulador, GET /simulador, POST /simulador/mensaje (solo ELISEO_DEMO=1)
  templates/layouts/{_head,publico,app}.html
  templates/components/*.html     un macro por archivo (ver Public interfaces)
  templates/pages/                ingreso, error, bandeja, casos, caso, bienvenida,
                                  edificios, edificio, edificio_nuevo, vecinos, documentos, configuracion, simulador
  templates/partials/codigo_avisos.html   bloque #codigo-avisos (respuesta HTMX de FR-106)
  templates/partials/bandeja_{resumen,filas,corte,lista,seleccion,detalle}.html,
                     detalle_{derivacion,caso,incompleto,unidad,vacio,sin_eleccion}.html,
                     caso_{decision,confirmacion,decision_resultado}.html,
                     edificio_{datos,unidades,reparto,unidades_resultado,nuevo_form}.html,
                     vecinos_{contenido,panel}.html,
                     documentos_{contenido,subida}.html,
                     simulador_chat.html
  static/css/tokens.css           variables §7.3 (único :root)
  static/css/base.css             @font-face, reset, foco, .u-sr-only, armazón .l-app/.l-publico, reduced-motion
  static/css/components/*.css     un CSS por componente; components.css GENERADO (gitignored)
  static/css/pages/*.css          uno por página (solo disposición)
  static/js/htmx.min.js           htmx 2.0.7
  static/js/app.js                responseHandling (422), X-CSRF-Token, toasts, building_picker,
                                  paneles de decisión, ciclo de vida de confirm_dialog, tabla editable y
                                  cálculo en vivo de coeficientes, enlace dinámico de plantilla en documentos
  static/fonts/                   Plus Jakarta Sans 400/500/600/700, JetBrains Mono 400/500 + OFL
  locales/es_AR/LC_MESSAGES/messages.po
tests/cuentas_demo.py             sesion_demo, vincular_chat_demo (sin app_logueada)
tests/web/
  __init__.py                     evita colisión de basename con tests/test_documentos.py en `pytest -q`
  conftest.py                     fixtures (ver Commands) + registro de URLs (VC-124) + edificios_extra + bandeja_demo + caso_esperando_decision
  test_ingreso.py  test_errores.py  test_reglas.py  test_cookie.py      (VC-125 c activo, 40 passed)
  test_edificio_activo.py         VC-006..011 (+ destino_tras_cambio, CSRF, HTMX)
  test_edificios_lista.py         VC-075, VC-076 (+ corte.grilla)
  test_configuracion.py           VC-105, VC-106 (+ VC-137 Cerrar sesión)
  test_bandeja.py                 VC-020..027 (+ Item.unidad_id, BR-003 de fragmentos)
  test_detalle_bandeja.py         VC-040..044 (+ VC-010 derivaciones, VC-123, VC-136)
  test_corte.py                   VC-030..037 (+ VC-025 celda selected, OOB, estructura >8 deptos)
  test_caso.py                    VC-050..055, VC-064 (+ VC-010/011 casos/fotos, BR-003)
  test_decision.py                VC-056..063, VC-117, VC-118 vista previa (+ sin campo "Quién decide", CSRF y aislamiento)
  test_casos.py                   VC-070, VC-071 (+ BR-003 HTMX)
  test_edificio.py                VC-077..084, VC-118 unidades (+ aislamiento y CSRF)
  test_vecinos.py                 VC-085..088 (+ BR-002, BR-003, BR-004, FR-118 edición)
  test_documentos.py              VC-095..103 (+ aislamiento BR-002, CSRF BR-004, Pinecone simulado)
  test_simulador.py               VC-110..113 (+ CSRF BR-004, aislamiento BR-002, sin vecinos)
```

## Public interfaces

**Sesión y edificio activo (`eliseo/web/sesion.py`)**
- `sesion_actual(request) -> cuentas.Sesion` — dependencia de toda ruta autenticada.
- `edificio_activo(request, sesion=Depends(sesion_actual)) -> str | None` — `consorcio_id` activo validado contra `servicio.consorcios`; deja `request.state.edificio` y `request.state.edificios`.
- `requiere_edificio(consorcio_id=Depends(edificio_activo)) -> str` — dependencia para páginas de edificio (FR-009).
- `edificios(request, sesion)`, `activar_edificio(request, sesion, consorcio_id)`, `activar_edificio_de(request, sesion, recurso)` (FR-011), `destino_tras_cambio(origen, consorcio_id)`.
- `token_csrf`, `verificar_csrf` (global; `POST_SIN_CSRF = {"/ingreso", "/vecinos/seleccion"}`), `disparar_toast(response, mensaje)`, `toast_despues(request, m)`, `es_htmx`, `iniciar`, `cerrar`.

**Formularios y 422 (`eliseo/web/formularios.py`)**
- `error_dato_invalido(request, exc, *, plantilla_parcial, plantilla_pagina, contexto, clave_error="error", campo=None, clave_errores="errores", retarget=None, reswap=None)` — devuelve 422 (parcial con HTMX, página entera sin HTMX) con `str(exc)` tal cual (BR-032) y los valores escritos (FR-118).
- `campo_error_consorcio(mensaje)`, `leer_filas_unidades(form)`, `a_unidades_nuevas(filas)`, `decimal_seguro(valor)`.

**Rutas**
| Ruta | Hace |
|---|---|
| `POST /edificio-activo` | FR-007: 303 o 204 + `HX-Redirect`; ajeno → 404 |
| `GET /edificios` | FR-075/076 |
| `GET /edificios/nuevo`, `POST /edificios` | FR-083: alta, activa el edificio, 303 a su ficha con toast |
| `GET /edificios/{id}` | FR-011, FR-077, FR-084: ficha completa |
| `POST /edificios/{id}/datos`, `/unidades`, `/baja` | FR-078, FR-079/081/118 (422), FR-082 (baja lógica) |
| `GET /vecinos`, `POST /vecinos/seleccion` | FR-085/087: padrón y selección en panel lateral (teléfono oculto, sin CSRF) |
| `POST /vecinos`, `/vecinos/edicion`, `/vecinos/baja` | FR-086/087: alta/edición (422 junto al campo) y baja con `confirm_dialog` |
| `GET /documentos`, `GET /documentos/plantilla/{tipo}`, `GET /documentos/{doc_id}/original` | FR-095..100, BR-003 |
| `POST /documentos/revisar`, `/confirmar`, `/{doc_id}/baja`, `/reintentar` | FR-097, FR-099, FR-101..103, BR-040..042 |
| `GET /simulador`, `POST /simulador/mensaje` | FR-110..113 (solo `ELISEO_DEMO=1`; 404 si no) |
| `GET /casos` | FR-070/071: historial de hasta 20 casos (`requiere_edificio`) |
| `GET /casos/{id}`, `/fotos/{n}`, `POST /vista-previa`, `/decision` | FR-050..064 |
| `GET /configuracion`, `POST /configuracion/codigo-avisos` | FR-105/106 |
| `GET /`, `/bandeja/lista`, `/bandeja/detalle`, `POST /derivaciones/{id}/respuesta\|descartar` | bandeja + corte + detalle |

**Plantillas (`render`)**: contexto común `es_htmx`, `pagina`, `sesion`, `csrf`, `demo`, `seccion`, `toast`, `edificios`, `edificio`, `origen`. Globals `_`, `ngettext`, `lang`, `producto`; filtros `fecha`, `fecha_hora`, `hace`, `decimal4`.

**Componentes clave**
- `chat_bubble(texto, variante="bot", etiqueta=None)` — burbuja del simulador (`vecino` con `--color-inverse-*`, `bot` con `--color-bg`, `administracion` con `--color-persona-*`; sin color de marca, BR-022).
- `stepper(pasos, etiqueta=None, attrs={})` — indicador de pasos (`<ol class="c-stepper">`).
- `alert(mensaje, tipo="info", titulo=None, accion=None)` — admite `{% call alert(...) %}...{% endcall %}`.
- `data_table(columnas, filas=[], variante="estandar", etiqueta=None, fila_plantilla=None, attrs={})` — celdas `"texto"`, `"enlace"`, `"badge"`, `"icono"`, `"campo"`, `"boton"`, `"botones"`.
- `icon_button(icono, etiqueta, href=None, tipo="button", activo=False, attrs={})` — 44 × 44 px (`--tap`).
- `segmented(nombre, opciones, seleccionada=None, etiqueta=None, id_prefijo=None, attrs={})` — selector de radios.
- `confirm_dialog(...)`: `attrs={"data-confirm-dialog": "manual"}` + `button(..., attrs={"data-abre-dialogo": "<id>"})`, con `destructivo=True`, `con_spinner=True` y `hx_target`/`hx_swap` opcionales.

## Conventions & invariants

- BR-011/012: `templates/components/<n>.html` define `{% macro <n>(…) %}`, raíz `c-<n-kebab>`, CSS `static/css/components/<n>.css` con selectores `.c-<n-kebab>…`.
- Páginas: raíz `class="p-<p-kebab>"` + `static/css/pages/<p>.css` (solo disposición). Pages/partials/layouts sin `<button|input|select|textarea>`.
- Sin texto fijo en plantillas: todo por `{{ _("…") }}`, también atributos `aria-label`/`title`/`placeholder`.
- StrictUndefined: claves opcionales de dicts en macros con `.get("clave")`.
- Token nuevo: en `tokens.css` Y en §7.3 de la spec (`test_tokens_css_coincide_con_la_spec`).
- `--color-brand*` solo en `base.css` y `COMPONENTES_CON_MARCA` (`test_reglas.py`).
- Rutas sin SQL; URLs sin teléfonos ni `@`.

## Commands

```bash
cd "/Users/fede/Documents/ITBA/2026/2. Segundo Cuatrimestre/4. 72.79 - Sistemas Multiagente I/8. Eliseo/Untitled/tp-eliseo"

# Tests y catálogo de textos
.venv/bin/pytest tests/web -q                 # capa web (212 passed)
.venv/bin/pytest -q                           # suite completa (497 passed, 1 skipped)
.venv/bin/python -m eliseo.web.i18n           # extraer textos, actualizar el .po y completar msgstr

# Arranque local (puerto 8000; exige ELISEO_SESSION_SECRET >= 32 caracteres)
ELISEO_SESSION_SECRET=$(.venv/bin/python -c "import secrets;print(secrets.token_hex(32))") \
  .venv/bin/uvicorn eliseo.web.app:crear_app --factory --workers 1 --port 8000

# Arranque con Docker (requiere .env con ELISEO_SESSION_SECRET; levanta seed + panel en http://localhost:8000)
docker compose up --build
docker compose --profile bot up --build       # además, el bot de Telegram
```

Fixtures de `tests/web/conftest.py`: `app_web`, `fabrica_clientes`, `cliente`, `cliente_admin`, `post_csrf(c, url, data=None, **kw)`, `ingresar(c, email=None, password=None)`, `datos_sesion(c)`, `registro_urls`, `edificio_en_sesion(c)`, `picker`, `edificios_extra`, `bandeja_demo`, `bandeja_html`, `caso_esperando_decision`.

## Known gaps

- VC-038 (scroll horizontal dentro de la tarjeta con >8 deptos a 375 px sin scroll en el documento): estructura y CSS listos; se verifica con Playwright en la iteración 12.
- VC-080 (recalculación en vivo del total de coeficientes en el navegador sin pedir nada al servidor): probado del lado servidor; verificación real en navegador queda para Playwright en la iteración 12.
- VC-140 (`scripts/verificar_panel.py`, NFR-001 a NFR-010 con Playwright): queda para la iteración 12.
- `docs/panel/` y actualización de `README.md`: quedan para la iteración 12.
- El selector muestra solo el nombre (no la dirección del canvas): `servicio.consorcios` no la trae.
- `app_header` sin avatar con iniciales (VC-131 solo deja violeta en `.c-avatar--selected`).
- Configuración: sin botón de copiar el código (alcanza con `user-select: all`, FR-106).
- El selector necesita JS para abrirse (`app.js`); sin JS la lista queda oculta.
- Sesiones, revisiones pendientes de documentos y conversaciones del simulador en memoria del proceso (D-001, D-017, FR-113); sin favicon.
