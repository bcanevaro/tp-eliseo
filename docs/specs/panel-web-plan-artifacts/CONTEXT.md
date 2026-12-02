# CONTEXT — panel-web (estado del código)

Última actualización: Iteración 1 (Fundaciones). Rama `feat/panel-web` (el plan dice `panel-web`;
el usuario la creó con otro nombre y hace los commits a mano).

## Current state

- `eliseo/web/` existe y levanta con `uvicorn eliseo.web.app:crear_app --factory`. Hay ingreso
  (`GET/POST /ingreso`), salida (`POST /salir`), un `GET /` provisorio ("En construcción"), página
  "No existe" (404) y página de error (500 con id, 403 de CSRF, 405).
- Sesión en cookie firmada + registro en memoria de sesiones abiertas; CSRF en todo POST; toasts
  por `HX-Trigger` o después de una redirección; Babel `es_AR`; `components.css` y el `.mo` se
  generan al arrancar.
- Componentes: `alert`, `app_header`, `brand_panel`, `button`, `card`, `empty_state`, `field`,
  `hidden_field`, `icon`, `icon_button`, `nav_pills`, `section_header`, `spinner`, `toast`.
- `app_header` todavía no tiene selector de edificio (hueco `data-hueco="building_picker"`).
- Streamlit (`eliseo/panel/app.py`) sigue intacto y funcionando en paralelo.
- Los tokens siguen exactamente al canvas; `tokens.css` y la spec §7.3 (v0.4) tienen las mismas
  variables y un test lo verifica (D-007).
- `pytest -q`: 352 passed, 2 skipped (incluye `tests/web`: 57 passed, 1 skipped = VC-125 (c)).

## File map

```
babel.cfg                         extracción de textos (python: eliseo/web/**.py, jinja2: templates/**.html)
eliseo/web/
  app.py                          crear_app(): middlewares, handlers de error, Jinja, estáticos, routers
  sesion.py                       cookie (SesionMiddleware), SesionesAbiertas, sesion_actual, CSRF, toasts
  i18n.py                         Babel es_AR: _, ngettext, filtros, compilar/cargar catálogo; CLI de mantenimiento
  plantillas.py                   entorno Jinja (i18n + filtros + globals) y render()
  rutas/ingreso.py                GET/POST /ingreso, POST /salir
  rutas/inicio.py                 GET / provisorio (pages/bandeja.html); la iteración 3 lo reemplaza
  templates/layouts/_head.html    metas + los 4 CSS (BR-023) + htmx.min.js + app.js (include)
  templates/layouts/publico.html  documento sin sesión (body.l-publico)
  templates/layouts/app.html      documento con sesión: app_header, main.l-app__main, región de toasts
  templates/components/*.html     un macro por archivo (ver Public interfaces)
  templates/pages/ingreso.html    p-ingreso (brand_panel + card con el formulario)
  templates/pages/error.html      p-error; extiende app.html si hay sesión, publico.html si no
  templates/pages/bandeja.html    p-bandeja provisoria (empty_state "En construcción")
  templates/partials/             vacío (.gitkeep)
  static/css/tokens.css           variables §7.3 (único :root; = tabla de la spec, lo verifica test_reglas)
  static/css/base.css             @font-face, reset, foco, .u-sr-only, armazón .l-app/.l-publico, reduced-motion
  static/css/components/*.css     un CSS por componente
  static/css/components.css       GENERADO al arrancar (gitignored)
  static/css/pages/{ingreso,error,bandeja}.css
  static/js/htmx.min.js           htmx 2.0.7 (jsdelivr, htmx.org@2.0.7/dist/htmx.min.js)
  static/js/app.js                responseHandling (422 hace swap), X-CSRF-Token, toasts
  static/fonts/                   Plus Jakarta Sans 400/500/600/700 y JetBrains Mono 400/500 (latin, fontsource 5.2.5) + OFL
  locales/es_AR/LC_MESSAGES/messages.po   catálogo (msgstr = msgid); el .mo se genera al arrancar
tests/web/
  conftest.py                     fixtures (ver Conventions) + registro de URLs (VC-124)
  test_ingreso.py                 VC-001..005 + CSRF, toast tras redirección, fragmentos HTMX, nav demo
  test_errores.py                 VC-115, VC-116 (ruta de prueba), 404 de VC-010
  test_reglas.py                  VC-120, 124, 125ab (c skip), 126..135, tokens.css = §7.3
  test_cookie.py                  NFR-009 (atributos, renovación, vencimiento, arranque sin secreto)
```

## Public interfaces

**Sesión (`eliseo/web/sesion.py`)**
- `sesion_actual(request: Request) -> cuentas.Sesion` — dependencia (`Depends(sesion_actual)`) de
  toda ruta autenticada. Relee la cuenta con `cuentas.sesion_de` en cada pedido, renueva la cookie y
  deja la sesión en `request.state.sesion` (de ahí la toma `render` para el layout app). Sin sesión,
  sesión cerrada o cuenta borrada → lanza `SinSesion` → 303 `/ingreso` o 204 + `HX-Redirect`.
  `Sesion` = `admin_id, administracion_id, administracion, email, nombre`.
- `sesion_opcional(request) -> Sesion | None` — igual pero sin redirigir.
- `iniciar(request, sesion)`, `cerrar(request)` — crear/borrar la sesión (rotan `sid` y `csrf`).
- `token_csrf(request) -> str` — token de la sesión. `render` ya lo pone en el contexto como `csrf`
  si hay sesión: en una plantilla, `{{ hidden_field("csrf_token", csrf) }}` dentro del `<form>`;
  HTMX lo manda solo (encabezado `X-CSRF-Token`, leído de `<meta name="csrf-token">`).
- `verificar_csrf` — dependencia GLOBAL de la app (no hay que agregarla a cada ruta). Todo POST salvo
  `POST_SIN_CSRF = {"/ingreso", "/vecinos/seleccion"}` sin token válido → 403.
- `disparar_toast(response, mensaje) -> response` — pone `HX-Trigger: {"toast": {"mensaje": "<texto>"}}`
  (JSON ASCII; evento `toast`, payload `{"mensaje": str}`). Para respuestas de HTMX.
- `toast_despues(request, mensaje)` — toast de un solo uso para la próxima página que dibuje
  `render` (después de un 303). `tomar_toast` lo consume (lo llama `render`).
- `es_htmx(request) -> bool`; constantes `COOKIE="eliseo_sesion"`, `DURACION=43200`.

**Plantillas (`eliseo/web/plantillas.py`)**
- `render(request, plantilla, contexto=None, status_code=200, headers=None)` — agrega `es_htmx`,
  `pagina` (= nombre del archivo de la plantilla: elige `pages/<pagina>.css`), `sesion`, `csrf`,
  `demo` (`ELISEO_DEMO=1`), `seccion` (None; la ruta pasa la píldora activa: `{"seccion": "casos"}`),
  `toast`. Con `HX-Request` los layouts dibujan solo el bloque `contenido` (BR-003).
- Globals de Jinja: `_`, `gettext`, `ngettext` (newstyle: `_("Hola %(n)s", n=x)`), `lang` (`es-AR`),
  `producto` (`"Eliseo"`).
- Filtros: `fecha` (24/11/2026), `fecha_hora` (24/11/2026 16:02), `hace` (hace 6 min; sin zona = UTC),
  `decimal4` (0,0850). Valores con zona se pasan a America/Argentina/Buenos_Aires; sin zona, tal cual.

**App (`eliseo/web/app.py`)**
- `crear_app() -> FastAPI` — valida el secreto, genera `components.css`, compila y carga el catálogo,
  instala handlers y middlewares (Cabeceras → SesionMiddleware → Errores → rutas) e incluye los routers.
- Registrar una ruta nueva: crear `eliseo/web/rutas/<area>.py` con `router = APIRouter()` y sumarlo a
  la tupla `for modulo in (ingreso, inicio, ...)` del final de `crear_app`.
- `generar_components_css()`, `texto_error_500()`, `DIR_STATIC`, `COMPONENTES_CSS`.

**i18n (`eliseo/web/i18n.py`)**: `_`, `ngettext(singular, plural, n, **vars)` (formatea `%(num)d`),
`fecha`, `fecha_hora`, `hace`, `decimal4`, `FILTROS`, `lang()`, `compilar_catalogo()`, `cargar()`,
`actualizar_catalogo()`.

**Componentes (macro = nombre del archivo; textos se pasan ya traducidos)**
- `icon(nombre, etiqueta=None, tamano=20)` — nombres: marca, edificio, engranaje, salir, info, alerta,
  error, ok, cerrar, construccion, buscar (agregar en `_trazos`).
- `button(texto, variante="primary"|"secondary"|"destructive"|"ghost", href=None, tipo="button", icono=None,
  ancho_completo=False, con_spinner=False, deshabilitado=False, nombre=None, valor=None, attrs={})` —
  `con_spinner=True` agrega `hx-disabled-elt="this"`, `hx-indicator="find .c-spinner"` y el spinner (BR-042).
- `icon_button(icono, etiqueta, href=None, tipo="button", activo=False, attrs={})`.
- `field(nombre, etiqueta, tipo="text", valor="", id=None, ayuda=None, error=None, requerido=False,
  autocomplete=None, placeholder=None, opciones=[], filas=4, attrs={})` — tipos text, email, password,
  tel, select (`opciones=[(valor, texto)]`), textarea, file. id por defecto `campo-<nombre>`.
- `hidden_field(nombre, valor)`; `alert(mensaje, tipo="info"|"warning"|"danger"|"success", titulo=None)`;
  `card(variante="padded"|"flush", etiqueta=None, tag="section", xl=False)` (`xl`: radio 24px) con `{% call card() %}…{% endcall %}`;
  `toast(mensaje=None)` (región `#toasts`, la usa el layout); `spinner(etiqueta, id=None)`;
  `empty_state(titulo, texto=None, icono="info", accion=None)` (`accion={"texto","href"}`);
  `brand_panel(titulo, texto)`; `section_header(titulo, bajada=None, nivel=1, tamano="page"|"display")`;
  `nav_pills(items, activo=None, etiqueta=None)` (`items=[{"id","texto","href"}]`);
  `app_header(sesion, csrf, seccion=None, demo=False)`.

## Conventions & invariants

- BR-011/012: `templates/components/<nombre>.html` define `{% macro <nombre>(…) %}` (auxiliares con
  `_`), raíz `c-<nombre-kebab>`, CSS `static/css/components/<nombre>.css` con selectores que empiezan
  con `.c-<nombre-kebab>` (también `@keyframes c-<nombre>-…`). Para estados de HTMX usá
  `.c-x.htmx-request`, nunca `.htmx-request .c-x`.
- Páginas: `templates/pages/<p>.html` con raíz `class="p-<p-kebab>"` y `static/css/pages/<p>.css`
  (solo disposición: sin color, background, font-*, border*, box-shadow).
- Pages/partials/layouts sin `<button|input|select|textarea>`: usar `button`, `field`, `hidden_field`.
- Sin texto fijo en plantillas: todo por `{{ _("…") }}`; también los literales pasados a macros
  (`button(_("Guardar"))`); `aria-label`/`title`/`placeholder`/`alt` siempre `{{ … }}`. Nombres de marca
  por global (`producto`). Comentarios `{# #}` libres.
- Token nuevo: agregarlo en `tokens.css` Y en la tabla de §7.3 de la spec (test_tokens_css_coincide_con_la_spec).
  Tokens del canvas además de los originales: `--color-brand-hover`, `--color-brand-soft-hover`,
  `--color-danger-text` (texto del alert danger), `--space-half`, `--space-2-5`, `--radius-mark-sm/md`,
  `--radius-xl`, `--text-lead`, `--text-brand`, `--text-title`, `--weight-medium`, `--shadow-pill`.
- CSS fuera de `tokens.css`: colores, font-size, padding/margin/gap/border-radius solo con `var(--…)`,
  `0`, `%` o `auto`. Anchos de borde y dimensiones propias (px) permitidas.
- `--color-brand*` solo en base.css y en los componentes de BR-022 (lista `COMPONENTES_CON_MARCA` en
  test_reglas.py); en `avatar.css` solo bajo `.c-avatar--selected`.
- Iconos solo en `icon.html` (`<svg>` prohibido en otras plantillas); nada de emoji/flechas/símbolos.
- Rutas sin SQL (`execute(`, `SELECT`…): llaman a servicio/padron/documentos/cuentas.
- URLs sin teléfonos ni `@` (lo verifica un fixture autouse en cada test de tests/web).
- Rutas que llaman a la base son `def` (threadpool) salvo que necesiten `await request.form()`.

## Commands

```bash
cd "/Users/fede/Documents/ITBA/2026/2. Segundo Cuatrimestre/4. 72.79 - Sistemas Multiagente I/8. Eliseo/Untitled/tp-eliseo"
.venv/bin/pytest tests/web -q                 # capa web
.venv/bin/pytest -q                           # suite completa
.venv/bin/python -m eliseo.web.i18n           # extraer textos, actualizar el .po y completar msgstr
.venv/bin/pybabel extract -F babel.cfg -k _ -k ngettext:1,2 -o /tmp/m.pot .   # extracción a mano (equivalente)
.venv/bin/pybabel compile -d eliseo/web/locales -l es_AR                       # compilar a mano (crear_app ya lo hace)
# Levantar con una base descartable (no toca data/):
export ELISEO_DB_URL= SUPABASE_URL= ELISEO_DB_PATH=/tmp/panel/eliseo.db ELISEO_CHECKPOINT_DB=/tmp/panel/grafos.db ELISEO_ARCHIVOS_DIR=/tmp/panel/archivos
.venv/bin/python -c "import os; from scripts.seed_db import seed; seed(os.environ['ELISEO_DB_PATH'], reset=True)"
ELISEO_SESSION_SECRET=$(.venv/bin/python -c "import secrets;print(secrets.token_hex(32))") \
  .venv/bin/uvicorn eliseo.web.app:crear_app --factory --workers 1 --port 8765
```

Fixtures de `tests/web/conftest.py`: `app_web`, `fabrica_clientes` (`nuevo_cliente(base_url="http://localhost")`),
`cliente`, `cliente_admin`, `post_csrf(c, url, data=None, **kw)`, `ingresar(c, email=None, password=None)`,
`datos_sesion(c)`, `registro_urls`. Además usan `db_path` y `conn` de `tests/conftest.py`.
Para probar una falla o una acción genérica: `app_web.add_api_route("/_prueba/...", fn, ...)`.

## Known gaps

- VC-002: después de ingresar, `/` muestra el layout app con "En construcción", no la bandeja de
  Rivadavia 4520 (llega con el selector en la iteración 2 y la bandeja en la 3).
- VC-115/VC-116 se prueban con una ruta de prueba; cuando exista `GET /edificios/{id}` (iteración 7)
  el test tiene que pasar a esa ruta con `padron.consorcio` forzado a lanzar `RuntimeError`.
- VC-125 (c) en skip hasta la iteración 11.
- `app_header`: falta `building_picker` (iteración 2) y el avatar con iniciales del canvas (`avatar`
  llega en la iteración 3).
- `ngettext` todavía no se usa en plantillas; el chequeo de literales de VC-133 ya contempla sus 2 args.
- Las fechas de la base (texto UTC sin zona) se muestran tal cual con `fecha`/`fecha_hora`; `hace`
  sí las toma como UTC. Si una pantalla necesita hora local, pasar un datetime con zona.
- El registro de sesiones vive en memoria: reiniciar el servidor cierra todas las sesiones (D-001).
- Sin favicon (los navegadores piden `/favicon.ico` y reciben la página 404).
