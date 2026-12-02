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

## D-008: Edificio activo en la sesión, validado por pedido; Bienvenida por excepción  (Iteration 2)
- **Context:** FR-006 a FR-009 y BR-002: el edificio activo sale de la sesión, pero un valor guardado puede
  dejar de valer (baja, otra cuenta); FR-009 vale para varias páginas.
- **Decision:** la cookie guarda `edificio`; `edificio_activo` lo compara en cada pedido con
  `servicio.consorcios` (una llamada por pedido, cacheada en `request.state`) y cae al primero. Las páginas
  que dependen del edificio piden `Depends(requiere_edificio)`, que lanza `SinEdificio`; un handler de
  `crear_app` dibuja `pages/bienvenida.html`. `render` completa `edificios`/`edificio`/`origen` para la barra
  en toda página con sesión. `servicio.NoEncontrado` tiene handler global → 404.
- **Rejected:** decorador por ruta (no compone con `Depends`); guardar la lista en la cookie (se desactualiza).
- **Consequences:** cada página autenticada hace una consulta más (consorcios); una ruta nueva que dependa
  del edificio solo agrega la dependencia.

## D-009: Componentes fuera de §7.2 y rutas provisorias  (Iteration 2)
- **Context:** BR-013/014 impiden dar color o tipografía desde una página, y VC-009 pide "Bienvenida" en
  `/casos`, `/vecinos` y `/documentos`, que todavía no existen.
- **Decision:** componentes nuevos `building_card` (tarjeta de /edificios, llama a `card` y
  `building_elevation`) y `status_header` (estado del chat de avisos). `card` gana `href`; `section_header`
  gana `accion` y `tamano="card"`. `rutas/provisorias.py` dibuja "En construcción" con `requiere_edificio`
  en `/casos`, `/vecinos`, `/documentos`; cada iteración saca la suya. `/edificios/{id}` provisoria.
- **Rejected:** estilos en `pages/*.css` (rompe VC-128); esperar a las iteraciones 7–9 para VC-009.
- **Consequences:** las iteraciones 3, 7, 8 y 9 reemplazan esas rutas y `pages/en_construccion.html`
  deja de usarse en la 9 (se puede borrar entonces).

## D-010: Tokens nuevos del canvas para esta iteración  (Iteration 2)
- **Context:** D-007: sin valores sueltos y fiel al canvas (TopBar, Edificios, Config).
- **Decision:** `--color-elevation-mini #e6e3ee`, `--space-0-75 3px`, `--space-1-5 6px`, `--radius-xs 2px`,
  `--radius-thumb 10px`, `--radius-inner 14px`, `--radius-menu 16px`, `--text-code 1.125rem`,
  `--shadow-card-hover 0 10px 30px rgb(76 46 160 / 0.10)`, en tokens.css y §7.3 (spec v0.5).
- **Rejected:** reusar `--radius-mark-sm` (es del logo) o aproximar con tokens existentes.
- **Consequences:** ninguno es par de texto/fondo (NFR-003 no cambia).

## D-011: Código de avisos por HTMX sin guardarlo en la sesión  (Iteration 2)
- **Context:** FR-106 muestra el código una vez; la cookie es legible por quien la tenga.
- **Decision:** `POST /configuracion/codigo-avisos` responde con el bloque `#codigo-avisos` (HTMX,
  `hx-swap="outerHTML"`) o con la página entera sin HTMX. El código nunca va a la cookie ni a la URL.
- **Rejected:** POST → 303 → GET con el código en la sesión.
- **Consequences:** recargar después de un POST sin HTMX reenvía el formulario (genera otro código).

## D-012: Bandeja con fragmentos que conservan el desplazamiento  (Iteration 3)
- **Context:** FR-026/027: refrescar cada 30 s y elegir un elemento sin perder filtro, selección ni scroll.
- **Decision:** `sel=<tipo>-<id>`. El disparador de 30 s es un `div` dentro de `#bandeja-filas` con
  `hx-get=/bandeja/lista?grupo&sel` que reemplaza el innerHTML (se recrea con la URL nueva). Elegir una fila
  pide `/bandeja/detalle` (outerHTML de `#bandeja-detalle`) y manda las filas fuera de banda como innerHTML.
  Los POST responden filas + resumen y detalle fuera de banda. `sel` inválida → sin selección (FR-028).
- **Rejected:** reemplazar `#bandeja` entero al elegir (pierde el scroll); leer `HX-Current-URL` (VC-024
  pide que el pedido lleve grupo y sel).
- **Consequences:** el detalle no se refresca solo cada 30 s (FR-026 pide solo lista y contadores).

## D-013: Componentes y tokens nuevos de la bandeja  (Iteration 3)
- **Context:** BR-013/014 y D-007 (valores del canvas como tokens).
- **Decision:** componente extra `detail_header` (cabecera del detalle); `card` gana `llena`/`id`,
  `section_header` gana `tamano="panel"`, `alert` gana `accion`. Tokens `--color-on-brand-muted #e6dcfd`,
  `--color-on-brand-ghost rgb(255 255 255 / 0.12)`, `--color-brand-soft-border #ddd2fb`,
  `--color-surface-hover #f7f5fd`, `--space-0-25 1px` en tokens.css y §7.3 (spec v0.6). Contraste
  `#e6dcfd` sobre `#6d35e8` ≈ 4,8:1.
- **Rejected:** valores sueltos; estilos en `pages/bandeja.css`.
- **Consequences:** `--color-brand-soft-border` solo en componentes de BR-022 (lo usa `inbox_row`).

## D-014: Tokens del corte del edificio y franja PB sin texto  (Iteration 4)
- **Context:** D-007 pide llevar los valores del canvas a `tokens.css` y §7.3; además, el canvas escribe
  "Hall y portería" en la franja PB, pero FR-031 y VC-031 exigen "sin texto adicional" cuando no hay piso 0.
- **Decision:** se agregan `--color-cell-border #e7e4f0`, `--color-elevation-roof #f0edf8`,
  `--color-elevation-pb #f7f6fb`, `--radius-swatch 3px`, `--radius-roof 4px`, `--radius-cell 9px` y
  `--shadow-cell-selected 0 0 0 4px rgb(109 53 232 / 0.18)` en `tokens.css` y §7.3 (spec v0.7). La franja
  PB sin piso 0 lleva solo la etiqueta "PB" y ningún texto interior (manda la spec). El desplazamiento
  horizontal de FR-038 usa `min-width: calc(var(--columnas) * 96px + 32px)` en el cuerpo del corte con
  `overflow-x: auto` en `.c-building-elevation--completa` para mantener techo, filas, PB y letras alineados.
- **Rejected:** copiar "Hall y portería" del canvas (rompe VC-031); `width: max-content` (nombres largos
  de vecinos ensanchan columnas y disparan scroll con pocos deptos).
- **Consequences:** ninguno es par texto/fondo (NFR-003 sin cambios). `corte.grilla` conserva su forma.

## D-015: La decisión viaja en campos ocultos entre vista previa y confirmación  (Iteration 6)
- **Context:** FR-059 a FR-062 piden mostrar una vista previa en `confirm_dialog` y luego ejecutar
  `servicio.decidir` al confirmar, sin guardar estado mutable del caso en la cookie (~4 KB) ni en memoria
  del servidor.
- **Decision:** `POST /casos/{id}/vista-previa` valida con `servicio.armar_decision`, calcula
  `servicio.vista_previa` y devuelve `confirm_dialog` con tres campos ocultos (`accion`, `mensaje_final`,
  `motivo`) + `csrf_token`. `POST /casos/{id}/decision` vuelve a armar y validar la `DecisionAdmin` con
  `servicio.armar_decision(..., sesion)` (ignorando cualquier autor que mande el navegador; además
  `servicio.decidir` fija `sesion.email`). En el formulario de decisión, los textareas de Modificar y
  Rechazar usan nombres distintos (`mensaje_modificar`, `mensaje_rechazar`) para que el textarea oculto
  precargado de Modificar no contamine un rechazo sin respuesta.
- **Rejected:** guardar la decisión pendiente en la cookie o en un dict en memoria (se pierde al reiniciar
  o choca con pestañas múltiples).
- **Consequences:** el flujo es sin estado en el servidor y re-validable; si se manipulan los campos
  ocultos, `armar_decision` devuelve 422.

## D-016: Tokens del diálogo modal y 422 con `HX-Retarget`  (Iteration 6)
- **Context:** D-007 exige llevar los valores del canvas a `tokens.css` y §7.3; además, el formulario de
  decisión apunta por HTMX a `#caso-confirmacion` (para abrir el diálogo en 200), pero en 422 (FR-118)
  debe reemplazar el propio formulario `#caso-decision` con los errores sin abrir diálogo.
- **Decision:** se agregan `--color-backdrop rgb(28 26 39 / 0.35)` y
  `--shadow-dialog 0 30px 80px rgb(40 24 90 / 0.25)` en `tokens.css` y §7.3 (spec v0.8). Las respuestas
  422 de `/vista-previa` devuelven `partials/caso_decision.html` con `HX-Retarget: #caso-decision` y
  `HX-Reswap: outerHTML`; los errores inesperados en `servicio.decidir` (FR-117) responden 200 con
  `partials/caso_confirmacion.html` (`abierto=True`) para que HTMX reemplace el diálogo manteniéndolo
  abierto con el `alert` de tipo `danger`.
- **Rejected:** devolver 500 en FR-117 (por FR-116, HTMX no reemplaza contenido en 5xx y el `alert` no
  se vería dentro del diálogo); valores literales en `confirm_dialog.css` (rompen VC-130).
- **Consequences:** ninguno es par texto/fondo (NFR-003 sin cambios). `confirm_dialog` queda listo para
  reusarse en bajas (iteraciones 7–9).

## D-017: El archivo revisado de Documentos vive en memoria del servidor entre `/revisar` y `/confirmar`  (Iteration 9)
- **Context:** FR-101 a FR-103 separan revisar el `.md` de confirmarlo. Un reglamento supera el límite
  de ~4 KB de la cookie de sesión, y `documentos.original` debe conservar los bytes exactos subidos
  (incluyendo CRLF).
- **Decision:** `app.state.revisiones` (`RevisionesPendientes`, en memoria del proceso, un solo worker §7.6)
  guarda los bytes, nombre, tipo y `consorcio_id` indexados por `(sid, revision_id)` con TTL de 30 min y
  tope de 5 revisiones por sesión. El formulario de confirmación solo envía el `revision_id` en un campo
  oculto + `csrf_token`; al confirmar se re-valida en `panel.documentos.confirmar` y se borra la entrada.
- **Rejected:** meter el archivo en la cookie (límite de ~4 KB); reenviarlo en base64 dentro del HTML
  (infla la respuesta y duplica tráfico); escribir archivos temporales en `data/`.
- **Consequences:** reiniciar el servidor vence las revisiones en curso (devuelve 422 pidiendo volver a
  subir); el aislamiento queda asegurado por `sid` + `consorcio_id` y nunca crece sin cota.
