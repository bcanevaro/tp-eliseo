# CONTEXT — panel-web (estado del código)

Última actualización: Iteración 12 (sistema terminado: verificación de punta a punta y documentación). Rama `feat/panel-web` (el usuario hace los commits a mano).

## Current state

- `eliseo/web/` es el único panel del proyecto (FastAPI + Jinja2 + HTMX + Babel `es_AR`, sin Node ni pasos de build). Levanta con `uvicorn eliseo.web.app:crear_app --factory --workers 1 --port 8000` (local y Docker).
- Streamlit fue retirado por completo (`eliseo/panel/app.py` borrado; `eliseo/panel/{servicio,padron,documentos}.py` intactos; 0 referencias en `.py`).
- Todas las pantallas funcionan y están verificadas de punta a punta:
  - `/ingreso` y `POST /salir`: cookie `eliseo_sesion` (`HttpOnly`, `SameSite=Lax`, 12 h sin uso, `Secure` fuera de localhost) + sesiones abiertas en memoria (`SesionesAbiertas`), CSRF global (`verificar_csrf`) y manejo de errores 403/404/405/500 con id.
  - Edificio activo: guardado en la sesión, validado contra `servicio.consorcios` en cada pedido (BR-002), selector `building_picker` en toda página autenticada y pantalla "Bienvenida" (FR-009) si la administración no tiene edificios.
  - `/` (bandeja + corte del edificio): franja de resumen con filtros por los 5 grupos, refresco automático cada 30 s solo con pestaña visible, selección en URL (`/?sel=…`), corte interactivo `building_elevation` (con desplazamiento horizontal propio en edificios con >8 deptos) y panel de detalle con respuesta/descarte de derivaciones.
  - `/casos`, `/casos/{id}`, `/casos/{id}/fotos/{n}`, `POST /casos/{id}/vista-previa` y `POST /casos/{id}/decision`: historial de hasta 20 casos, caso completo con dictamen marcado como IA, citas desplegables verificadas/rechazadas, tarjeta Ubicación, registro de decisiones y panel "Tu decisión" (Aprobar / Modificar / Rechazar) con diálogo de confirmación, idempotencia y progreso.
  - `/edificios`, `/edificios/nuevo` y `/edificios/{id}`: lista con miniaturas, alta, edición de datos, tabla editable de unidades con total de coeficientes en vivo en navegador (`app.js`), barra de reparto (`coefficient_bar`) y baja lógica con confirmación.
  - `/vecinos`: padrón, alta, edición (selección vía `POST /vecinos/seleccion` con teléfono oculto), baja con confirmación y nota de mudanzas/bajas.
  - `/documentos`: lista, avisos de falta de reglamento o pendientes de indexar, reintento de indexación con progreso, descarga de originales y plantillas, baja de actas con confirmación, subida con revisión (422 con línea de error o vista previa con confirmación; archivo en `app.state.revisiones`, D-017).
  - `/configuracion`: estado del chat de avisos, generación de `/admin <código>` por HTMX, datos de cuenta y "Cerrar sesión".
  - `/simulador` (solo con `ELISEO_DEMO=1`): chat de vecino contra `runtime.procesar_mensaje`, respuestas rápidas, foto de prueba y mensajes de outbox (`app.state.simulador`).
  - Bot para teléfonos no registrados: `eliseo/textos.py` (`TELEFONO_NO_REGISTRADO`) actualizado y `eliseo/grafo/conversacion.py` ya no crea derivación `telefono_no_registrado`.
- Componentes: todos los de §7.2 implementados y verificados por `tests/web/test_reglas.py`. Tokens = canvas (`tokens.css` coincide con §7.3 v0.8).
- Verificación de punta a punta: `scripts/verificar_panel.py` pasa en verde (VC-140: NFR-001 a NFR-010, VC-038 y VC-080 navegador).
- Documentación para personas escrita en `docs/panel/{README,empezar,arquitectura,operacion}.md` y `README.md` actualizado al panel nuevo.
- Tests: `tests/web` 212 passed; suite completa 497 passed, 1 skipped (RLS Postgres), 4 deselected; `evaluation/e2e/correr.py` 12/12 passed.

## File map

```
babel.cfg                         extracción de textos (python: eliseo/web/**.py, jinja2: templates/**.html)
Dockerfile                        imagen Python 3.12, EXPOSE 8000, HEALTHCHECK /ingreso, CMD uvicorn (--factory --workers 1)
docker-compose.yml                seed + panel (puerto 8000, ELISEO_SESSION_SECRET desde .env) + bot (profile bot)
.env.example                      incluye ELISEO_SESSION_SECRET= con instrucción de generación
README.md                         actualizado al panel FastAPI + Jinja + HTMX en :8000 y enlace a docs/panel/
docs/panel/
  README.md                       qué es el panel, para quién y pantallas disponibles
  empezar.md                      arranque local/Docker, variables, demo, tests, verificar_panel.py e i18n
  arquitectura.md                 capas, sesión/CSRF, componentes, tokens, idioma y HTMX
  operacion.md                    limitaciones conocidas y solución de problemas frecuentes
scripts/verificar_panel.py        verificación E2E con uvicorn temporal + Playwright (VC-140, VC-038, VC-080)
eliseo/panel/                     servicio.py, padron.py, documentos.py (lógica compartida por sesión)
eliseo/web/
  app.py                          crear_app(): middlewares, handlers, Jinja, estáticos, revisiones, simulador, routers
  sesion.py                       cookie, SesionesAbiertas, sesion_actual, edificio activo, CSRF, toasts
  i18n.py                         Babel es_AR: _, ngettext, filtros, compilar/cargar catálogo; CLI de mantenimiento
  plantillas.py                   entorno Jinja y render() (contexto común para barra y layouts)
  formularios.py                  error_dato_invalido (422), campo_error_consorcio, leer_filas_unidades, a_unidades_nuevas
  corte.py                        grilla(unidades), grilla_columna(unidades, uid), etiqueta_piso(), leyenda(), grilla_bandeja(...)
  bandeja.py                      presentación de la bandeja: armar() → Vista, url(), clave(), clave_unidad(), ESTADOS
  rutas/                          ingreso, inicio, casos, edificios, vecinos, documentos, configuracion, simulador
  templates/layouts/              _head.html, publico.html, app.html
  templates/components/*.html     40 componentes (un macro principal por archivo + CSS hermano)
  templates/pages/                ingreso, error, bandeja, casos, caso, bienvenida, edificios, edificio,
                                  edificio_nuevo, vecinos, documentos, configuracion, simulador
  templates/partials/             codigo_avisos, bandeja_*, detalle_*, caso_*, edificio_*, vecinos_*, documentos_*, simulador_chat
  static/css/                     tokens.css, base.css, components/*.css, components.css (generado), pages/*.css
  static/js/                      htmx.min.js (2.0.7), app.js
  static/fonts/                   Plus Jakarta Sans 400/500/600/700, JetBrains Mono 400/500 + OFL
  locales/es_AR/LC_MESSAGES/messages.po   (353 mensajes; .mo generado al arrancar)
tests/cuentas_demo.py             sesion_demo, vincular_chat_demo
tests/web/                        __init__.py, conftest.py y 14 módulos de test (212 tests)
```

## Public interfaces

**Sesión y edificio activo (`eliseo/web/sesion.py`)**
- `sesion_actual(request) -> cuentas.Sesion` — dependencia de toda ruta autenticada.
- `edificio_activo(request, sesion=Depends(sesion_actual)) -> str | None` — `consorcio_id` validado contra `servicio.consorcios`.
- `requiere_edificio(consorcio_id=Depends(edificio_activo)) -> str` — lanza `SinEdificio` → `pages/bienvenida.html` (FR-009).
- `edificios`, `activar_edificio`, `activar_edificio_de` (FR-011), `destino_tras_cambio`, `token_csrf`, `verificar_csrf` (`POST_SIN_CSRF = {"/ingreso", "/vecinos/seleccion"}`), `disparar_toast`, `toast_despues`, `es_htmx`, `iniciar`, `cerrar`.

**Formularios (`eliseo/web/formularios.py`)**: `error_dato_invalido(...)` (422 con `str(exc)` y valores escritos), `campo_error_consorcio`, `leer_filas_unidades`, `a_unidades_nuevas`, `decimal_seguro`.

**Rutas**
| Ruta | Hace |
|---|---|
| `GET/POST /ingreso`, `POST /salir` | Acceso y cierre de sesión |
| `POST /edificio-activo` | Cambio de edificio activo (303 / `HX-Redirect`; ajeno → 404) |
| `GET /`, `/bandeja/lista`, `/bandeja/detalle`, `POST /derivaciones/{id}/respuesta\|descartar` | Bandeja, corte y detalle |
| `GET /casos`, `/casos/{id}`, `/casos/{id}/fotos/{n}`, `POST /casos/{id}/vista-previa\|decision` | Historial, caso y decisión |
| `GET /edificios`, `/edificios/nuevo`, `POST /edificios`, `GET /edificios/{id}`, `POST /edificios/{id}/datos\|unidades\|baja` | Edificios y unidades |
| `GET /vecinos`, `POST /vecinos/seleccion`, `/vecinos`, `/vecinos/edicion`, `/vecinos/baja` | Padrón de vecinos |
| `GET /documentos`, `/plantilla/{tipo}`, `/{doc_id}/original`, `POST /documentos/revisar\|confirmar\|{doc_id}/baja\|reintentar` | Documentos |
| `GET /configuracion`, `POST /configuracion/codigo-avisos` | Chat de avisos y cuenta |
| `GET /simulador`, `POST /simulador/mensaje` | Simulador de vecino (solo `ELISEO_DEMO=1`) |

**Plantillas (`render`)**: globals `_`, `ngettext`, `lang`, `producto`; filtros `fecha`, `fecha_hora`, `hace`, `decimal4`; contexto común `es_htmx`, `pagina`, `sesion`, `csrf`, `demo`, `seccion`, `toast`, `edificios`, `edificio`, `origen`.

## Conventions & invariants

- Componentes: `templates/components/<n>.html` con `{% macro <n>(…) %}`, raíz `c-<n-kebab>`, CSS hermano `static/css/components/<n>.css` solo con selectores `.c-<n-kebab>…`.
- Páginas: raíz `p-<p-kebab>` + `static/css/pages/<p>.css` (solo disposición). Pages/partials/layouts sin `<button|input|select|textarea>`.
- Sin texto fijo en plantillas (todo por `{{ _("…") }}`, incluidos `aria-label`/`title`/`placeholder`/`alt`); `StrictUndefined` en Jinja.
- `tokens.css` es el único `:root` y coincide con §7.3 de la spec (`test_tokens_css_coincide_con_la_spec`).
- `--color-brand*` solo en `base.css` y `COMPONENTES_CON_MARCA`.
- Controles interactivos con `min-height` y `min-width` en `var(--tap)` (44 px); `.c-data-table` con `position: relative` y `overflow-x: auto` para contener `.u-sr-only`.
- Rutas sin SQL; URLs sin teléfonos ni `@`.

## Commands

```bash
cd "/Users/fede/Documents/ITBA/2026/2. Segundo Cuatrimestre/4. 72.79 - Sistemas Multiagente I/8. Eliseo/Untitled/tp-eliseo"

# Tests, evaluación y catálogo de textos
.venv/bin/pytest tests/web -q                 # capa web (212 passed)
.venv/bin/pytest -q                           # suite completa (497 passed, 1 skipped)
.venv/bin/python evaluation/e2e/correr.py     # evaluación E2E determinística (12/12)
.venv/bin/python -m eliseo.web.i18n           # extraer textos y actualizar messages.po

# Verificación de punta a punta con navegador (Playwright 1.65.3)
.venv/bin/playwright install chromium         # una sola vez por máquina
.venv/bin/python scripts/verificar_panel.py   # VC-140 (NFR-001..010), VC-038 y VC-080

# Arranque local (puerto 8000; exige ELISEO_SESSION_SECRET >= 32 caracteres)
ELISEO_SESSION_SECRET=$(.venv/bin/python -c "import secrets; print(secrets.token_hex(32))") \
  .venv/bin/uvicorn eliseo.web.app:crear_app --factory --workers 1 --port 8000

# Arranque con Docker (requiere .env con ELISEO_SESSION_SECRET; puerto 8000)
docker compose up --build
docker compose --profile bot up --build       # además, el bot de Telegram
```

Fixtures de `tests/web/conftest.py`: `app_web`, `fabrica_clientes`, `cliente`, `cliente_admin`, `post_csrf`, `ingresar`, `datos_sesion`, `registro_urls`, `edificio_en_sesion`, `picker`, `edificios_extra`, `bandeja_demo`, `bandeja_html`, `caso_esperando_decision`.

## Known gaps

Limitaciones de diseño conocidas (todas documentadas en `docs/panel/operacion.md`; no quedan VCs pendientes):
- Un solo worker obligatorio (`--workers 1`): sesiones abiertas, revisiones pendientes de documentos y conversaciones del simulador viven en memoria del proceso (reiniciar el servidor las limpia).
- `eliseo/web/` necesita permisos de escritura al arrancar para generar `components.css` y `messages.mo`.
- Mensajes de la capa de servicio (`DatoInvalido`, etc.) se muestran tal cual sin traducir; sin límite de tamaño de archivo en Documentos; historial acotado a 20 casos.
- El selector de edificio muestra solo el nombre (no la dirección) y requiere JS (`app.js`) para desplegarse.
- Sin modo oscuro ni favicon propio.
- `docker compose up --build` no se pudo ejecutar en este sandbox (socket de Docker bloqueado).
