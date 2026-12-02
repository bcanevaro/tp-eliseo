# CONTEXT — panel-web (estado del código)

Última actualización: Iteración 3 (Bandeja: lista, filtros, detalle y respuestas). Rama
`feat/panel-web` (el plan dice `panel-web`; el usuario la creó con otro nombre y hace los commits a mano).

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
- `/` es la bandeja real (FR-020 a FR-029, FR-040 a FR-044): franja de resumen con un `filter_tile` por grupo,
  lista con refresco de 30 s, hueco del corte (tarjeta con el nombre del edificio, iteración 4) y detalle
  con responder/descartar derivaciones. `servicio.Item` tiene `unidad_id` (§7.4).
- Provisorias ("En construcción", ya con FR-009): `/casos` (7),
  `/vecinos` (8), `/documentos` (9).
- Componentes: `alert`, `app_header`, `brand_panel`, `building_card`, `building_elevation` (solo
  `compact`), `building_picker`, `button`, `card`, `code_box`, `definition_list`, `empty_state`, `field`,
  `hidden_field`, `icon`, `icon_button`, `nav_pills`, `section_header`, `spinner`, `status_header`, `toast`,
  y desde la iteración 3 `avatar`, `badge`, `detail_header`, `filter_tile`, `inbox_row`, `summary_band`.
- Tokens = canvas; `tokens.css` y la spec §7.3 (v0.6) coinciden y un test lo verifica (D-007, D-010).
- Streamlit (`eliseo/panel/app.py`) sigue intacto.
- `tests/web`: 127 passed, 1 skipped (VC-125 c). Suite completa no corrida en la iteración 3 (pedido del usuario).

## File map

```
babel.cfg                         extracción de textos (python: eliseo/web/**.py, jinja2: templates/**.html)
eliseo/web/
  app.py                          crear_app(): middlewares, handlers (SinSesion, CsrfInvalido, SinEdificio,
                                  servicio.NoEncontrado→404, HTTP), Jinja, estáticos, routers
  sesion.py                       cookie, SesionesAbiertas, sesion_actual, edificio activo, CSRF, toasts
  i18n.py                         Babel es_AR: _, ngettext, filtros, compilar/cargar catálogo; CLI de mantenimiento
  plantillas.py                   entorno Jinja y render() (agrega edificios/edificio/origen para la barra)
  corte.py                        grilla(unidades): pisos × deptos para building_elevation (iteración 4 la extiende)
  bandeja.py                      presentación de la bandeja: armar() → Vista, url(), clave(), ESTADOS, etiquetas
  rutas/ingreso.py                GET/POST /ingreso, POST /salir
  rutas/inicio.py                 bandeja: GET /, /bandeja/lista, /bandeja/detalle; POST /derivaciones/{id}/respuesta|descartar
  rutas/edificios.py              POST /edificio-activo, GET /edificios, /edificios/nuevo, /edificios/{id}
  rutas/configuracion.py          GET /configuracion, POST /configuracion/codigo-avisos
  rutas/provisorias.py            GET /casos, /vecinos, /documentos "En construcción" (cada iteración saca la suya)
  templates/layouts/{_head,publico,app}.html
  templates/components/*.html     un macro por archivo (ver Public interfaces)
  templates/pages/                ingreso, error, bandeja (provisoria), bienvenida, en_construccion,
                                  edificios, edificio (provisoria), configuracion
  templates/partials/codigo_avisos.html   bloque #codigo-avisos (respuesta HTMX de FR-106)
  templates/partials/bandeja_{resumen,filas,lista,seleccion,detalle}.html, detalle_{derivacion,caso,incompleto,
                                  vacio,sin_eleccion}.html   fragmentos de la bandeja (ver Public interfaces)
  static/css/tokens.css           variables §7.3 (único :root)
  static/css/base.css             @font-face, reset, foco, .u-sr-only, armazón .l-app/.l-publico, reduced-motion
  static/css/components/*.css     un CSS por componente; components.css GENERADO (gitignored)
  static/css/pages/*.css          uno por página (solo disposición)
  static/js/htmx.min.js           htmx 2.0.7
  static/js/app.js                responseHandling (422), X-CSRF-Token, toasts, abrir/cerrar building_picker
  static/fonts/                   Plus Jakarta Sans 400/500/600/700, JetBrains Mono 400/500 + OFL
  locales/es_AR/LC_MESSAGES/messages.po
tests/web/
  conftest.py                     fixtures (ver Commands) + registro de URLs (VC-124) + edificios_extra
  test_ingreso.py  test_errores.py  test_reglas.py  test_cookie.py      (iteración 1)
  test_edificio_activo.py         VC-006..011 (+ destino_tras_cambio, CSRF, HTMX)
  test_edificios_lista.py         VC-075, VC-076 (+ corte.grilla)
  test_configuracion.py           VC-105, VC-106 (+ VC-137 Cerrar sesión)
  test_bandeja.py                 VC-020..027 (+ Item.unidad_id, BR-003 de fragmentos)
  test_detalle_bandeja.py         VC-040..044 (+ VC-010 derivaciones, VC-123, VC-136)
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
sumarlo a la tupla `(ingreso, inicio, edificios, configuracion, provisorias)`. `servicio.NoEncontrado` que
escape de una ruta → 404 "No existe" (no hace falta capturarlo). Las páginas de error fijan `origen="/"`.

**Rutas**
| Ruta | Hace |
|---|---|
| `POST /edificio-activo` (campos `consorcio_id`, `origen`, CSRF) | FR-007: 303 al destino, o 204 + `HX-Redirect`; ajeno → 404 sin cambiar |
| `GET /edificios` | FR-075/076 (no requiere edificio) |
| `GET /edificios/nuevo` | provisoria "En construcción" (iteración 7) |
| `GET /edificios/{consorcio_id}` | provisoria; `padron.consorcio` + `activar_edificio_de` (FR-010, FR-011) |
| `GET /configuracion`, `POST /configuracion/codigo-avisos` | FR-105/106; con HTMX devuelve `partials/codigo_avisos.html` |
| `GET /`, `/casos`, `/vecinos`, `/documentos` | provisorias con `requiere_edificio` |

**Bandeja (iteración 3)**
- `sel=<tipo>-<id>` con tipo `caso` | `derivacion` (= `Item.tipo`); `bandeja.PATRON_SEL`. Sin `sel` → primer
  elemento visible (FR-029); `sel` que sigue en la bandeja (cualquier grupo) → elegido (FR-028); `sel` que ya no
  está o mal formada → ninguno ("Elegí un elemento de la bandeja."). Bandeja/filtro vacío → "Nada pendiente".
- `bandeja.armar(grupos, grupo, sel, unidades) -> Vista` (`grupo`, `sel`, `sel_pedida`, `elegido=(grupo, Item)`,
  `filas`, `filtros`, `total`, `urgencias`, `url_lista`, `url_pagina`); `bandeja.url(grupo, sel, base)`;
  `bandeja.ESTADOS` grupo → variante (urgente, pendiente, consulta, persona, incompleto); prioridad del corte =
  `bandeja.grupos_en_orden()` (orden de `servicio.GRUPOS`). Cada fila/`Item` → unidad por `Item.unidad_id`
  (None si la derivación no tiene unidad: avatar "—").
- Rutas: `GET /?grupo&sel` (HTMX: solo `#bandeja`); `GET /bandeja/lista` (filas + `#bandeja-resumen` OOB) y
  `GET /bandeja/detalle` (`#bandeja-detalle` + filas OOB innerHTML), ambos 303 a `/?…` sin HTMX;
  `POST /derivaciones/{id}/respuesta` (campos `texto`, `grupo`) y `/descartar` (`grupo`): con HTMX devuelven
  filas + resumen y detalle OOB, `HX-Trigger` toast y `HX-Push-Url`; sin HTMX 303 + toast de un solo uso.
  Texto vacío → 422 (`HX-Retarget: #bandeja-detalle`). Ajena/inexistente → 404.
- Ids que HTMX reemplaza: `#bandeja` (página), `#bandeja-resumen` (franja + aviso FR-025), `#bandeja-filas`
  (innerHTML; contiene el disparador `.p-bandeja__refresco` de 30 s), `#bandeja-detalle` (outerHTML),
  `#bandeja-corte` (hueco del corte: card flush + section_header panel con el nombre; la iteración 4 lo llena).
- Componentes: `badge(texto, variante="neutral", tamano="sm"|"md")`; `avatar(texto, estado="neutral",
  selected=False, tamano="md"(40)|"lg"(48), etiqueta=None)` (violeta solo en `--selected`);
  `filter_tile(etiqueta, cantidad, href, activo, attrs)`; `summary_band(saludo, titular, bajada, filtros,
  etiqueta_filtros, attrs_filtro)`; `inbox_row(titulo, texto, hace, etiqueta, estado, avatar, href, selected,
  cita, attrs)`; `detail_header(avatar, estado, titulo, subtitulo, etiqueta, texto, cita)`. Cambios: `alert(…,
  accion={texto, href})`, `card(…, llena=True, id=None)`, `section_header(tamano="panel")`, textarea con
  `--radius-inner`. app.js: `[data-habilita-envio]` habilita `[data-envio]` del mismo form.

**Plantillas (`render`)**: contexto común `es_htmx`, `pagina`, `sesion`, `csrf`, `demo`, `seccion`, `toast`,
`edificios`, `edificio`, `origen` (= `request.url.path`). Globals `_`, `ngettext`, `lang`, `producto`;
filtros `fecha`, `fecha_hora`, `hace`, `decimal4`.

**Componentes (macro = archivo; textos ya traducidos)**
- `icon(nombre, etiqueta=None, tamano=20)` — marca, edificio, engranaje, salir, info, alerta, error, ok,
  cerrar, construccion, buscar, selector, enviar.
- `button(texto, variante, href, tipo, icono, ancho_completo, con_spinner, deshabilitado, nombre, valor, attrs)`.
- `card(variante="padded"|"flush", etiqueta=None, tag="section", xl=False, href=None)` — con `href` es un
  `<a>` (`c-card--link`, sombra al pasar, alto 100%).
- `section_header(titulo, bajada=None, nivel=1, tamano="page"|"display"|"card", accion=None)` — `accion`:
  `{"texto", "href", "variante"?}` (button a la derecha).
- `building_picker(edificios, activo, origen, csrf, titulo)` — `<button aria-haspopup="listbox">` + form
  oculto `#selector-edificio` (POST /edificio-activo) con opciones `role="option"` `aria-selected`;
  app.js lo abre/cierra (Escape devuelve el foco, clic fuera). Lo dibuja `app_header`.
- `building_elevation(grilla, variante="compact", etiqueta=None)` — `grilla` de `corte.grilla()`:
  `{"deptos": [...], "filas": [{"piso": int, "celdas": [unidad|None]}]}` (pisos de mayor a menor). Compact:
  `style="--columnas: N"`, un `__piso` por posición (`__piso--hueco` si None), `aria-hidden` salvo `etiqueta`.
  **Iteración 4:** agregar la rama `variante == "completa"` (filas con etiqueta, `unit_cell`, `legend`)
  sin tocar la compacta; los dicts de `celdas` pueden ganar claves.
- `building_card(nombre, direccion, detalle, grilla, href)`; `definition_list(items, etiqueta=None)` (pares
  `(término, valor)`; vacío → "—"); `code_box(texto, ayuda=None, id=None)` (user-select: all);
  `status_header(titulo, texto=None, icono="info", tono="ok"|"neutral", nota=None)`.
- `field`, `hidden_field`, `alert`, `toast`, `spinner`, `empty_state(titulo, texto, icono, accion)`,
  `brand_panel`, `nav_pills`, `icon_button`, `app_header(sesion, csrf, seccion, demo, edificios, edificio, origen)`.

## Conventions & invariants

- BR-011/012: `templates/components/<n>.html` define `{% macro <n>(…) %}`, raíz `c-<n-kebab>`, CSS
  `static/css/components/<n>.css` con selectores `.c-<n-kebab>…`. Estados HTMX: `.c-x.htmx-request`.
- Páginas: raíz `class="p-<p-kebab>"` + `static/css/pages/<p>.css` (solo disposición). Pages/partials/
  layouts sin `<button|input|select|textarea>`. Texto que necesita color/tipografía → un componente.
- Sin texto fijo en plantillas: todo por `{{ _("…") }}`, también los literales pasados a macros.
- StrictUndefined: claves opcionales de dicts en macros con `.get("clave")`.
- Elementos con `display` propio que usan `hidden`: agregar `.x[hidden] { display: none; }`.
- Token nuevo: en `tokens.css` Y en §7.3 de la spec (test_tokens_css_coincide_con_la_spec).
- CSS fuera de tokens: colores, font-size, padding/margin/gap/radius solo `var(--…)`, `0`, `%`, `auto`.
  Variables locales de componente por `style="--x: …"` permitidas (D-006).
- `--color-brand*` solo en base.css y `COMPONENTES_CON_MARCA` (test_reglas.py).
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
`registro_urls`, `edificio_en_sesion(c)`, `picker` (= `(picker_actual(html), picker_opciones(html))`).
Además `db_path` y `conn` de `tests/conftest.py`. Ruta de prueba: `app_web.add_api_route("/_prueba/...", fn)`.

**Datos sembrados por `edificios_extra`** (pedir la fixture; devuelve un dict):
| Clave | Valor |
|---|---|
| `ACOYTE` | `ACOYTE-455` "Consorcio Acoyte 455", "Acoyte 455, CABA": 1°A, 1°B, 2°A (falta 2°B); vecino Inés Acosta en 1°A (+5491166660001) |
| `CORRIENTES` | `CORRIENTES-1200` "Consorcio Corrientes 1200", "Av. Corrientes 1200, CABA": pisos 1–4 × A, B; vecinos Bruno Cáceres 4°B, Carla Díaz 3°A |
| `CASO_CORRIENTES` | id del caso (en su estado inicial) de `CORRIENTES-1200-4B` |
| `RIVADAVIA` | `R4520` (de la siembra de demo: 12 unidades, 12 vecinos) |
| `AVENIDA` | `AVENIDA-DE-MAYO-900` de la "Administración Pereyra" (1 unidad) |
| `CUENTA_PEREYRA` | `("pereyra@eliseo.test", "clave-pereyra-1")` |
| `CUENTA_VACIA` | `("vacia@eliseo.test", "clave-vacia-1")`, "Administración Vacía" sin edificios |
Con la fixture, el primero por nombre de la Administración Méndez es Acoyte 455; sin ella, Rivadavia 4520.

## Known gaps

- VC-011: probado con `/edificios/{id}` y con una ruta de prueba que lee el `Caso`; con `/casos/{id}` real
  en la iteración 5. "/vecinos lista sus vecinos" se verifica hoy solo por el selector (iteración 8).
- VC-010: hoy solo para edificios y `POST /edificio-activo`; casos, derivaciones, documentos y fotos en
  sus iteraciones.
- VC-115/VC-116 siguen con la ruta de prueba; ya existe `GET /edificios/{id}` con `padron.consorcio`, así
  que el test puede pasar a esa ruta (plan: iteración 7).
- VC-125 (c) en skip hasta la iteración 11.
- El selector muestra solo el nombre (no la dirección del canvas): `servicio.consorcios` no la trae.
- `app_header` sin avatar con iniciales: el canvas lo pinta con `#e6dcfd`/brand y VC-131 solo deja violeta en
  `.c-avatar--selected`; queda pendiente (no está en el scope de la iteración 3).
- VC-025: falta la parte "la celda de su unidad tiene `selected`" (corte, iteración 4).
- VC-139: se probó con responder sin HTMX (303 → `/`); se vuelve a probar con "crear edificio" (iteración 7).
- VC-137: falta "Dar de baja" (iteraciones 7–9).
- "Revisar y decidir"/"Ver el caso" llevan a `/casos/{id}`, que da 404 hasta la iteración 5.
- Sin capturas de pantalla ni suite completa en la iteración 3 (pedido del usuario).
- Configuración: sin botón de copiar el código (alcanza con user-select: all, FR-106).
- El selector necesita JS para abrirse (app.js); sin JS la lista queda oculta.
- Fechas de la base (texto UTC) se muestran tal cual con `fecha`/`fecha_hora`; `hace` las toma como UTC.
- Sesiones en memoria (D-001); sin favicon.
