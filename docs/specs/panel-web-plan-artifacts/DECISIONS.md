# DECISIONS — panel-web

## D-001: Sesión en cookie firmada + registro en memoria de sesiones abiertas  (Iteration 1)
- **Context:** FR-004 pide que, después de "Salir", la cookie anterior ya no sirva; una cookie firmada
  sola (Starlette `SessionMiddleware`) sigue siendo válida hasta vencer. NFR-009 pide `Secure` salvo en
  localhost y vencimiento a las 12 h sin uso; Starlette decide `Secure` una sola vez y solo reescribe
  la cookie si la sesión cambia.
- **Decision:** `SesionMiddleware` (subclase) agrega `; secure` al `Set-Cookie` cuando el host no es
  localhost/127.0.0.1/::1. La cookie guarda `admin_id`, `sid`, `csrf` y `uso`; `sesion_actual` escribe
  `uso` en cada pedido (la cookie se vuelve a firmar → vence a las 12 h sin uso). `app.state.sesiones`
  (`SesionesAbiertas`) guarda los `sid` abiertos; "Salir" borra el suyo. Ingresar rota `sid` y `csrf`.
- **Rejected:** lista de sesiones revocadas (tras un reinicio una cookie cerrada volvería a servir);
  tabla en la base (cambia el esquema, regla 8 del plan); sesiones solo en cookie (no cumple FR-004).
- **Consequences:** reiniciar el proceso cierra todas las sesiones; exige un solo worker (ya lo exige
  §7.6 por el simulador).

## D-002: CSRF por sesión como dependencia global  (Iteration 1)
- **Context:** BR-004: todo POST que modifica algo lleva token; olvidarse en una ruta no debe ser posible.
- **Decision:** `verificar_csrf` es dependencia de `FastAPI(dependencies=[...])`: corre en todas las
  rutas, actúa solo en POST y compara (`hmac.compare_digest`) el token de la sesión con `X-CSRF-Token`
  o el campo `csrf_token`. Excepciones: `/ingreso` (todavía no hay sesión) y `/vecinos/seleccion` (§7.5).
  HTMX manda el encabezado desde `<meta name="csrf-token">` (app.js); los `<form>` comunes llevan
  `hidden_field("csrf_token", csrf)`. Falla → 403 (página "La página venció." o toast con HTMX).
- **Rejected:** dependencia por router (fácil de olvidar); middleware que lea el cuerpo (consume el
  stream del formulario).
- **Consequences:** una ruta POST nueva queda protegida sin hacer nada; si no debe estarlo, hay que
  sumarla a `POST_SIN_CSRF`.

## D-003: `components.css` y `messages.mo` se generan al arrancar y no se versionan  (Iteration 1)
- **Context:** BR-023 pide generar `components.css` en `crear_app()`; el plan pide `.po` + `.mo`
  compilado. Un `.mo` versionado se desincroniza del `.po` si alguien olvida compilar.
- **Decision:** `crear_app()` concatena `static/css/components/*.css` en orden alfabético (sin
  separadores ni encabezado, para que sea exactamente la concatenación) y compila el `.po` a `.mo`
  con la API de Babel. Los dos (y `messages.pot`) están en `.gitignore`. El `.po` se mantiene con
  `.venv/bin/python -m eliseo.web.i18n` (extract + update + `msgstr = msgid`).
- **Rejected:** versionar el `.mo`; un paso de build aparte.
- **Consequences:** el directorio del paquete tiene que ser escribible al arrancar (también en Docker).

## D-004: Manejo de errores no previstos en un middleware propio  (Iteration 1)
- **Context:** FR-115/116 piden página o toast con id de error, y saber si hay sesión para el layout.
  El handler de `Exception` de Starlette corre en `ServerErrorMiddleware` (fuera de la sesión) y vuelve
  a lanzar la excepción.
- **Decision:** middleware ASGI `Errores`, por dentro de la sesión: registra con `log.exception` y un id
  de 8 hex, y responde con `pages/error.html` (500) o, con HTMX, 500 vacío + `HX-Trigger` del toast.
  Orden: Cabeceras (Server-Timing, `Cache-Control: no-store` fuera de /static) → Sesión → Errores → rutas.
- **Rejected:** `app.exception_handler(Exception)`.
- **Consequences:** los tests no ven la excepción (no hace falta `raise_server_exceptions=False`).

## D-005: Componentes y piezas fuera de la lista de la iteración 1  (Iteration 1)
- **Context:** BR-013 prohíbe controles en páginas y layouts, y BR-014 tipografía en CSS de página.
- **Decision:** se agregan `hidden_field` (campo oculto: token CSRF y, más adelante, ids/teléfonos de
  BR-005; no está en §7.2), `icon_button` (§7.2; el engranaje de `app_header`) y `section_header`
  (§7.2, previsto para la iteración 2; versión mínima con título y bajada, variantes `page` y `display`).
  `base.css` define el armazón de layouts (`.l-app`, `.l-app__main`, `.l-publico`) y `.u-sr-only`.
- **Rejected:** `<input type="hidden">` en el layout (rompe VC-127); estilos de título en `pages/ingreso.css`.
- **Consequences:** la iteración 2 extiende `section_header` (acción a la derecha) sin cambiar su firma.

## D-006: Interpretaciones de los chequeos de reglas  (Iteration 1)
- **Context:** algunos VC admiten más de una lectura.
- **Decision:** VC-130 acepta además `auto` en margin/padding/gap (no es un valor de diseño) y solo
  prohíbe variables `--*` en reglas `:root`/`html` fuera de tokens.css (un componente puede tener
  variables locales). VC-133 suma un chequeo: los literales con aspecto de texto dentro de `{{ }}`/`{% %}`
  tienen que ir con `_()`/`ngettext()`. VC-129 incluye el bloque griego (Σ). La marca "Eliseo" es el
  global `producto`, no un texto del catálogo.
- **Rejected:** lecturas más laxas (dejarían pasar textos sin catálogo).
- **Consequences:** si un caso legítimo choca con estos chequeos, ajustar el test con una nota, no la regla.

## D-007: Los tokens siguen al canvas; la spec §7.3 se actualizó  (Iteration 1)
- **Context:** el canvas "Eliseo Panel" usaba valores sin token en §7.3 (radio 24px, títulos de
  1.625rem, textos de 1rem, texto de error `#a32025`, sombra de la píldora activa, hovers, radios del
  logo, separaciones de 2px y 10px, Plus Jakarta Sans 500). El usuario decidió seguir el canvas exacto.
- **Decision:** `tokens.css` suma `--color-brand-hover #4417ad`, `--color-brand-soft-hover #ece6fd`,
  `--color-danger-text #a32025`, `--space-half 2px`, `--space-2-5 10px`, `--radius-mark-sm 10px`,
  `--radius-mark-md 11px`, `--radius-xl 24px`, `--text-lead 1rem`, `--text-brand 1.1875rem`,
  `--text-title 1.625rem`, `--weight-medium 500`, `--shadow-pill`; se sirve Plus Jakarta Sans 500.
  La spec pasa a v0.4 con §7.3, BR-022 (variantes `-hover`, `-soft-hover`) y NFR-003 al día.
  `test_tokens_css_coincide_con_la_spec` compara tokens.css con la tabla de §7.3.
- **Rejected:** aproximar con los tokens existentes (versión anterior de esta iteración).
- **Consequences:** un valor nuevo del canvas se agrega en tokens.css Y en §7.3, o falla el test.
  Contraste: `#a32025` sobre `#fdecec` 6,59:1; `#4417ad` sobre blanco 10,65:1 (AA).
