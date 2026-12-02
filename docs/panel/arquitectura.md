# Arquitectura del panel web

El panel vive en `eliseo/web/` y es una aplicación server-rendered construida con FastAPI, plantillas Jinja2, HTMX y CSS propio sin pasos de build ni dependencias de Node.

## Capas y separación de responsabilidades

```
Navegador (HTML + HTMX + app.js mínimo)
   │
   ▼
eliseo/web/rutas/          validación HTTP, sesión, selección de plantilla
   │  ├── bandeja.py       presentación de la bandeja (grupos, selección, estados)
   │  ├── corte.py         armado de la grilla de pisos y deptos
   │  └── formularios.py   conversión de errores de validación a 422
   ▼
eliseo/panel/{servicio,padron,documentos}.py
eliseo/cuentas.py · eliseo/grafo/runtime.py · eliseo/plataforma/escritura.py
```

**Funciona así porque** toda la lógica de negocio y las reglas de aislamiento ya viven y están probadas en los módulos de servicio. Las rutas web nunca ejecutan SQL ni deciden reglas del dominio; solo validan formato HTTP, llaman al servicio con la `Sesion` del usuario y eligen qué plantilla o fragmento dibujar. Las únicas transformaciones dentro de `eliseo/web/` son de presentación pura (agrupar unidades por piso, ordenar columnas, dar formato a fechas y números).

Los archivos estáticos (HTMX 2.0.7 y las fuentes Plus Jakarta Sans y JetBrains Mono con licencia OFL) se sirven localmente desde `eliseo/web/static/` para no depender de dominios de terceros ni de una cadena de compilación frontend.

## Sesión, edificio activo, CSRF y manejo de errores

### Sesión en cookie firmada más registro en memoria

La sesión usa `SesionMiddleware` (subclase de `SessionMiddleware` de Starlette) con cookie `eliseo_sesion` (`HttpOnly`, `SameSite=Lax`, vencimiento de 12 horas sin uso) más un registro en memoria `app.state.sesiones` (`SesionesAbiertas`).

**Funciona así porque** una cookie firmada por sí sola sigue siendo válida hasta su vencimiento aunque el usuario cierre sesión. Al guardar los `sid` abiertos en memoria y borrar el suyo en `POST /salir`, cualquier copia anterior de la cookie deja de funcionar de inmediato sin agregar tablas nuevas a la base. En cada pedido autenticado, `sesion_actual` relee la cuenta con `cuentas.sesion_de` (si la cuenta fue borrada, limpia la sesión y redirige a `/ingreso`) y actualiza la marca `uso` para que la cookie se vuelva a firmar con 12 horas nuevas. Además, `SesionMiddleware` agrega el atributo `Secure` al `Set-Cookie` cuando el host no es local (`localhost`, `127.0.0.1`, `::1`), así el mismo proceso sirve tanto en desarrollo local por HTTP como detrás de HTTPS.

- **Alternativas descartadas:** lista de sesiones revocadas en memoria (un reinicio volvería a aceptar cookies cerradas); tabla de sesiones en la base (obliga a cambiar el esquema compartido con el bot).

### Edificio activo y pantallas que dependen del edificio

El `consorcio_id` activo se guarda en la cookie bajo la clave `edificio`, pero nunca se confía a ciegas en él: `edificio_activo` lo valida en cada pedido contra `servicio.consorcios(sesion)` (cacheado una vez por pedido en `request.state`) y, si falta o dejó de pertenecer a la administración, cae al primero por nombre.

**Funciona así porque** un edificio puede darse de baja mientras el usuario tiene la sesión abierta, y el servidor es siempre quien decide el alcance. Las rutas que necesitan un edificio declaran `Depends(requiere_edificio)`: si la administración no tiene edificios activos, lanza `SinEdificio` y un manejador global dibuja `pages/bienvenida.html`. Del mismo modo, dejar escapar `servicio.NoEncontrado` pasa por un manejador global que responde `404` con la misma página "No existe" tanto para recursos inexistentes como para los de otra administración.

### Protección CSRF global y URLs sin datos personales

`verificar_csrf` está registrada como dependencia global en `FastAPI(dependencies=[...])`. Actúa en todo `POST` y compara en tiempo constante el token de la sesión contra el encabezado `X-CSRF-Token` (que `app.js` inyecta en todos los pedidos HTMX leyendo `<meta name="csrf-token">`) o contra el campo oculto `csrf_token` de los formularios HTML. Las únicas rutas `POST` exentas en `POST_SIN_CSRF` son `/ingreso` (todavía no hay sesión) y `/vecinos/seleccion` (no modifica datos; es `POST` únicamente para que el teléfono del vecino viaje en el cuerpo y nunca en la URL ni en logs).

**Funciona así porque** una dependencia global hace imposible olvidarse de proteger una ruta nueva, y a diferencia de un middleware no consume el stream del cuerpo del formulario.

### Orden de middlewares y errores no previstos

Los middlewares se envuelven en este orden desde afuera hacia adentro:

1. `Cabeceras`: agrega `Server-Timing: app;dur=<ms>` a cada respuesta y `Cache-Control: no-store` fuera de `/static/` (para que el botón Atrás tras salir no muestre pantallas en caché).
2. `SesionMiddleware`: lee y firma la cookie.
3. `Errores`: captura cualquier excepción no prevista, la registra con `log.exception` y un identificador de 8 caracteres hexadecimales, y responde `500` con el layout correspondiente (autenticado o público) o, si es HTMX, con `500` vacío más `HX-Trigger` para el toast.

**Funciona así porque** el manejador de excepciones interno de Starlette corre por fuera de la sesión y vuelve a lanzar la excepción; poner `Errores` adentro de la sesión permite elegir el layout correcto y evita exponer trazas al navegador.

### Flujos de dos pasos sin inflar la cookie

- **Código del chat de avisos (`/configuracion/codigo-avisos`):** responde el bloque `#codigo-avisos` directo por HTMX (o la página entera sin HTMX) sin guardar el código en la cookie ni en la URL, porque la cookie es legible por quien tenga acceso al navegador.
- **Decisión de un caso (`/casos/{id}/vista-previa` → `/casos/{id}/decision`):** la vista previa viaja en campos ocultos (`accion`, `mensaje_final`, `motivo`) dentro del diálogo de confirmación y `/decision` vuelve a validar y armar la `DecisionAdmin` con `servicio.armar_decision(..., sesion)`, tomando el autor siempre desde la sesión. Los campos de texto de Modificar y Rechazar llevan nombres distintos (`mensaje_modificar` y `mensaje_rechazar`) para que el texto precargado de Modificar no contamine un rechazo sin respuesta. Así el flujo no guarda estado mutable en el servidor ni choca entre pestañas.
- **Subida de documentos (`/documentos/revisar` → `/documentos/confirmar`):** un reglamento supera el límite de ~4 KB de la cookie y hay que conservar los bytes exactos para el archivo original. Por eso `app.state.revisiones` (`RevisionesPendientes`) guarda los bytes en memoria del proceso indexados por `(sid, revision_id)` con un TTL de 30 minutos y un tope de 5 revisiones por sesión; al formulario solo viaja el `revision_id` opaco. Se descartó reenviar el archivo en base64 en el HTML o escribir temporales en `data/`.

## Componentes y estilos

### Catálogo, convención de archivos y clases BEM

Todo elemento de interfaz que se repite vive como macro Jinja en `eliseo/web/templates/components/<nombre>.html` (snake_case), con un macro principal del mismo nombre y un archivo CSS hermano en `eliseo/web/static/css/components/<nombre>.css`.

- La raíz de cada componente lleva la clase `c-<nombre-en-kebab>`, sus partes `c-<nombre>__<parte>` y sus variantes `c-<nombre>--<variante>`. El CSS de un componente solo declara selectores con su propio prefijo; para componer otro componente adentro, llama a su macro sin sobreescribirle estilos desde afuera.
- Las plantillas de páginas (`templates/pages/`), parciales (`templates/partials/`) y layouts (`templates/layouts/`) **componen** macros y no escriben `<button>`, `<input>`, `<select>` ni `<textarea>` directamente, garantizando tamaños de toque (44 × 44 px), foco y estados consistentes.
- Cada página tiene una raíz `p-<pagina>` y un archivo `static/css/pages/<pagina>.css` que **solo ubica** (flex, grid, anchos, huecos) y no declara colores, tipografía, bordes ni sombras.
- Todos los íconos son SVG en línea servidos desde `components/icon.html` (trazo `currentColor`), sin emojis ni símbolos Unicode como íconos.
- El corte del edificio (`eliseo/web/corte.py` + `building_elevation`) comparte la misma representación de grilla para la bandeja completa, la tarjeta de ubicación del caso (columna de hasta 2 pisos arriba y 1 abajo) y la miniatura en `/edificios`. Cuando no hay unidades en piso 0, la fila PB se dibuja como una franja neutra con solo la etiqueta "PB". Para edificios con muchos departamentos, `.c-building-elevation--completa` aplica `overflow-x: auto` sobre un cuerpo de ancho mínimo `calc(var(--columnas) * 96px + 32px)`, manteniendo alineados techo, pisos, PB y letras sin ensanchar el documento.

### `components.css` generado al arrancar

Cada página carga cuatro hojas de estilo en orden fijo: `tokens.css`, `base.css`, `components.css` y `pages/<pagina>.css`. Al arrancar, `crear_app()` concatena `static/css/components/*.css` en orden alfabético para generar `static/css/components.css` (listado en `.gitignore`).

**Funciona así porque** reduce todos los componentes a un solo pedido HTTP sin introducir un paso de build ni herramientas de frontend.

### `tokens.css` y qué se puede escribir literal

`eliseo/web/static/css/tokens.css` es el único archivo que define variables globales en `:root` (paleta de marca, superficies, textos, estados, espaciado, radios, tipografía en `rem`, sombras, `--tap: 44px` y `--focus-ring`).

Fuera de `tokens.css`:
- **Siempre con `var(--…)`:** colores, `font-size` (todos vía `--text-*` en `rem`), `padding`, `margin`, `gap` y `border-radius` (salvo `0`, porcentajes o `auto`).
- **Permitido literal:** anchos de borde (`1px`, `2px`), dimensiones propias de un componente (por ejemplo el ancho de una columna o un campo corto) y porcentajes.
- **Uso del violeta (`--color-brand*`):** reservado a acciones, selección y marca (`base.css` y componentes interactivos/de marca). Los estados usan sus propias variables semánticas (`--color-urgente-*`, `--color-pendiente-*`, etc.) y el simulador usa `--color-inverse-*` para las burbujas del vecino, evitando mezclar señal de acción con señal de estado.

## Idioma e internacionalización

Todo texto visible de la capa web —incluidos `aria-label`, `placeholder`, `title` y `alt`— pasa por `_()` o `ngettext()` de Babel dentro de `{{ … }}` (no se usan bloques `{% trans %}`). El único locale activo hoy es `es_AR`, y `eliseo/web/i18n.py` expone además los filtros Jinja `fecha`, `fecha_hora`, `hace` (tiempo relativo) y `decimal4` (coma decimal con 4 cifras, por ejemplo `0,0850`). Los mensajes que llegan de los módulos de servicio (`DatoInvalido`, validaciones de documentos) se muestran tal cual, sin traducir.

### Cómo agregar un texto nuevo

1. Escribí el literal directamente dentro de `{{ _("Tu texto") }}` o `_("Tu texto")` en Python (no pases constantes ni variables dentro de `_()`, porque `pybabel extract` no las detecta).
2. Ejecutá `.venv/bin/python -m eliseo.web.i18n`. El comando extrae los textos según `babel.cfg`, actualiza `eliseo/web/locales/es_AR/LC_MESSAGES/messages.po` y completa `msgstr` para `es_AR`.
3. Al arrancar `crear_app()`, el `.po` se compila automáticamente a `.mo` (que no se versiona para evitar desincronizaciones).

### Cómo se agregaría otro idioma

La estructura ya está lista para sumar otro locale sin tocar plantillas: crear el nuevo catálogo con `pybabel init -i messages.pot -d eliseo/web/locales -l <locale>`, traducir sus `msgstr`, compilarlo en `i18n.compilar_catalogo()` y leer el idioma preferido en `i18n` desde la sesión o el encabezado `Accept-Language`.

## HTMX y JavaScript mínimo

### Una ruta, dos respuestas

Cada ruta `GET` de página devuelve el documento HTML completo si el pedido es normal y solo el bloque de contenido si trae `HX-Request: true`. Los `GET` de fragmento (`/bandeja/lista`, `/bandeja/detalle`) pedidos sin `HX-Request` redirigen con `303` a la URL de página equivalente (`/?grupo=…&sel=…`) para que toda vista sea enlazable. Las descargas (fotos, originales y plantillas) devuelven el mismo archivo en ambos casos.

### Bandeja, fragmentos fuera de banda y refresco

La bandeja identifica la selección en la URL con `sel=<tipo>-<id>` (`caso`, `derivacion` o `unidad`). Al elegir una fila o una celda del corte, HTMX reemplaza `#bandeja-detalle` y actualiza `#bandeja-filas` y `#bandeja-corte` fuera de banda (`hx-swap-oob`) sin reemplazar la página entera ni perder la posición de desplazamiento. El refresco cada 30 segundos vive en un nodo dentro de `#bandeja-filas` con `hx-trigger="every 30s [document.visibilityState === 'visible']"` y apunta a `/bandeja/lista` conservando `grupo` y `sel`.

### Toasts y respuestas 422

- **Toasts:** en respuestas HTMX el servidor envía `HX-Trigger: {"toast": {"mensaje": "…"}}`; después de una redirección `303`, guarda el texto una sola vez en la sesión (`toast_despues`) para mostrarlo en la página siguiente.
- **Errores de validación (`422`):** `app.js` configura `htmx.config.responseHandling` para que HTMX reemplace el contenido en respuestas `422` (y no en otros `4xx`/`5xx`). El helper `formularios.error_dato_invalido` devuelve `422` con el fragmento del formulario, el error del servicio tal cual y lo escrito por el usuario. En la decisión del caso, `/vista-previa` devuelve `422` con `HX-Retarget: #caso-decision` y `HX-Reswap: outerHTML` para redibujar el formulario sin abrir el diálogo; si falla la ejecución en `/decision` con un error inesperado, responde `200` con el diálogo abierto y un `alert` de tipo `danger` para que el usuario no pierda el contexto.

### Qué queda en `static/js/app.js`

`app.js` contiene únicamente lo que HTMX no resuelve por sí solo y **no tiene textos propios** (todo texto llega del servidor en atributos `data-*` o encabezados): inyección de `X-CSRF-Token`, temporizador de cierre de toasts, apertura/cierre con teclado del selector de edificio, alternancia de campos del formulario de decisión, ciclo de vida y trampa de foco de `<dialog>` en `confirm_dialog`, clonado/borrado de filas y cálculo en vivo de coeficientes en tablas editables, y actualización del enlace de plantilla en Documentos.
