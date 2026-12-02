# CONTEXT — panel-web (estado del código)

Última actualización: Iteración 5 (Página del caso — lectura). Rama `feat/panel-web` (el
plan dice `panel-web`; el usuario la creó con otro nombre y hace los commits a mano).

## Current state

- `eliseo/web/` levanta con `uvicorn eliseo.web.app:crear_app --factory`. Hay ingreso, salida, página
  "No existe" (404) y de error (500 con id, 403 de CSRF, 405).
- Edificio activo: guardado en la sesión, validado en cada pedido contra `servicio.consorcios` (BR-002),
  por defecto el primero por nombre (FR-008). Selector `building_picker` en la barra de toda página
  autenticada (sin edificios no se dibuja); `POST /edificio-activo` con las redirecciones de FR-007.
- FR-009: las páginas que dependen del edificio (`/`, `/casos`, `/vecinos`, `/documentos`) muestran solo
  "Bienvenida" si la administración no tiene edificios.
- `/edificios`: una tarjeta por edificio (nombre, dirección, unidades, vecinos, miniatura compacta) con
  "Nuevo edificio". `/edificios/{id}`: provisoria (nombre, dirección y "En construcción"), activa su
  edificio (FR-011). `/edificios/nuevo`: "En construcción".
- `/configuracion`: estado del chat de avisos, "Vincular chat de avisos"/"Cambiar de chat" que genera el
  código y muestra `/admin <código>` (HTMX o página entera), datos de la cuenta y "Cerrar sesión".
- `/` es la bandeja real con el corte del edificio (FR-020 a FR-044): franja de resumen con un
  `filter_tile` por grupo, lista con refresco de 30 s, corte del edificio interactivo (`building_elevation`
  completa con `unit_cell`, `legend`, huecos, PB, prioridad/contador, unidad de arriba y scroll horizontal
  dentro de la tarjeta) y detalle (derivación con responder/descartar, caso por aprobar, incompleto y
  unidad sin elementos con `sel=unidad-<unidad_id>`). `servicio.Item` tiene `unidad_id` (§7.4).
- `/casos/{id}` (FR-050 a FR-055, FR-064) y `/casos/{id}/fotos/{n}`: activa el edificio del caso (FR-011),
  muestra encabezado (`case_header`), reclamo con miniaturas de fotos (`photo_strip`), dictamen completo
  marcado con "Escrito por la IA · revisalo antes de aprobar" (FR-053), hipótesis con citas desplegables
  `<details>` (`verificada`/`rechazada`, FR-054), estado sin dictamen (FR-052), tarjeta Ubicación con
  corte reducido de la columna (FR-055) y registro de decisiones, pedidos y precedente (FR-064). Si
  `esperando_decision`, `#caso-decision` muestra un placeholder para la iteración 6.
- Provisorias ("En construcción", ya con FR-009): `/casos` (7), `/vecinos` (8), `/documentos` (9).
- Componentes: `alert`, `app_header`, `avatar`, `badge`, `brand_panel`, `breadcrumbs`, `building_card`,
  `building_elevation` (`compact`, `compact` + `columna`, `completa`), `building_picker`, `button`, `card`,
  `case_header`, `citation`, `code_box`, `definition_list`, `detail_header`, `empty_state`, `field`,
  `filter_tile`, `hidden_field`, `hypothesis_card`, `icon`, `icon_button`, `inbox_row`, `legend`,
  `message_box`, `nav_pills`, `photo_strip`, `section_header`, `spinner`, `status_header`, `summary_band`,
  `toast`, `unit_cell`.
- Tokens = canvas; `tokens.css` y la spec §7.3 (v0.7) coinciden y un test lo verifica (D-007, D-010,
  D-013, D-014).
- Streamlit (`eliseo/panel/app.py`) sigue intacto.
- `tests/web`: 146 passed, 1 skipped (VC-125 c).

## File map

```
babel.cfg                         extracción de textos (python: eliseo/web/**.py, jinja2: templates/**.html)
eliseo/web/
  app.py                          crear_app(): middlewares, handlers (SinSesion, CsrfInvalido, SinEdificio,
                                  servicio.NoEncontrado→404, HTTP), Jinja, estáticos, routers
  sesion.py                       cookie, SesionesAbiertas, sesion_actual, edificio activo, CSRF, toasts
  i18n.py                         Babel es_AR: _, ngettext, filtros, compilar/cargar catálogo; CLI de mantenimiento
  plantillas.py                   entorno Jinja y render() (agrega edificios/edificio/origen para la barra)
  corte.py                        grilla(unidades), grilla_columna(unidades, uid), etiqueta_piso(), leyenda(), grilla_bandeja(...)
  bandeja.py                      presentación de la bandeja: armar() → Vista, url(), clave(), clave_unidad(), ESTADOS
  rutas/ingreso.py                GET/POST /ingreso, POST /salir
  rutas/inicio.py                 bandeja: GET /, /bandeja/lista, /bandeja/detalle; POST /derivaciones/{id}/respuesta|descartar
  rutas/casos.py                  GET /casos/{id}, GET /casos/{id}/fotos/{n}
  rutas/edificios.py              POST /edificio-activo, GET /edificios, /edificios/nuevo, /edificios/{id}
  rutas/configuracion.py          GET /configuracion, POST /configuracion/codigo-avisos
  rutas/provisorias.py            GET /casos, /vecinos, /documentos "En construcción" (cada iteración saca la suya)
  templates/layouts/{_head,publico,app}.html
  templates/components/*.html     un macro por archivo (ver Public interfaces)
  templates/pages/                ingreso, error, bandeja, caso, bienvenida, en_construccion,
                                  edificios, edificio (provisoria), configuracion
  templates/partials/codigo_avisos.html   bloque #codigo-avisos (respuesta HTMX de FR-106)
  templates/partials/bandeja_{resumen,filas,corte,lista,seleccion,detalle}.html,
                     detalle_{derivacion,caso,incompleto,unidad,vacio,sin_eleccion}.html
  static/css/tokens.css           variables §7.3 (único :root)
  static/css/base.css             @font-face, reset, foco, .u-sr-only, armazón .l-app/.l-publico, reduced-motion
  static/css/components/*.css     un CSS por componente; components.css GENERADO (gitignored)
  static/css/pages/*.css          uno por página (solo disposición)
  static/js/htmx.min.js           htmx 2.0.7
  static/js/app.js                responseHandling (422), X-CSRF-Token, toasts, abrir/cerrar building_picker
  static/fonts/                   Plus Jakarta Sans 400/500/600/700, JetBrains Mono 400/500 + OFL
  locales/es_AR/LC_MESSAGES/messages.po
tests/web/
  conftest.py                     fixtures (ver Commands) + registro de URLs (VC-124) + edificios_extra + bandeja_demo + caso_esperando_decision
  test_ingreso.py  test_errores.py  test_reglas.py  test_cookie.py      (iteración 1)
  test_edificio_activo.py         VC-006..011 (+ destino_tras_cambio, CSRF, HTMX)
  test_edificios_lista.py         VC-075, VC-076 (+ corte.grilla)
  test_configuracion.py           VC-105, VC-106 (+ VC-137 Cerrar sesión)
  test_bandeja.py                 VC-020..027 (+ Item.unidad_id, BR-003 de fragmentos)
  test_detalle_bandeja.py         VC-040..044 (+ VC-010 derivaciones, VC-123, VC-136)
  test_corte.py                   VC-030..037 (+ VC-025 celda selected, OOB, estructura >8 deptos)
  test_caso.py                    VC-050..055, VC-064 (+ VC-010/011 casos/fotos, BR-003, placeholder decisión)
```

## Public interfaces

**Sesión y edificio activo (`eliseo/web/sesion.py`)**
- `sesion_actual(request) -> cuentas.Sesion` — dependencia de toda ruta autenticada (relee la cuenta,
  renueva la cookie, deja `request.state.sesion`; sin sesión → 303 `/ingreso` o 204 + `HX-Redirect`).
  `Sesion` = `admin_id, administracion_id, administracion, email, nombre`. `sesion_opcional(request)`.
- `edificio_activo(request, sesion=Depends(sesion_actual)) -> str | None` — dependencia: el `consorcio_id`
  activo (clave de sesión `"edificio"`), validado contra `servicio.consorcios`; si falta o no vale, el
  primero por nombre; `None` sin edificios. Deja `request.state.edificio` y `request.state.edificios`.
- `requiere_edificio(consorcio_id=Depends(edificio_activo)) -> str` — **así declara una página que depende
  del edificio (FR-009)**: `consorcio_id: str = Depends(requiere_edificio)`. Sin edificios lanza
  `SinEdificio` y la app dibuja `pages/bienvenida.html` (200; fragmento con HTMX).
- `edificios(request, sesion) -> list[dict]` — `servicio.consorcios` una vez por pedido (cache en state).
- `activar_edificio(request, sesion, consorcio_id) -> str` — lo deja activo o `HTTPException(404)`.
- `activar_edificio_de(request, sesion, recurso) -> str` — FR-011; `recurso`: objeto con `.consorcio_id`
  (`Caso`), dict con `"consorcio_id"` (`padron.consorcio`) o el id. Llamarlo DESPUÉS de leer el recurso
  con el servicio (que da `NoEncontrado` → 404 si es ajeno).
- `destino_tras_cambio(origen, consorcio_id) -> str` — FR-007: `/casos/{n}` → `/`; `/edificios/{id}` (no
  `nuevo`) → `/edificios/<elegido>`; otra ruta del panel → ella misma sin query; externa → `/`.
- `token_csrf`, `verificar_csrf` (global; `POST_SIN_CSRF = {"/ingreso", "/vecinos/seleccion"}`),
  `disparar_toast(response, mensaje)` (`HX-Trigger: {"toast": {"mensaje": …}}`), `toast_despues(request, m)`,
  `es_htmx`, `iniciar`, `cerrar`; constantes `COOKIE`, `DURACION`, `CLAVE_EDIFICIO`.

**App (`eliseo/web/app.py`)**: `crear_app()`; ruta nueva = módulo en `rutas/` con `router = APIRouter()` y
sumarlo a la tupla `(ingreso, inicio, casos, edificios, configuracion, provisorias)`. `servicio.NoEncontrado`
que escape de una ruta → 404 "No existe" (no hace falta capturarlo). Las páginas de error fijan `origen="/"`.

**Rutas**
| Ruta | Hace |
|---|---|
| `POST /edificio-activo` (campos `consorcio_id`, `origen`, CSRF) | FR-007: 303 al destino, o 204 + `HX-Redirect`; ajeno → 404 sin cambiar |
| `GET /edificios` | FR-075/076 (no requiere edificio) |
| `GET /edificios/nuevo` | provisoria "En construcción" (iteración 7) |
| `GET /edificios/{consorcio_id}` | provisoria; `padron.consorcio` + `activar_edificio_de` (FR-010, FR-011) |
| `GET /configuracion`, `POST /configuracion/codigo-avisos` | FR-105/106; con HTMX devuelve `partials/codigo_avisos.html` |
| `GET /`, `/bandeja/lista`, `/bandeja/detalle` | bandeja + corte + detalle (`requiere_edificio`) |
| `POST /derivaciones/{id}/respuesta`, `/descartar` | responder/descartar derivación |
| `GET /casos/{caso_id}`, `GET /casos/{caso_id}/fotos/{indice}` | caso completo (FR-011, FR-050..055, FR-064) y fotos en disco (FR-051) |
| `GET /casos`, `/vecinos`, `/documentos` | provisorias con `requiere_edificio` |

**Bandeja y corte (`eliseo/web/bandeja.py`, `eliseo/web/corte.py`)**
- `sel`: `<tipo>-<id>` (`caso`, `derivacion`) o `unidad-<unidad_id>` (`bandeja.PATRON_SEL`,
  `bandeja.PATRON_SEL_UNIDAD`, `bandeja.clave`, `bandeja.clave_unidad`).
- `bandeja.armar(grupos, grupo, sel, unidades) -> Vista`.
- `corte.grilla(unidades: list[dict]) -> dict` — `{"deptos": [...], "filas": [{"piso": int, "celdas": [unidad|None]}]}`.
- `corte.grilla_columna(unidades, unidad_id) -> dict | None` — FR-055: columna del mismo depto, hasta 2 pisos
  arriba y 1 abajo, enriquecida con `con_etiquetas=True`, `depto`, `actual`, `arriba` y `selected`/`arriba` por celda.
- `corte.grilla_bandeja(unidades, vecinos, grupos, *, grupo_activo=None, elegido=None, unidad_elegida=None) -> dict`.
- `corte.leyenda() -> list[dict]`.
- Ids HTMX en `/`: `#bandeja`, `#bandeja-resumen`, `#bandeja-filas`, `#bandeja-corte`, `#bandeja-detalle`.
- Id HTMX en `/casos/{id}`: `#caso-decision` (contenedor del panel de decisión / registro en `pages/caso.html`).

**Plantillas (`render`)**: contexto común `es_htmx`, `pagina`, `sesion`, `csrf`, `demo`, `seccion`, `toast`,
`edificios`, `edificio`, `origen` (= `request.url.path`). Globals `_`, `ngettext`, `lang`, `producto`;
filtros `fecha`, `fecha_hora`, `hace`, `decimal4`.

**Componentes (macro = archivo; textos ya traducidos)**
- `icon(nombre, etiqueta=None, tamano=20)` — marca, edificio, engranaje, salir, info, alerta, error, ok,
  cerrar, construccion, buscar, selector, enviar.
- `button`, `card`, `section_header`, `building_picker`, `legend`, `badge`, `avatar`, `filter_tile`,
  `summary_band`, `inbox_row`, `detail_header`, `building_card`, `definition_list`, `code_box`,
  `status_header`, `field`, `hidden_field`, `alert`, `toast`, `spinner`, `empty_state`, `brand_panel`,
  `nav_pills`, `icon_button`, `app_header`.
- `building_elevation(grilla, variante="compact"|"completa", etiqueta=None)` — `compact`: miniatura neutra
  o columna con etiquetas si `grilla.get("con_etiquetas")` (FR-055); `completa`: corte interactivo de la bandeja.
- `unit_cell(etiqueta, subtitulo=None, estado="vacia", cantidad=0, selected=False, arriba=False, href=None, aria_label=None, attrs={})` — `<a>` con `href`, `<div>` estático sin `href`.
- `breadcrumbs(items, etiqueta=None)` — lista de `(texto, href)` (`href=None` en el último).
- `citation(ref, texto, variante="verificada"|"rechazada", resumen=None, motivo=None)` — `<details>` con ícono ok/error.
- `hypothesis_card(hipotesis, citas)` — cabecera + badge responsable + descripción + `citation`s + A favor/En contra + Lo confirmaría.
- `case_header(unidad, titulo, estado_texto, estado_variante, vecino_nombre, vecino_telefono=None)`.
- `message_box(texto=None, etiqueta=None, items=None, cita=False)`.
- `photo_strip(fotos)` — lista de `{url, alt}`.

## Conventions & invariants

- BR-011/012: `templates/components/<n>.html` define `{% macro <n>(…) %}`, raíz `c-<n-kebab>`, CSS
  `static/css/components/<n>.css` con selectores `.c-<n-kebab>…`. Estados HTMX: `.c-x.htmx-request`.
- Páginas: raíz `class="p-<p-kebab>"` + `static/css/pages/<p>.css` (solo disposición). Pages/partials/
  layouts sin `<button|input|select|textarea>`. Texto que necesita color/tipografía → un componente.
- Sin texto fijo en plantillas: todo por `{{ _("…") }}`, también los literales pasados a macros.
- StrictUndefined: claves opcionales de dicts en macros con `.get("clave")`.
- Elementos con `display` propio que usan `hidden`: agregar `.x[hidden] { display: none; }`.
- Token nuevo: en `tokens.css` Y en §7.3 de la spec (`test_tokens_css_coincide_con_la_spec`).
- CSS fuera de tokens: colores, font-size, padding/margin/gap/radius solo `var(--…)`, `0`, `%`, `auto`.
  Variables locales de componente por `style="--x: …"` permitidas (D-006).
- `--color-brand*` solo en base.css y `COMPONENTES_CON_MARCA` (`test_reglas.py`).
- Rutas sin SQL; URLs sin teléfonos ni `@`; rutas que llaman a la base son `def` salvo `await request.form()`.

## Commands

```bash
cd "/Users/fede/Documents/ITBA/2026/2. Segundo Cuatrimestre/4. 72.79 - Sistemas Multiagente I/8. Eliseo/Untitled/tp-eliseo"
.venv/bin/pytest tests/web -q                 # capa web
.venv/bin/pytest -q                           # suite completa
.venv/bin/python -m eliseo.web.i18n           # extraer textos, actualizar el .po y completar msgstr
# Levantar con una base descartable (no toca data/):
export ELISEO_DB_URL= SUPABASE_URL= ELISEO_DB_PATH=/tmp/panel/eliseo.db ELISEO_CHECKPOINT_DB=/tmp/panel/grafos.db ELISEO_ARCHIVOS_DIR=/tmp/panel/archivos
.venv/bin/python -c "import os; from scripts.seed_db import seed; seed(os.environ['ELISEO_DB_PATH'], reset=True)"
ELISEO_SESSION_SECRET=$(.venv/bin/python -c "import secrets;print(secrets.token_hex(32))") \
  .venv/bin/uvicorn eliseo.web.app:crear_app --factory --workers 1 --port 8765
```

Fixtures de `tests/web/conftest.py`: `app_web`, `fabrica_clientes`, `cliente`, `cliente_admin`,
`post_csrf(c, url, data=None, **kw)`, `ingresar(c, email=None, password=None)`, `datos_sesion(c)`,
`registro_urls`, `edificio_en_sesion(c)`, `picker`, `edificios_extra`, `bandeja_demo`, `bandeja_html`,
`caso_esperando_decision`.

**Datos sembrados por `edificios_extra`**: `ACOYTE` (`ACOYTE-455`, 1°A/1°B/2°A, Inés Acosta en 1°A),
`CORRIENTES` (`CORRIENTES-1200`, pisos 1–4 × A, B; Bruno Cáceres 4°B, Carla Díaz 3°A, caso `CASO_CORRIENTES`),
`RIVADAVIA` (`R4520`, 12 unidades, 12 vecinos), `AVENIDA` (`AVENIDA-DE-MAYO-900`, Pereyra),
`CUENTA_PEREYRA`, `CUENTA_VACIA`. Con `edificios_extra`, el primero por nombre de Méndez es Acoyte 455;
sin ella, Rivadavia 4520.

## Known gaps

- Panel "Tu decisión" en `/casos/{id}` cuando `esperando_decision`: hoy es una `card` dentro de
  `#caso-decision` con el texto "Decisión: en la iteración 6"; lo reemplaza la iteración 6.
- VC-038 (scroll horizontal dentro de la tarjeta con >8 deptos a 375 px sin scroll en el documento): la
  estructura y el CSS están listos; se verifica con Playwright en la iteración 12.
- VC-011: probado con `/edificios/{id}` y `/casos/{id}` real; "/vecinos lista sus vecinos" se verifica
  hoy solo por el selector (iteración 8).
- VC-010: hoy edificios, `POST /edificio-activo`, derivaciones, casos y fotos; documentos en la iteración 9.
- VC-115/VC-116 siguen con la ruta de prueba; pasar a `GET /edificios/{id}` (iteración 7).
- VC-125 (c) en skip hasta la iteración 11.
- El selector muestra solo el nombre (no la dirección del canvas): `servicio.consorcios` no la trae.
- `app_header` sin avatar con iniciales (VC-131 solo deja violeta en `.c-avatar--selected`).
- VC-139: probado con responder sin HTMX (303 → `/`); se vuelve a probar con "crear edificio" (iteración 7).
- VC-137: falta "Dar de baja" (iteraciones 7–9).
- Configuración: sin botón de copiar el código (alcanza con user-select: all, FR-106).
- El selector necesita JS para abrirse (app.js); sin JS la lista queda oculta.
- Fechas de la base (texto UTC) se muestran tal cual con `fecha`/`fecha_hora`; `hace` las toma como UTC.
- Sesiones en memoria (D-001); sin favicon.
