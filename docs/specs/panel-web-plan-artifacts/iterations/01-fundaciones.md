# Iteración 1 — Fundaciones (app, sesión, idioma, estilos, ingreso)

- **SHA:** (pending — user commits). Rama `feat/panel-web`, todo sin commitear.
- **Decisiones:** D-001 a D-006 en `DECISIONS.md`.

## Criterios

| Criterio | Comando | Resultado |
|---|---|---|
| Rama | `git branch --show-current` | PASS: `feat/panel-web` (el usuario la creó con ese nombre; equivale a `panel-web`) |
| VC-001..005 | `.venv/bin/pytest tests/web/test_ingreso.py -q` | PASS: 16 passed (VC-002 parcial, ver desvíos) |
| VC-115, VC-116 (+404 VC-010) | `.venv/bin/pytest tests/web/test_errores.py -q` | PASS: 6 passed |
| VC-120, 124..135 (sin 125 c) | `.venv/bin/pytest tests/web/test_reglas.py -q` | PASS: 23 passed, 1 skipped (VC-125 c) |
| NFR-009 | `.venv/bin/pytest tests/web/test_cookie.py -q` | PASS: 11 passed |
| Manual: ingreso sin dominios externos | uvicorn en el puerto 8765 con base descartable; `curl -s localhost:8765/ingreso \| grep -c "https://"` | PASS: `0`; fuentes `200 font/woff2` desde `/static/fonts/`; capturas de Chrome headless a 1440 y 375 px con las fuentes cargadas |
| Suite completa | `.venv/bin/pytest -q` | PASS: 351 passed, 2 skipped, 4 deselected |
| Artefactos | revisión | PASS: este registro, `CONTEXT.md`, `DECISIONS.md` |

## Archivos

- **Agregados:** `babel.cfg`; `eliseo/web/{__init__,app,sesion,i18n,plantillas}.py`;
  `eliseo/web/rutas/{__init__,ingreso,inicio}.py`; `eliseo/web/templates/layouts/{_head,publico,app}.html`;
  `eliseo/web/templates/components/{alert,app_header,brand_panel,button,card,empty_state,field,hidden_field,icon,icon_button,nav_pills,section_header,spinner,toast}.html`
  y sus `static/css/components/*.css`; `templates/pages/{ingreso,error,bandeja}.html` y `static/css/pages/*.css`;
  `static/css/{tokens,base}.css`; `static/js/{htmx.min,app}.js`; `static/fonts/*` (5 woff2 + 2 OFL);
  `locales/es_AR/LC_MESSAGES/messages.po`; `templates/partials/.gitkeep`;
  `tests/web/{conftest,test_ingreso,test_errores,test_reglas,test_cookie}.py`; los artefactos.
- **Cambiados:** `.gitignore` (components.css, `*.mo`, `messages.pot`). `requirements.txt` ya lo había
  cambiado el usuario (fastapi 0.165.0, babel 2.19.0, annotated-doc, opentelemetry-api): no se tocó.
- **Borrados:** ninguno. Nada fuera de `eliseo/web/`, `tests/web/`, `babel.cfg`, `.gitignore` y `docs/`.
- **Descargas:** htmx 2.0.7 (`https://cdn.jsdelivr.net/npm/htmx.org@2.0.7/dist/htmx.min.js`); fontsource
  5.2.5 latin: `@fontsource/plus-jakarta-sans@5.2.5/files/plus-jakarta-sans-latin-{400,600,700}-normal.woff2`,
  `@fontsource/jetbrains-mono@5.2.5/files/jetbrains-mono-latin-{400,500}-normal.woff2` y los `LICENSE` (OFL).

## Desvíos del plan y por qué

- Sin crear rama, sin commit, sin instalar: instrucción del usuario (la rama y las dependencias ya existían).
- VC-002: la "bandeja de Rivadavia 4520" no puede verse todavía (selector: iteración 2; bandeja: 3). El test
  verifica 303 a `/` y que `/` dibuja el layout app con la cuenta; la iteración 3 debe completar la aserción.
- VC-115/116: `GET /edificios/{id}` no existe; los tests usan `/_prueba/falla` agregada en el fixture.
- Componentes extra (`hidden_field`, `icon_button`, `section_header` mínimo) — D-005.
- `.mo` generado al arrancar y no versionado — D-003.
- Puerto 8765 para el criterio manual: el 8000 estaba ocupado por otro proceso del usuario.
- Una edición de texto de `rutas/ingreso.py` se hizo con `python3` del sistema (solo reemplazo de texto,
  sin correr código del proyecto); el resto, con `.venv/bin/python`.

## Diseño: canvas vs spec §7.3 (se usó la spec)

El canvas (Ingreso, TopBar, Config, Edificios, Casos, Main) coincide en colores, fuentes y espaciados
base. Diferencias, todas resueltas con el valor de la spec o el token más cercano:
1. Paneles del ingreso con radio 24px → `--radius-lg` (20px).
2. Título "Ingresar" 1.625rem → `--text-2xl` (1.5rem). Texto del panel de marca 1rem → `--text-md` (0.9375rem).
3. Texto del alert de error del ingreso `#a32025` → `--color-danger-fg` (`#c62a2f`).
4. Sombra de la píldora activa `0 1px 2px rgba(28,26,39,.06)` → sin token; se omitió.
5. Hover de enlaces `#4417ad` y de botones suaves `#ece6fd` → sin token; subrayado y `--color-brand-tint`.
6. Radios del logo 10px (barra) y 11px (ingreso) → `--radius-sm` (8) y `--radius-md` (12).
7. Separación entre píldoras 2px y gaps de 10px → `--space-1` (4px) y `--space-3` (12px).
8. El canvas carga Plus Jakarta Sans 500; los tokens solo tienen 400/600/700 → no se sirve el 500.
9. Botón de ingreso de 48px de alto: se respeta como dimensión propia de `button--block` (no es un token).
10. La nota al pie del ingreso del canvas es una anotación de diseño, no texto del producto: no se dibuja.
11. El avatar con iniciales de la barra se deja para cuando exista `avatar` (iteración 3).

## Problemas encontrados

- Starlette 1.10 solo reescribe la cookie si la sesión cambia: para renovar los 12 h, `sesion_actual`
  escribe `uso` en cada pedido.
- `pybabel extract` resuelve los patrones de `babel.cfg` relativos al directorio de entrada: se extrae
  desde la raíz del repo (ignora `.venv` porque empieza con punto).
- `_(CONSTANTE)` no se extrae: los textos van literales dentro de `_()` (por eso `texto_error_500()`).
- En Jinja, `{% set _ = ... %}` pisa la función `_`: usar otro nombre (`_sin_uso`).
- httpx no manda cookies `Secure` por http: los clientes de test usan `http://localhost`.
- Chrome headless no achica la ventana por debajo de ~500px: para ver 375px se usó un iframe.

## For the next iteration

- **Sesión:** `from eliseo.web.sesion import sesion_actual` y `sesion: Sesion = Depends(sesion_actual)`;
  devuelve `cuentas.Sesion` (`admin_id, administracion_id, administracion, email, nombre`) y la deja en
  `request.state.sesion`. El edificio activo (iteración 2) va en `request.session` con otra clave
  (p. ej. `"edificio"`); `iniciar()` hace `session.clear()`, así que se pierde al reingresar, como debe.
- **CSRF en plantillas:** `render` pone `csrf` en el contexto si hay sesión; en un `<form>` común,
  `{{ hidden_field("csrf_token", csrf) }}`; con HTMX no hace falta nada (app.js manda `X-CSRF-Token`).
  Un POST nuevo ya está protegido (dependencia global); `POST /vecinos/seleccion` ya está exceptuado.
- **Ruta nueva:** módulo `eliseo/web/rutas/<area>.py` con `router = APIRouter()`, y agregarlo a la tupla de
  routers al final de `crear_app()` en `app.py`. Página: `render(request, "pages/<p>.html", {"seccion": "<pill>"})`
  + `static/css/pages/<p>.css` + raíz `class="p-<p>"`.
- **Filtros Jinja:** `fecha`, `fecha_hora`, `hace`, `decimal4`; globals `_`, `ngettext`, `lang`, `producto`.
- **Toast:** respuesta HTMX → `disparar_toast(response, _("Texto"))` = `HX-Trigger: {"toast": {"mensaje": "Texto"}}`;
  después de un 303 → `toast_despues(request, _("Texto"))` y la próxima página con layout app lo muestra una vez.
- **Componente nuevo:** `templates/components/<n>.html` con `{% macro <n>(...) %}` (auxiliares `_x`), raíz
  `c-<n-kebab>`, `static/css/components/<n>.css` solo con selectores `.c-<n-kebab>…`, tokens para colores y
  espaciados, textos recibidos ya traducidos. Si usa violeta, tiene que estar en `COMPONENTES_CON_MARCA`
  (BR-022) en `tests/web/test_reglas.py`. Íconos nuevos: agregarlos a `_trazos` de `icon.html`.
- **Catálogo:** `.venv/bin/python -m eliseo.web.i18n` después de agregar textos (lo exige VC-133);
  `crear_app()` compila el `.mo`.
- **Fixtures:** `app_web`, `fabrica_clientes`, `cliente`, `cliente_admin`, `post_csrf`, `ingresar`,
  `datos_sesion`, `registro_urls` (+ `db_path`, `conn` de `tests/conftest.py`). Para sembrar más edificios
  (VC-006/007/011/075), usar `conn` dentro de un fixture nuevo de la iteración 2.
- **Huecos:** `app_header` tiene `<div class="c-app-header__edificio" data-hueco="building_picker">` para el
  selector; `section_header` necesita la acción a la derecha; `/edificios/nuevo` hoy da 404.
