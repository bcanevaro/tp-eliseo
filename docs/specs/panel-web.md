# Spec: Panel web de la administración (FastAPI + Jinja + HTMX)

| | |
|---|---|
| Versión | 0.10 |
| Última actualización | 2026-12-07 |
| Estado | Borrador para revisión |
| Dueño | Federico Viera |
| Referencia visual | Canvas "Eliseo Panel": https://claude.ai/artifact/GbJ7qRPxrvfuYgpvJXw4jv |

Si el canvas y esta spec no coinciden, manda esta spec.

## 1. Purpose

El panel de la administración hoy es un script de Streamlit (`eliseo/panel/app.py`). Streamlit no permite el diseño acordado (modo día, blanco y violeta, corte del edificio, tres columnas), no tiene URLs por pantalla y obliga a reejecutar todo el script en cada clic. Esta spec reemplaza ese script por una app web server-rendered con FastAPI, plantillas Jinja y HTMX, **con exactamente las mismas funcionalidades que existen hoy**. La lógica de negocio no cambia: la nueva capa web llama a los mismos módulos de servicio (`eliseo/panel/servicio.py`, `padron.py`, `documentos.py`, `eliseo/cuentas.py`). Se benefician las administradoras y auxiliares que usan el panel todos los días, y el equipo, que pasa a tener un frontend con componentes reutilizables, estilos centralizados en variables y textos listos para traducir.

## 2. Scope

### In

- Paquete nuevo `eliseo/web/` con la app FastAPI, plantillas Jinja, componentes, estilos, scripts estáticos y catálogo de traducciones (estructura en §7.1).
- Todas las pantallas y acciones que existen hoy en el panel de Streamlit, rediseñadas según el canvas: ingreso, cierre de sesión, selector de edificio, bandeja con sus 5 grupos, detalle y decisión de un caso con confirmación, detalle y respuesta de una derivación, historial de casos, edificio (datos, unidades, baja, alta de edificio nuevo), vecinos (alta, edición, baja), documentos (lista, subida con revisión, original, baja de acta, reintento de indexación, plantillas), chat de avisos (estado y código de vinculación) y simulador de vecino.
- Una pantalla de lista de edificios y una página de configuración, que reorganizan funciones que hoy están en la barra lateral, sin agregar operaciones.
- Cambios de presentación respecto de hoy, todos sin operaciones nuevas: la bandeja se actualiza sola cada 30 s en lugar del botón "Actualizar" (FR-026); la bandeja abre con el primer elemento seleccionado (FR-029); la tarjeta "Ubicación" del caso (FR-055); el total de coeficientes se recalcula mientras se edita (FR-080); la barra de reparto de expensas (FR-084); un edificio recién creado, o el de un caso o ficha que se abre, queda como edificio activo (FR-011, FR-083); la marca opcional "Unidad de arriba" en el corte (FR-036).
- El corte del edificio en la bandeja, armado solo con datos que el panel ya obtiene (unidades del padrón y elementos de la bandeja).
- Carpeta de componentes Jinja reutilizables, con una clase CSS raíz y un archivo CSS por componente y por página.
- Un archivo global de variables CSS (`tokens.css`) del que heredan todos los componentes y páginas.
- Internacionalización de todos los textos de la capa web con catálogo `es_AR`.
- Un único cambio de datos en la capa de servicio: `Item` gana el campo `unidad_id` (§7.4).
- Cambio de texto del bot para teléfonos no registrados y eliminación de la derivación `telefono_no_registrado`, que hoy nadie ve (FR-090, FR-091).
- Retiro de Streamlit: borrar `eliseo/panel/app.py`, la dependencia y sus tests `AppTest`, y actualizar Dockerfile, docker-compose, README y `openspec/config.yaml`.

### Out

- **Cualquier funcionalidad que no exista hoy.** En particular, aunque hayan aparecido en versiones anteriores del canvas:
  - cambiar de administración con un mismo perfil (una cuenta sigue perteneciendo a una sola administración);
  - una bandeja que junte todos los edificios;
  - búsqueda global, filtros, búsqueda o paginación en el historial de casos;
  - deshacer un envío, cerrar un caso, reclasificar o reanalizar un caso rechazado, reintentar un análisis fallido;
  - vista de mensajes salientes, criterios del mediador editables, lista o borrado de precedentes, lista de pedidos, lista del equipo, aviso de prueba al chat;
  - teléfonos no registrados en la bandeja;
  - estado de vinculación a Telegram por vecino, último mensaje por vecino, nombre del chat de avisos vinculado.
- Modo oscuro (las variables quedan preparadas, no se implementa).
- Idiomas distintos de `es_AR` (la infraestructura queda lista, no se traducen otros).
- Traducción de los mensajes que generan los módulos de servicio (`DatoInvalido`, validaciones de documentos, errores de Pydantic): se muestran tal como llegan, en español.
- Recuperación o cambio de contraseña, roles, perfiles.
- Actualización en tiempo real por WebSocket o SSE.
- Cambios en las reglas de negocio de los módulos de servicio, del grafo, de los agentes o del bot, salvo FR-090 y FR-091.
- Build de frontend con Node, bundlers o frameworks JS.

## 3. Actors

| Actor | Descripción | Permisos |
|---|---|---|
| Visitante | Persona sin sesión válida | Solo ver `/ingreso`, enviar credenciales y descargar archivos estáticos |
| Administrador | Titular o auxiliar con cuenta de una administración (mismos permisos para ambos, como hoy) | Leer y modificar solo los edificios activos de su administración; decidir casos; responder y descartar derivaciones; gestionar padrón y documentos; generar código de chat de avisos |
| Presentador de demo | Un administrador con el modo demo encendido (`ELISEO_DEMO=1`) | Además, usar el simulador de vecino |
| Operador | Equipo de Eliseo | Crea administraciones y cuentas por CLI (`scripts/alta_administracion.py`); sin cambios en esta spec |
| Vecino | Usa el bot de Telegram | No usa el panel; recibe por Telegram lo que el administrador aprueba o responde |

## 4. Functional Requirements

Prioridad MoSCoW: **M** = Must, **S** = Should, **C** = Could.

### 4.1 Sesión y edificio activo

- **FR-001 (M)** Given un visitante sin sesión, When pide cualquier ruta salvo `/ingreso` y `/static/*`, Then recibe una redirección 303 a `/ingreso`; si el pedido es de HTMX, recibe 204 con el encabezado `HX-Redirect: /ingreso`.
- **FR-002 (M)** Given el formulario de ingreso, When el visitante envía email y contraseña correctos, Then el sistema crea la sesión con `cuentas.autenticar` y redirige a `/`.
- **FR-003 (M)** Given el formulario de ingreso, When las credenciales no son válidas, Then la página vuelve a mostrarse con el mensaje "Email o contraseña incorrectos" (desde el catálogo), sin decir cuál de los dos falló, conserva el email escrito, deja vacía la contraseña y no crea sesión.
- **FR-004 (M)** Given una sesión válida, When el administrador elige "Salir" en la barra superior o "Cerrar sesión" en Configuración, Then la sesión se borra y el navegador va a `/ingreso`; volver atrás o recargar no muestra datos.
- **FR-005 (M)** Given una sesión cuya cuenta ya no existe, When llega cualquier pedido, Then el sistema borra la sesión y responde como en FR-001.
- **FR-006 (M)** Given una sesión válida, When se muestra cualquier página autenticada, Then la barra superior incluye el selector de edificio con exactamente los edificios activos de la administración de la sesión (`servicio.consorcios`), ordenados por nombre.
- **FR-007 (M)** Given el selector de edificio, When el administrador elige otro edificio, Then el edificio activo queda guardado en la sesión y el navegador recarga la página actual con los datos de ese edificio; si la página actual es `/casos/{id}`, va a `/`; si es `/edificios/{id}`, va a la ficha del edificio elegido.
- **FR-008 (M)** Given una sesión sin edificio activo guardado, When se muestra una página que depende del edificio, Then el edificio activo es el primero de la lista de FR-006.
- **FR-009 (M)** Given una administración sin edificios activos, When el administrador abre cualquier página salvo Edificios y Configuración, Then ve el estado vacío "Bienvenida" con un botón a "Nuevo edificio" y ningún otro contenido.
- **FR-010 (M)** Given cualquier ruta que recibe el id de un caso, una derivación, un edificio, una unidad, un vecino o un documento, When el recurso no existe o es de otra administración, Then la respuesta es 404 con la misma página "No existe" en ambos casos.
- **FR-011 (M)** Given un caso o un edificio de la administración que no es el edificio activo, When el administrador abre `/casos/{id}` o `/edificios/{id}`, Then el edificio de ese recurso pasa a ser el activo.

### 4.2 Bandeja (`/`)

- **FR-020 (M)** Given el edificio activo, When el administrador abre `/`, Then ve la franja de resumen, la lista de la bandeja, el corte del edificio y el panel de detalle (canvas, artboard "Inicio").
- **FR-021 (M)** Given `servicio.bandeja` del edificio activo, When se arma la lista, Then muestra los elementos de los 5 grupos en este orden: urgencias, dictámenes por aprobar, consultas sin fuente, piden una persona, reclamos incompletos; dentro de cada grupo, en el orden que devuelve el servicio.
- **FR-022 (M)** Given la franja de resumen, When se muestra, Then incluye un contador por grupo con la cantidad de elementos de ese grupo.
- **FR-023 (M)** Given un contador de grupo, When el administrador lo activa, Then la lista muestra solo ese grupo y el contador queda marcado como activo; activarlo de nuevo, o usar "Ver todo", vuelve a mostrar todos los grupos.
- **FR-024 (M)** Given un grupo sin elementos, When se muestra la lista filtrada por ese grupo, Then aparece el estado vacío "Nada pendiente".
- **FR-025 (M)** Given que hay al menos una urgencia y la administración no tiene chat de avisos vinculado, When se muestra la bandeja, Then aparece un aviso que lleva a Configuración para vincularlo.
- **FR-026 (M)** Given la bandeja abierta y la pestaña del navegador visible, When pasan 30 segundos, Then la lista y los contadores se vuelven a pedir al servidor y se reemplazan sin perder el filtro ni el elemento seleccionado. Reemplaza al botón "Actualizar" de hoy.
- **FR-027 (M)** Given un elemento de la lista, When el administrador lo elige, Then el panel de detalle muestra ese elemento (FR-040 a FR-044), la celda de su unidad queda marcada en el corte y la URL cambia a `/?sel=<tipo>-<id>`.
- **FR-028 (M)** Given la URL `/?sel=<tipo>-<id>` de un elemento que sigue pendiente, When se abre directamente, Then la página muestra ese elemento seleccionado; si el elemento ya no está en la bandeja, la página abre sin selección y sin error.
- **FR-029 (M)** Given que no hay elemento seleccionado, When se abre `/`, Then queda seleccionado el primer elemento de la lista; si la bandeja está vacía, el panel de detalle muestra "Nada pendiente".

### 4.3 Corte del edificio

- **FR-030 (M)** Given las unidades del edificio activo (`padron.unidades`), When se dibuja el corte, Then hay una fila por piso, de mayor a menor, y una columna por depto distinto del edificio, en orden alfabético; una combinación piso-depto sin unidad deja un hueco que no se puede activar.
- **FR-031 (M)** Given unidades con piso 0, When se dibuja el corte, Then forman la fila "PB"; si no hay unidades en piso 0, la fila PB se dibuja como una franja neutra con la etiqueta "PB" y sin texto adicional.
- **FR-032 (M)** Given una unidad con uno o más elementos en la bandeja, When se dibuja su celda, Then toma el color y el texto de estado del elemento de mayor prioridad según el orden de FR-021, y muestra la cantidad de elementos si son más de uno.
- **FR-033 (M)** Given una unidad sin elementos en la bandeja, When se dibuja su celda, Then muestra la etiqueta de la unidad y el nombre del primer vecino registrado, o nada si no tiene vecinos.
- **FR-034 (M)** Given una celda con elementos, When el administrador la activa, Then se selecciona el elemento de mayor prioridad de esa unidad (como en FR-027).
- **FR-035 (M)** Given una celda sin elementos, When el administrador la activa, Then el panel de detalle muestra la unidad: etiqueta, vecinos registrados, "Nada pendiente en esta unidad" y un enlace a la ficha del edificio.
- **FR-036 (C)** Given un caso seleccionado, When existe la unidad del piso inmediato superior con el mismo depto, Then esa celda se marca como "Unidad de arriba".
- **FR-037 (M)** Given el corte, When se muestra, Then incluye una leyenda con los 5 estados de FR-021, y cada celda tiene un nombre accesible con su etiqueta y su estado.
- **FR-038 (M)** Given un edificio con más de 8 deptos distintos, When se dibuja el corte, Then el corte se desplaza horizontalmente dentro de su tarjeta y la página no.

### 4.4 Panel de detalle de la bandeja

- **FR-040 (M)** Given una derivación seleccionada (urgencia, sin fuente, hablar con la administración, no entendido), When se muestra el detalle, Then incluye el tipo, unidad, nombre y teléfono del vecino, fecha de creación, el texto del vecino y, para "sin fuente", la frase "El bot no encontró una fuente que responda esto y no contestó."
- **FR-041 (M)** Given una derivación pendiente seleccionada, When el administrador escribe una respuesta y elige "Enviar respuesta", Then se llama a `servicio.responder_derivacion`, el elemento sale de la bandeja y aparece el aviso "Respuesta encolada para el vecino."; con el texto vacío, el botón está deshabilitado.
- **FR-042 (M)** Given una derivación pendiente seleccionada, When el administrador elige "Marcar como resuelta sin responder", Then se llama a `servicio.descartar_derivacion`, el elemento sale de la bandeja y aparece un aviso de confirmación.
- **FR-043 (M)** Given un caso por aprobar seleccionado, When se muestra el detalle, Then incluye número de caso, unidad, vecino, descripción del reclamo, versión del dictamen, cantidad de hipótesis, resultado del verificador de citas, recomendación y el botón "Revisar y decidir" que lleva a `/casos/<id>`.
- **FR-044 (M)** Given un reclamo incompleto seleccionado, When se muestra el detalle, Then incluye ambiente, desde cuándo, si gotea y cantidad de fotos (con "—" en lo que falta), la frase "Todavía no hay dictamen para este caso" y un enlace a `/casos/<id>`, sin acciones.

### 4.5 Caso (`/casos/<id>`)

- **FR-050 (M)** Given un caso de la administración, When el administrador abre `/casos/<id>`, Then ve encabezado (número, título, estado, unidad, vecino, teléfono), el reclamo (descripción, ambiente, desde, gotea, fotos) y, si hay dictamen, el dictamen completo: hechos, afirmaciones sin evidencia, hipótesis con citas, a favor, en contra, lo que la confirmaría, recomendación, mensaje propuesto y resultado del verificador.
- **FR-051 (M)** Given un caso con fotos guardadas en disco, When se muestra el reclamo, Then cada foto se ve como miniatura servida por `/casos/<id>/fotos/<n>`, ruta que aplica el aislamiento de FR-010.
- **FR-052 (M)** Given un caso sin dictamen, When se abre, Then en lugar del dictamen aparece "Todavía no hay dictamen para este caso."
- **FR-053 (M)** Given el dictamen, When se muestra, Then todo su contenido queda marcado con la etiqueta "Escrito por la IA · revisalo antes de aprobar".
- **FR-054 (M)** Given una cita de una hipótesis, When el administrador la despliega, Then ve el texto de la fuente (`servicio.detalle_caso`); una cita que el verificador rechazó se muestra con su motivo y un ícono distinto del de las verificadas.
- **FR-055 (M)** Given la ubicación del caso, When se abre, Then hay una tarjeta "Ubicación" con un corte reducido de la columna de la unidad (hasta 2 pisos arriba y 1 abajo, si existen), armado con `padron.unidades`.
- **FR-056 (M)** Given un caso que espera decisión (`esperando_decision` y estado PENDIENTE_APROBACION), When se muestra, Then el panel "Tu decisión" ofrece Aprobar, Modificar y Rechazar, con Aprobar elegido al abrir.
- **FR-057 (M)** Given la opción Modificar, When se elige, Then aparece un campo "Mensaje al vecino" con el mensaje propuesto por la IA ya escrito.
- **FR-058 (M)** Given la opción Rechazar, When se elige, Then aparecen "Motivo del rechazo (obligatorio)" y "Tu respuesta al vecino (opcional)", y "Revisar y confirmar" queda deshabilitado mientras el motivo esté vacío.
- **FR-059 (M)** Given una acción elegida, When el administrador toca "Revisar y confirmar", Then se abre un diálogo con la vista previa de `servicio.vista_previa`: destinatario y canal, texto exacto que sale (o "No se le envía ningún mensaje al vecino."), pedido que se crea y motivo si es rechazo.
- **FR-060 (M)** Given que el vecino no tiene Telegram vinculado (`canal_vinculado` falso), When se abre el diálogo, Then incluye el aviso "Este vecino no tiene Telegram vinculado: el mensaje queda en cola hasta que escriba al bot."
- **FR-061 (M)** Given el diálogo de confirmación, When el administrador elige "Cancelar", Escape o un clic fuera del diálogo, Then el diálogo se cierra y no se registra nada.
- **FR-062 (M)** Given el diálogo de confirmación, When el administrador elige "Confirmar y enviar", Then se llama a `servicio.decidir`, el botón muestra un indicador de progreso hasta la respuesta y, al terminar, el panel muestra el estado resultante con el aviso "Caso #N: <estado>".
- **FR-063 (M)** Given un caso que ya tiene decisión, When llega otro "Confirmar y enviar" para el mismo caso, Then no se ejecuta nada y aparece "El caso #N ya tenía una decisión: no se ejecutó nada de nuevo."
- **FR-064 (M)** Given un caso que no espera decisión, When se abre, Then en lugar del panel de decisión se muestra el registro: cada decisión con acción, autor, fecha, motivo y mensaje final; cada pedido creado; y el precedente guardado, si existe.

### 4.6 Casos (`/casos`)

- **FR-070 (M)** Given el edificio activo, When el administrador abre `/casos`, Then ve una tabla con los casos de `servicio.historial` (hasta 20): número, unidad, estado y fecha de actualización, cada fila enlazada a `/casos/<id>`.
- **FR-071 (M)** Given un edificio sin casos en el historial, When se abre `/casos`, Then aparece un estado vacío con un enlace a la bandeja.

### 4.7 Edificios

- **FR-075 (M)** Given la administración, When el administrador abre `/edificios`, Then ve una tarjeta por edificio activo con nombre, dirección (`padron.consorcio`), cantidad de unidades y cantidad de vecinos, y un botón "Nuevo edificio".
- **FR-076 (M)** Given una tarjeta, When el administrador la activa, Then ese edificio pasa a ser el activo (FR-007) y se abre `/edificios/<id>`.
- **FR-077 (M)** Given `/edificios/<id>`, When se abre, Then muestra el formulario "Datos del edificio" (nombre, dirección, teléfono de emergencias) y la tabla de unidades (piso, depto, coeficiente, vecinos, casos) de `padron.unidades`.
- **FR-078 (M)** Given el formulario de datos, When el administrador elige "Guardar datos", Then se llama a `padron.editar_consorcio` y aparece un aviso de confirmación; un error del servicio se muestra junto al formulario.
- **FR-079 (M)** Given la tabla de unidades, When el administrador agrega, cambia o quita filas y elige "Guardar unidades", Then se llama a `padron.guardar_unidades` con todas las filas; si el servicio lanza `DatoInvalido`, el mensaje se muestra sobre la tabla y no se guarda nada.
- **FR-080 (S)** Given la tabla de unidades, When cambia cualquier coeficiente, Then el total se recalcula en el navegador y se muestra en rojo si no da 1,0000; el servidor sigue siendo quien valida.
- **FR-081 (M)** Given una unidad con vecinos o casos, When se muestra su fila, Then no ofrece la acción de quitarla.
- **FR-082 (M)** Given "Dar de baja este edificio", When el administrador lo elige y confirma en el diálogo, Then se llama a `padron.baja_consorcio`, el edificio desaparece del selector y el edificio activo pasa a ser el primero restante.
- **FR-083 (M)** Given `/edificios/nuevo`, When el administrador completa nombre, dirección, teléfono de emergencias y unidades (una fila inicial 1°A con coeficiente 1,0000) y elige "Crear edificio", Then se llama a `padron.alta_consorcio`, el edificio nuevo pasa a ser el activo y se abre su ficha.
- **FR-084 (M)** Given la ficha de un edificio, When se muestra, Then incluye una barra con la proporción de cada unidad según su coeficiente.

### 4.8 Vecinos (`/vecinos`)

- **FR-085 (M)** Given el edificio activo, When el administrador abre `/vecinos`, Then ve la tabla de `servicio.vecinos` (unidad, nombre, teléfono) y el formulario "Agregar vecino"; sin vecinos, aparece un estado vacío.
- **FR-086 (M)** Given el formulario "Agregar vecino" con nombre, unidad y celular, When el administrador elige "Agregar", Then se llama a `padron.alta_vecino`; si el servicio rechaza el dato (celular inválido o repetido, nombre vacío), el mensaje se muestra junto al campo y el formulario conserva lo escrito.
- **FR-087 (M)** Given una fila de vecino, When el administrador la activa, Then el panel lateral muestra el formulario de edición con nombre, unidad y celular, "Guardar cambios" (`padron.editar_vecino`) y "Dar de baja" (`padron.baja_vecino`, con diálogo de confirmación).
- **FR-088 (M)** Given la página de vecinos, When se muestra, Then incluye el texto que explica que mudanzas, cambios de celular y bajas cierran como incompleto un reclamo a medio cargar, y que cambiar el celular obliga al vecino a compartir de nuevo su contacto.

### 4.9 Bot: teléfonos no registrados

- **FR-090 (M)** Given un número que comparte su contacto y no está en ningún padrón, When el bot responde, Then el texto dice que su número no figura en el registro y que se comunique con su administración para que lo agreguen, sin prometer que la administración fue avisada.
- **FR-091 (M)** Given el mismo caso, When el bot responde, Then no se crea ninguna derivación.

### 4.10 Documentos (`/documentos`)

- **FR-095 (M)** Given el edificio activo, When el administrador abre `/documentos`, Then ve la lista de `documentos.listar`: tipo, referencia, fecha, estado (vigente, reemplazado, de baja), indexado o no, quién lo subió y cuándo.
- **FR-096 (M)** Given que el edificio no tiene reglamento activo, When se abre la página, Then aparece el aviso "Este edificio no tiene reglamento: el bot no puede responder consultas de reglamento."
- **FR-097 (M)** Given documentos activos sin indexar, When se abre la página, Then aparece un aviso con "Reintentar indexación", que llama a `documentos.reintentar_indexacion` y luego informa si funcionó.
- **FR-098 (M)** Given un documento, When el administrador elige "Original", Then se descarga el archivo de `documentos.original` con su nombre de archivo.
- **FR-099 (M)** Given un acta activa, When el administrador elige "Dar de baja" y confirma en el diálogo, Then se llama a `documentos.dar_de_baja` y la fila pasa a "De baja"; un reglamento no ofrece esa acción.
- **FR-100 (M)** Given el bloque "Subir un documento", When el administrador elige el tipo (Reglamento o Acta), Then puede descargar la plantilla de ese tipo.
- **FR-101 (M)** Given un archivo `.md` o un PDF con texto subido (el PDF se convierte al formato del corpus con `eliseo.pdf_documentos`, change `documentos-pdf`; un campo opcional da la fecha si el PDF no la dice), When el administrador lo envía, Then se llama a `documentos.revisar`; si hay errores, se listan con su línea y no se ofrece guardar.
- **FR-102 (M)** Given una revisión sin errores, When se muestra, Then incluye referencia, fecha, cantidad de artículos o puntos y una tabla con id, título, qué modifica y el comienzo del texto; si es un reglamento y hay uno vigente, aparece "Este reglamento va a reemplazar al vigente."
- **FR-103 (M)** Given la revisión, When el administrador elige "Confirmar", Then se llama a `documentos.confirmar`, el botón muestra progreso hasta la respuesta y aparece "<ref> guardado: el bot ya lo usa."; "Cancelar" vuelve al formulario vacío sin guardar nada.

### 4.11 Configuración (`/configuracion`)

- **FR-105 (M)** Given la administración, When el administrador abre `/configuracion`, Then ve si el chat de avisos está vinculado (`cuentas.chat_avisos`), el botón "Vincular chat de avisos" o "Cambiar de chat", sus datos de cuenta (nombre, email, administración) y "Cerrar sesión".
- **FR-106 (M)** Given el botón de vincular o cambiar, When el administrador lo elige, Then se llama a `cuentas.generar_codigo_avisos` y la página muestra el comando `/admin <código>`, que se puede seleccionar con un clic, y la aclaración "El código sirve una sola vez y vence a los 15 minutos."

### 4.12 Simulador de vecino (`/simulador`)

- **FR-110 (M)** Given `ELISEO_DEMO` distinto de `1`, When alguien pide `/simulador` o sus subrutas, Then la respuesta es 404 y la navegación no muestra "Simulador".
- **FR-111 (M)** Given el modo demo encendido, When el administrador abre `/simulador`, Then elige un vecino del edificio activo y ve la conversación con el mismo runtime que el bot (`runtime.procesar_mensaje`); al abrir la primera vez para un vecino, se vincula el usuario simulado con su teléfono, como hoy.
- **FR-112 (M)** Given la conversación, When el administrador escribe un mensaje, toca un botón de respuesta rápida o elige "Mandar foto", Then el mensaje se procesa y la respuesta del bot se agrega; los mensajes de la outbox para ese vecino aparecen después de la conversación, con "De la administración:" cuando corresponde.
- **FR-113 (M)** Given la conversación de un vecino, When el administrador navega a otra página y vuelve dentro de la misma sesión, Then la conversación sigue; se pierde al cerrar sesión o reiniciar el servidor, como hoy.

### 4.13 Errores

- **FR-115 (M)** Given un pedido que no es de HTMX, When la ruta lanza una excepción no prevista, Then la respuesta es 500 con la página "Algo falló. Probá de nuevo en un momento." (layout público si no hay sesión, layout app si la hay) y el log registra la excepción con un id que la página también muestra.
- **FR-116 (M)** Given un pedido de HTMX, When la ruta lanza una excepción no prevista, Then la respuesta es 500 sin reemplazar contenido, aparece el toast con el mismo texto de FR-115 y los botones vuelven a estar habilitados.
- **FR-117 (M)** Given el diálogo de confirmación de un caso, When `servicio.decidir` lanza una excepción distinta de `ValueError`, Then el diálogo sigue abierto con un `alert` de tipo `danger` que dice "No se pudo ejecutar la decisión. Revisá el estado del caso antes de reintentar." y un enlace que recarga el caso.
- **FR-118 (M)** Given un formulario enviado con datos que el servicio rechaza (`DatoInvalido`, `ValidationError`, errores de documentos), When responde la ruta, Then el estado es 422 y el cuerpo es el mismo fragmento del formulario con los errores y lo escrito por el usuario; HTMX está configurado para reemplazar contenido con respuestas 422.

### 4.14 Consumo de IA (`/consumo`, change `consumo-llm`)

Agregada después de la migración desde Streamlit (no existía en el panel anterior). Spec de comportamiento: `openspec/changes/consumo-llm/specs/consumo-llm/spec.md`.

- **FR-120 (M)** Given una sesión válida, When el administrador abre `/consumo`, Then ve el consumo de los modelos de lenguaje de **toda su administración** (no depende del edificio activo) en el período elegido, calculado por `eliseo.panel.consumo.resumen(sesion, periodo)`.
- **FR-121 (M)** Given la página, When se muestra, Then incluye `nav_pills` con los períodos "Últimos 30 días" (`?periodo=30d`, por defecto), "Este mes" (`mes`) y "Mes anterior" (`anterior`); un valor desconocido cae al por defecto.
- **FR-122 (M)** Given consumo en el período, When se muestra, Then incluye cinco `metric_tile`:
  - costo estimado, con la cantidad de llamadas;
  - tokens de entrada y de salida;
  - costo por mensaje de vecino;
  - costo por reclamo analizado;
  - costo por unidad funcional llevado a 30 días, con el supuesto del plan de negocio y el `badge` "Dentro del supuesto" (`ok`) o "Por encima del supuesto" (`pendiente`).
- **FR-123 (M)** Given consumo en el período, When se muestra, Then incluye el costo por día (`bar_chart`, todos los días del período), el reparto por componente (`share_list`), la tabla por edificio (enlazada a su ficha; un edificio dado de baja que consumió aparece sin enlace) y la tabla por modelo con su precio por millón de tokens ("Sin precio" si no tiene).
- **FR-124 (M)** Given llamadas de modelos sin precio, When se muestra la página, Then aparece un `alert` de tipo `warning` con cuántas no suman al costo.
- **FR-125 (M)** Given un período sin consumo, When se muestra la página, Then aparece el estado vacío "Todavía no hay consumo en este período" y no se dibujan métricas ni gráficos.
- **FR-126 (M)** Given la página, When se muestra, Then termina con el `alert` "Cómo se calcula": precio de lista por millón de tokens, sin Pinecone ni el servidor, y la unidad funcional llevada a 30 días.

### 4.15 Expensas (`/expensas`, change `expensas-panel`)

Spec de comportamiento: `openspec/changes/expensas-panel/specs/expensas-panel/spec.md`. Es una sección del edificio activo: va en las píldoras del edificio (`subnav_edificio`) entre Vecinos y Comunicados.

- **FR-127 (M)** Given una sesión válida con edificio activo, When el administrador abre `/expensas`, Then ve una tarjeta con las liquidaciones del edificio en `nav_pills` (las 6 más nuevas; el borrador dice "· borrador") y, si no hay borrador, el botón "Preparar la liquidación de <mes>". `?periodo=AAAA-MM` elige una; sin período o con uno que no existe, se muestra el borrador o, si no hay, la última emitida. `GET /edificios/{id}/expensas` activa ese edificio y redirige.
- **FR-128 (M)** Given una liquidación emitida, When se muestra, Then incluye cuatro `metric_tile` (total con la fecha de emisión; variación con la anterior; vencimiento; deuda del edificio con el `badge` "N unidades deben" `danger` o "Todas al día" `ok`), los gastos en `data_table` (rubro, concepto, factura o "Sin factura", monto y el total al pie), el peso de cada rubro en `share_list` y las cuentas por unidad en `data_table` (unidad enlazada a su cuenta, vecinos, coeficiente, expensa del período y saldo como `badge`).
- **FR-129 (M)** Given un borrador, When se muestra, Then incluye un `alert` `info` que dice que los vecinos y el bot todavía no lo ven, los gastos con un `icon_button` para quitar cada uno, el formulario "Agregar un gasto" (rubro, concepto, monto, proveedor y fecha de la factura opcionales), un resumen con el botón "Emitir liquidación", el reparto previo por unidad y un `danger_disclosure` para descartarlo. Agregar y quitar responden el bloque `#expensas-contenido` por HTMX con un `toast`; un error vuelve con el mensaje y lo escrito (422).
- **FR-130 (M)** Given el botón "Emitir liquidación", When se usa, Then abre un `confirm_dialog` con la fecha de emisión (hoy) y el vencimiento (10 días después). Confirmar emite (303 al período, `toast`); un error vuelve a abrir el diálogo con el mensaje (422). "Descartar" pasa por un `confirm_dialog` destructivo.
- **FR-131 (M)** Given `/expensas/unidades/{unidad_id}` de una unidad del edificio activo, When se abre, Then muestra los movimientos de la más nueva a la más vieja (fecha, concepto, debe, haber, saldo), un resumen (saldo, coeficiente, vecinos) y el formulario "Registrar un pago" (monto, con la deuda sugerida, y fecha); una unidad de otro edificio o de otra administración da 404. Cambiar de edificio desde esta página vuelve a `/expensas`.

## 5. Business Rules

### 5.1 Arquitectura de la capa web

- **BR-001 Sin lógica de negocio en la capa web.** Las rutas solo validan formato HTTP, llaman a `servicio`, `padron`, `documentos`, `cuentas`, `runtime` o `ejecucion` y eligen qué plantilla dibujar. No ejecutan SQL ni deciden reglas del dominio. *Razón:* la lógica ya está probada y no puede divergir entre interfaces. *Excepción:* las conversiones de presentación (agrupar por piso, ordenar columnas, formatear fechas y números).
- **BR-002 El servidor decide el alcance.** La administración y el edificio activo salen siempre de la sesión. Un valor que manda el navegador (por ejemplo, el edificio elegido en el selector) se acepta solo si pertenece a la administración de la sesión. *Razón:* spec cuentas-admin, "Aislamiento por administración".
- **BR-003 Una ruta, dos respuestas.** Cada `GET` de página (`/`, `/casos`, `/casos/{id}`, `/edificios`, `/edificios/nuevo`, `/edificios/{id}`, `/vecinos`, `/documentos`, `/configuracion`, `/simulador`, `/ingreso`) dibuja la página completa si el pedido no es de HTMX y solo el fragmento pedido si trae `HX-Request`. Los `GET` de fragmento (`/bandeja/lista`, `/bandeja/detalle`) pedidos sin `HX-Request` redirigen con 303 a la URL de página equivalente (`/?grupo=…&sel=…`). Las descargas (fotos, originales, plantillas) devuelven el archivo en ambos casos. *Razón:* toda pantalla y selección tiene que poder abrirse desde una URL.
- **BR-004 Toda acción que modifica algo es POST con token CSRF.** Un POST sin token válido recibe 403 y no ejecuta nada. *Razón:* la sesión vive en una cookie.
- **BR-005 Sin datos personales en la URL.** Los teléfonos y emails nunca van en la ruta ni en la query; los vecinos se identifican en los formularios con campos ocultos. *Razón:* las URLs quedan en historiales y logs.

### 5.2 Componentes

- **BR-010 Todo lo que se repite es un componente.** Un elemento de interfaz que aparece en dos o más páginas, o dos veces en la misma, es un macro Jinja en `templates/components/`. *Razón:* reutilización y consistencia.
- **BR-011 Un componente por archivo.** `templates/components/<nombre>.html` define un macro principal llamado `<nombre>` (más macros auxiliares privados con prefijo `_` si hacen falta) y tiene su CSS en `static/css/components/<nombre>.css`. El nombre de archivo es snake_case.
- **BR-012 Clases con prefijo y BEM.** La raíz de cada componente tiene la clase `c-<nombre-en-kebab>`; sus partes, `c-<nombre>__<parte>`; sus variantes, `c-<nombre>--<variante>`. La raíz de cada página tiene la clase `p-<pagina>`. El CSS de un componente solo declara selectores con su propio prefijo; para usar otro componente adentro llama a su macro, nunca le cambia estilos desde afuera.
- **BR-013 Las páginas componen, no dibujan controles.** Las plantillas de `templates/pages/`, `templates/partials/` y `templates/layouts/` no contienen etiquetas `<button>`, `<input>`, `<select>` ni `<textarea>`: los controles vienen de componentes. *Razón:* que cada control tenga tamaño, foco y estados iguales en todo el panel.
- **BR-014 El CSS de página solo ubica.** `static/css/pages/<pagina>.css` define disposición (grid, flex, áreas, anchos) del contenido de la página y no redefine colores, tipografía ni bordes de componentes.
- **BR-015 Los íconos son un componente.** Todos los íconos salen de `components/icon.html` (SVG en línea, trazo `currentColor`), con nombre accesible o `aria-hidden="true"` si son decorativos. No se usan emojis ni caracteres especiales como íconos (Σ, ✓, 🔒 y similares).

### 5.3 Estilos y variables

- **BR-020 Un único archivo de variables.** `static/css/tokens.css` define en `:root` las variables comunes de §7.3: colores, espaciado, radios, tamaños y familias de fuente, sombras, tamaño mínimo de toque y anillo de foco. Ningún otro archivo define variables globales.
- **BR-021 Nada de valores sueltos para lo común.** Fuera de `tokens.css`, los colores, los `font-size`, los `padding`, `margin` y `gap`, y los `border-radius` se escriben con `var(--…)` o con `0`. Se permiten valores literales para anchos de borde (1px, 2px), dimensiones propias de un componente (por ejemplo, el ancho de una columna) y porcentajes. *Razón:* cambiar el sistema visual tocando un solo archivo.
- **BR-022 El violeta es solo para acciones, selección y marca.** `--color-brand` y sus variantes (`-strong`, `-soft`, `-tint`, `-hover`, `-soft-hover`, `-soft-border`) se usan únicamente en: enlaces y anillo de foco (`base.css`); controles interactivos (`button`, `icon_button`, `nav_pills`, `building_picker`, `filter_tile`, `inbox_row`, `unit_cell`, `segmented`, `field`, `breadcrumbs`); el elemento seleccionado (`avatar` en su variante `selected`); y la marca (`app_header`, `summary_band`, `brand_panel`). Los estados usan sus propias variables (§7.3) y las burbujas del simulador usan `--color-inverse-*` para el vecino. *Razón:* auditoría HIG del canvas: un color de acción que también marca estados confunde.
- **BR-023 Orden de carga.** Cada página carga, en este orden: `tokens.css`, `base.css`, `components.css` (todos los componentes) y `pages/<pagina>.css`. `crear_app()` genera `static/css/components.css` al arrancar, concatenando `static/css/components/*.css` en orden alfabético; el archivo generado está en `.gitignore` y no se edita a mano. *Razón:* un solo pedido de CSS para los componentes sin agregar un paso de build.

### 5.4 Textos e idioma

- **BR-030 Ningún texto fijo fuera del catálogo.** Todo texto que ve el usuario y sale de la capa web (plantillas, avisos, títulos, `aria-label`, `placeholder`, `title`) pasa por `_()` o `ngettext()` de Babel, siempre dentro de `{{ … }}`; no se usan bloques `{% trans %}`. Los datos (nombres, unidades, referencias, montos) no se traducen.
- **BR-031 Idioma y formato.** El locale por defecto y único disponible es `es_AR`. `<html lang>` toma el locale activo. Fechas, horas, tiempos relativos ("hace 6 min") y números (coma decimal: "0,0850") se formatean con Babel según el locale.
- **BR-032 Mensajes del servicio sin traducir.** Los mensajes que llegan de la capa de servicio se muestran tal cual (ver Out).

### 5.5 Interacción

- **BR-040 Las confirmaciones son las de hoy.** Decidir un caso, dar de baja un edificio, un vecino o un acta pasan por el componente `confirm_dialog`. Responder o descartar una derivación no pide confirmación, como hoy.
- **BR-041 Lo destructivo se ve destructivo.** Dar de baja, marcar como resuelta sin responder y cerrar sesión usan la variante `destructive` del botón.
- **BR-042 Lo lento muestra progreso.** Toda acción que llama a `servicio.decidir`, `documentos.confirmar`, `documentos.reintentar_indexacion` o `runtime.procesar_mensaje` deshabilita su botón y muestra el componente `spinner` hasta la respuesta.
- **BR-043 Avisos en un solo lugar.** Los avisos de resultado ("Respuesta encolada para el vecino.", "Caso #N: Aprobado") se muestran con el componente `toast`, que el servidor dispara con el encabezado `HX-Trigger` o con un valor de un solo uso en la sesión después de una redirección.

## 6. Non-Functional Requirements

- **NFR-001 Tiempo de respuesta.** Con los datos de `scripts/seed_db.py` y SQLite, el p95 de 20 pedidos seguidos a cada `GET` autenticado es ≤ 300 ms medido en el servidor (encabezado `Server-Timing`). No aplica a `POST /casos/<id>/decision`, `POST /documentos/confirmar`, `POST /documentos/reintentar` ni `POST /simulador/mensaje`.
- **NFR-002 Peso por página.** El total de CSS que carga una página es ≤ 60 KB y el de JS ≤ 70 KB, sin comprimir. HTMX se sirve desde `static/js/` con versión fija (2.0.x); no hay pedidos a dominios de terceros (las fuentes se sirven desde `static/fonts/`).
- **NFR-003 Contraste.** Cada par texto-fondo de la tabla de §7.3 tiene contraste ≥ 4,5:1.
- **NFR-004 Tamaño de toque.** Todo control interactivo mide como mínimo 44 × 44 px CSS (`--tap`).
- **NFR-005 Teclado.** Todas las acciones de FR-001 a FR-118 se pueden hacer solo con teclado; el foco se ve con el anillo de `--focus-ring`; el diálogo atrapa el foco mientras está abierto y lo devuelve al control que lo abrió.
- **NFR-006 Ancho chico.** Ninguna página tiene scroll horizontal a 375 px de ancho; las tablas y el corte se desplazan dentro de su tarjeta.
- **NFR-007 Texto escalable.** Todos los `font-size` usan `rem` (vía variables); con el tamaño de letra del navegador al 200 %, ninguna página corta texto ni superpone elementos.
- **NFR-008 Movimiento reducido.** Con `prefers-reduced-motion: reduce`, el spinner y las transiciones no se animan.
- **NFR-009 Cookie de sesión.** La cookie es `HttpOnly`, `SameSite=Lax`, `Secure` salvo en `localhost`, y vence a las 12 horas sin uso. Sin `ELISEO_SESSION_SECRET` (≥ 32 caracteres) la app no arranca.
- **NFR-010 Tests.** Al terminar, `pytest` pasa completo; las pruebas que usaban `streamlit.testing` quedan reemplazadas por pruebas equivalentes con el `TestClient` de FastAPI.

## 7. Data & Interfaces

### 7.1 Estructura de archivos

```
eliseo/web/
  app.py                     # crear_app(): FastAPI, middlewares, Jinja, Babel, rutas
  sesion.py                  # cookie, CSRF, dependencia que devuelve (Sesion, consorcio_id activo)
  i18n.py                    # Babel: locale, _(), formatos de fecha/número para Jinja
  rutas/                     # un módulo por área: ingreso, bandeja, casos, edificios,
                             # vecinos, documentos, configuracion, simulador
  templates/
    layouts/app.html         # documento base autenticado: head, app_header, main, toasts
    layouts/publico.html     # documento base sin sesión (ingreso, errores)
    components/<nombre>.html # un macro por archivo (§7.2)
    pages/<pagina>.html      # extienden un layout; raíz con clase p-<pagina>
    partials/<fragmento>.html# fragmentos que HTMX reemplaza (lista de bandeja, detalle, diálogo…)
  static/
    css/tokens.css
    css/base.css             # reset, tipografía base, foco, utilidades de accesibilidad
    css/components/<nombre>.css
    css/components.css       # lo genera crear_app() al arrancar (BR-023); en .gitignore
    css/pages/<pagina>.css
    js/htmx.min.js           # versión fija 2.0.x
    js/app.js                # solo lo que HTMX no hace: total de coeficientes, foco del diálogo,
                             # temporizador del toast, copiar el código (sin textos propios: los
                             # lee de data-* que dibuja el servidor)
    fonts/                   # Plus Jakarta Sans y JetBrains Mono en woff2
  locales/es_AR/LC_MESSAGES/messages.po
babel.cfg                    # extracción de .py y plantillas Jinja
scripts/verificar_panel.py   # la corrida de VC-140
```

### 7.2 Catálogo de componentes

| Componente | Clase raíz | Variantes | Se usa en |
|---|---|---|---|
| `app_header` | `c-app-header` | — | todas las páginas autenticadas |
| `building_picker` | `c-building-picker` | — | app_header |
| `nav_pills` | `c-nav-pills` | — | app_header, ficha de edificio |
| `button` | `c-button` | `primary`, `secondary`, `destructive`, `ghost`; como `<button>` o `<a>` | todas |
| `icon_button` | `c-icon-button` | — | filas de tablas, app_header |
| `icon` | `c-icon` | por nombre | todas |
| `badge` | `c-badge` | `urgente`, `pendiente`, `consulta`, `persona`, `incompleto`, `ok`, `danger`, `neutral` | bandeja, casos, caso, documentos |
| `avatar` | `c-avatar` | `estado` (mismas que badge), `selected` | bandeja, detalle, app_header |
| `card` | `c-card` | `padded`, `flush` | todas |
| `section_header` | `c-section-header` | — | todas |
| `summary_band` | `c-summary-band` | — | bandeja |
| `filter_tile` | `c-filter-tile` | `active` | summary_band |
| `inbox_row` | `c-inbox-row` | `selected` | bandeja |
| `building_elevation` | `c-building-elevation` | `compact` (tarjeta Ubicación, miniatura de edificios) | bandeja, caso, edificios |
| `unit_cell` | `c-unit-cell` | estados de badge, `selected`, `arriba`, `vacia` | building_elevation |
| `legend` | `c-legend` | — | bandeja |
| `definition_list` | `c-definition-list` | — | detalle, caso, configuración |
| `data_table` | `c-data-table` | `editable` | casos, edificio, vecinos, documentos |
| `field` | `c-field` | `text`, `email`, `password`, `tel`, `select`, `textarea`, `file`; con label, ayuda y error | formularios |
| `segmented` | `c-segmented` | — | decisión del caso, tipo de documento |
| `confirm_dialog` | `c-confirm-dialog` | — | caso, edificio, vecinos, documentos |
| `toast` | `c-toast` | — | layout app |
| `alert` | `c-alert` | `info`, `warning`, `danger`, `success` | bandeja, documentos, edificio, ingreso |
| `empty_state` | `c-empty-state` | — | bandeja, casos, vecinos, bienvenida |
| `breadcrumbs` | `c-breadcrumbs` | — | caso, edificio |
| `stepper` | `c-stepper` | — | documentos |
| `spinner` | `c-spinner` | — | botones con progreso |
| `citation` | `c-citation` | `verificada`, `rechazada` | caso |
| `hypothesis_card` | `c-hypothesis-card` | — | caso |
| `chat_bubble` | `c-chat-bubble` | `vecino`, `bot`, `administracion` | simulador |
| `brand_panel` | `c-brand-panel` | — | ingreso |
| `code_box` | `c-code-box` | — | configuración |
| `coefficient_bar` | `c-coefficient-bar` | — | edificio |
| `metric_tile` | `c-metric-tile` | — | consumo |
| `bar_chart` | `c-bar-chart` | lados `inicio` y `fin` de la columna (dónde se alinea el dato) | consumo |
| `share_list` | `c-share-list` | — | consumo |

Agregar un componente que no está en la tabla es válido si cumple BR-010 a BR-014.

### 7.3 Variables globales (`tokens.css`)

Valores tomados del canvas. Solo lo común; un valor propio de un componente vive en su archivo.

| Grupo | Variables y valores |
|---|---|
| Marca | `--color-brand #6d35e8`, `--color-brand-strong #5b21d6`, `--color-brand-soft #f5f2ff`, `--color-brand-tint #efe9ff`, `--color-brand-hover #4417ad` (hover de enlaces), `--color-brand-soft-hover #ece6fd` (hover de botones suaves), `--color-on-brand #ffffff`, `--color-on-brand-muted #e6dcfd` (saludo de la franja de resumen), `--color-on-brand-ghost rgb(255 255 255 / 0.12)` (filtro sin elegir sobre la franja), `--color-brand-soft-border #ddd2fb` (borde de la fila elegida de la bandeja) |
| Superficies | `--color-bg #f5f4fa`, `--color-surface #ffffff`, `--color-surface-alt #faf9fd`, `--color-surface-hover #f7f5fd` (fila de la bandeja bajo el puntero), `--color-border #ecebf3`, `--color-border-strong #ddd6f3`, `--color-cell-border #e7e4f0` (borde de celda sin elementos), `--color-elevation-mini #e6e3ee` (pisos de la miniatura del edificio), `--color-elevation-roof #f0edf8` (techo del corte del edificio), `--color-elevation-pb #f7f6fb` (franja PB neutra sin unidades), `--color-backdrop rgb(28 26 39 / 0.35)` (fondo del diálogo modal) |
| Texto | `--color-text #1c1a27`, `--color-text-2 #4a4757`, `--color-text-muted #6b6878` |
| Estados (fondo / texto / borde) | `urgente #fde7e7 / #c62a2f / #e5484d`; `pendiente #fdf1dc / #9a5b06 / #e7b25c`; `consulta #e3edfd / #1f5fbf / #7fa6e6`; `persona #dcf3ee / #0e7266 / #6cc4b5`; `incompleto #f0eff4 / #5f5c6b / #a9a6b6` (borde punteado); `ok #e8f6f2 / #0e7266`; `danger #fdecec / #c62a2f / #f3b9bb` (y `--color-danger-text #a32025`, el texto del `alert` danger); `neutral #f0eff4 / #4a4757`; `inverse #1c1a27 / #ffffff`. Nombres: `--color-<estado>-bg`, `--color-<estado>-fg`, `--color-<estado>-border` |
| Espaciado | `--space-0-25 1px` (badge chico), `--space-half 2px`, `--space-0-75 3px` (miniatura del edificio), `--space-1 4px`, `--space-1-5 6px` (selector de edificio), `--space-2 8px`, `--space-2-5 10px`, `--space-3 12px`, `--space-4 16px`, `--space-5 24px`, `--space-6 32px`, `--space-7 40px` |
| Radios | `--radius-xs 2px` (pisos de la miniatura), `--radius-swatch 3px` (muestra de la leyenda), `--radius-roof 4px` (techo del corte), `--radius-sm 8px`, `--radius-cell 9px` (celda del corte), `--radius-mark-sm 10px` (logo de la barra), `--radius-thumb 10px` (miniatura del edificio), `--radius-mark-md 11px` (logo del ingreso), `--radius-md 12px`, `--radius-inner 14px` (lista de definiciones), `--radius-menu 16px` (menú del selector), `--radius-lg 20px`, `--radius-xl 24px`, `--radius-pill 999px` |
| Tipografía | `--font-sans "Plus Jakarta Sans", system-ui, sans-serif`; `--font-mono "JetBrains Mono", ui-monospace, monospace`; `--text-sm 0.8125rem`; `--text-base 0.875rem`; `--text-md 0.9375rem`; `--text-lead 1rem`; `--text-lg 1.0625rem`; `--text-code 1.125rem` (código de vinculación); `--text-brand 1.1875rem`; `--text-xl 1.375rem`; `--text-2xl 1.5rem`; `--text-title 1.625rem`; `--text-3xl 2.25rem`; `--weight-regular 400`, `--weight-medium 500`, `--weight-semibold 600`, `--weight-bold 700` |
| Otros | `--tap 44px`; `--focus-ring 2px solid var(--color-brand)`; `--shadow-pop 0 20px 50px rgb(40 24 90 / 0.16)`; `--shadow-card 0 10px 30px rgb(76 46 160 / 0.08)`; `--shadow-card-hover 0 10px 30px rgb(76 46 160 / 0.10)` (tarjeta enlazada bajo el puntero); `--shadow-pill 0 1px 2px rgb(28 26 39 / 0.06)` (píldora activa); `--shadow-cell-selected 0 0 0 4px rgb(109 53 232 / 0.18)` (halo de la celda seleccionada); `--shadow-dialog 0 30px 80px rgb(40 24 90 / 0.25)` (sombra del diálogo modal) |

Pares de contraste que verifica NFR-003: `--color-text`, `--color-text-2` y `--color-text-muted` sobre `--color-surface`, `--color-bg` y `--color-surface-alt`; cada `--color-<estado>-fg` sobre su `--color-<estado>-bg`; `--color-danger-text` sobre `--color-danger-bg`; `--color-on-brand` y `--color-on-brand-muted` sobre `--color-brand`; `--color-brand-strong` y `--color-brand-hover` sobre `--color-surface`.

### 7.4 Cambio en la capa de servicio

`servicio.Item` agrega `unidad_id: str | None` (la unidad del caso o de la derivación; `None` si la derivación no tiene unidad). `servicio.bandeja` lo completa. Ningún otro módulo de servicio cambia su firma ni su comportamiento.

### 7.5 Rutas

| Método y ruta | Qué hace | FR |
|---|---|---|
| `GET /ingreso`, `POST /ingreso` | Formulario y envío de credenciales | 001–003 |
| `POST /salir` | Cierra la sesión | 004 |
| `POST /edificio-activo` | Cambia el edificio activo | 006–008 |
| `GET /` (query `grupo`, `sel`) | Bandeja completa o fragmentos | 020–044 |
| `GET /bandeja/lista`, `GET /bandeja/detalle` | Fragmentos de lista y detalle | 023, 026, 027 |
| `POST /derivaciones/{id}/respuesta`, `POST /derivaciones/{id}/descartar` | Responder o descartar | 041, 042 |
| `GET /casos/{id}`, `GET /casos/{id}/fotos/{n}` | Caso y sus fotos | 050–055, 064 |
| `POST /casos/{id}/vista-previa`, `POST /casos/{id}/decision` | Diálogo de confirmación y decisión | 059–063 |
| `GET /casos` | Historial | 070, 071 |
| `GET /edificios`, `GET /edificios/nuevo`, `POST /edificios` | Lista y alta | 075, 076, 083 |
| `GET /edificios/{id}`, `POST /edificios/{id}/datos`, `POST /edificios/{id}/unidades`, `POST /edificios/{id}/baja` | Ficha, datos, unidades, baja | 077–084 |
| `GET /vecinos`, `POST /vecinos/seleccion`, `POST /vecinos`, `POST /vecinos/edicion`, `POST /vecinos/baja` | Padrón; formulario de edición del vecino elegido; alta; edición; baja (el teléfono va en el cuerpo, nunca en la URL) | 085–088 |
| `GET /documentos`, `GET /documentos/plantilla/{tipo}`, `GET /documentos/{doc_id}/original`, `POST /documentos/revisar`, `POST /documentos/confirmar`, `POST /documentos/{doc_id}/baja`, `POST /documentos/reintentar` | Documentos | 095–103 |
| `GET /configuracion`, `POST /configuracion/codigo-avisos` | Chat de avisos y cuenta | 105, 106 |
| `GET /consumo` (query `periodo`) | Consumo de IA de la administración | 120–126 |
| `GET /expensas` (query `periodo`), `GET /edificios/{id}/expensas`, `POST /expensas/preparar`, `POST /expensas/gastos`, `POST /expensas/gastos/{id}/quitar`, `POST /expensas/emitir`, `POST /expensas/descartar` | Liquidaciones del edificio: ver, preparar, emitir y descartar | 127–130 |
| `GET /expensas/unidades/{id}`, `POST /expensas/unidades/{id}/pagos` | Cuenta corriente de una unidad y registro de pagos | 131 |
| `GET /simulador`, `POST /simulador/mensaje` | Simulador (solo con `ELISEO_DEMO=1`) | 110–113 |

`POST /vecinos/seleccion` recibe el teléfono en un campo oculto y no modifica nada; es POST solo para que el teléfono no viaje en la URL (BR-005), y como no modifica datos no exige el token de BR-004.

### 7.6 Configuración y despliegue

- Variables de entorno nuevas: `ELISEO_SESSION_SECRET` (obligatoria). Se mantienen `ELISEO_DEMO` y las demás.
- `uvicorn eliseo.web.app:crear_app --factory --workers 1` reemplaza a `streamlit run`. Un solo worker porque la conversación del simulador vive en memoria del proceso (FR-113). El Dockerfile expone el puerto 8000.
- Un middleware agrega a cada respuesta el encabezado `Server-Timing: app;dur=<ms>` con el tiempo del servidor (lo usa NFR-001).
- Dependencias que entran: `fastapi`, `jinja2` (ya está), `babel`, `python-multipart` (ya está), `itsdangerous` (ya está); de desarrollo, `playwright` (VC-140). Versiones fijadas en `requirements.txt` como el resto. Sale: `streamlit` y las que solo él usaba.
- `README.md` y `openspec/config.yaml` dejan de nombrar Streamlit como stack del panel.

## 8. Verification Criteria

### Sesión y edificio

- VC-001: GET `/` sin cookie → 303 a `/ingreso`; el mismo pedido con `HX-Request: true` → 204 con `HX-Redirect: /ingreso`. (FR-001)
- VC-002: POST `/ingreso` con `admin@demo.eliseo.test` / `eliseo-demo` → 303 a `/` y la respuesta siguiente muestra la bandeja de Rivadavia 4520. (FR-002)
- VC-003: POST `/ingreso` con contraseña equivocada, y aparte con un email inexistente → ambas respuestas 200 con el mismo texto de error, el email conservado, la contraseña vacía y sin cookie de sesión. (FR-003)
- VC-004: POST `/salir` y después GET `/` con la cookie anterior → 303 a `/ingreso`. (FR-004)
- VC-005: Sesión iniciada, se borra la cuenta en la base, GET `/` → 303 a `/ingreso` y la cookie queda vacía. (FR-005)
- VC-006: Administración con 2 edificios activos y otra administración con 1 → el selector lista exactamente los 2, por nombre. (FR-006)
- VC-007: POST `/edificio-activo` con un edificio propio desde `/vecinos` → recarga `/vecinos` con ese edificio; desde `/casos/12` → va a `/`; desde `/edificios/A` → va a `/edificios/B`; con el id de un edificio de otra administración → 404 y el edificio activo no cambia. (FR-007, BR-002)
- VC-008: Sesión recién iniciada → el edificio activo es el primero por nombre. (FR-008)
- VC-009: Administración sin edificios → `/`, `/casos`, `/vecinos` y `/documentos` muestran solo "Bienvenida" con enlace a `/edificios/nuevo`; `/edificios` y `/configuracion` abren normal. (FR-009)
- VC-010: Pedir `/casos/{id}` de otra administración y `/casos/999999` inexistente → ambos 404 con cuerpo idéntico salvo el id; lo mismo para derivaciones, edificios, documentos y fotos. (FR-010)
- VC-011: Con Rivadavia 4520 activo, abrir `/casos/{id}` de un caso de Corrientes 1200 de la misma administración → el selector muestra Corrientes 1200 y `/vecinos` lista sus vecinos. (FR-011)

### Bandeja

- VC-020: Base con un elemento de cada grupo → la lista los muestra en el orden urgencias, por aprobar, sin fuente, piden una persona, incompletos, y cada contador vale 1. (FR-020–FR-022)
- VC-021: GET `/?grupo=urgencias` → solo urgencias, el contador de urgencias marcado como activo; GET `/` → todos los grupos. (FR-023)
- VC-022: Filtrar por un grupo vacío → "Nada pendiente". (FR-024)
- VC-023: Una urgencia y sin chat vinculado → aparece el aviso con enlace a `/configuracion`; con chat vinculado, no aparece. (FR-025)
- VC-024: El fragmento de lista declara un disparador de 30 s que solo corre con la pestaña visible, y el pedido conserva `grupo` y `sel`. (FR-026)
- VC-025: Elegir un elemento → el detalle es el de ese elemento, la celda de su unidad tiene la variante `selected` y la URL termina en `?sel=<tipo>-<id>`. (FR-027)
- VC-026: Abrir `/?sel=derivacion-<id>` de una derivación pendiente → seleccionada; de una ya respondida → 200 sin selección. (FR-028)
- VC-027: Abrir `/` sin `sel` → el primer elemento está seleccionado; con la bandeja vacía → el detalle dice "Nada pendiente". (FR-029)

### Corte del edificio

- VC-030: Edificio con pisos 1–6 y deptos A y B → 6 filas de 6° a 1° y 2 columnas A, B; un edificio al que le falta 3°B → hueco no activable en esa posición. (FR-030)
- VC-031: Edificio con unidad en piso 0 → fila "PB" con esa unidad; sin piso 0 → franja "PB" sin texto adicional. (FR-031)
- VC-032: Unidad con una urgencia y un incompleto → celda con estado urgente y contador "2"; con un solo elemento → sin contador. (FR-032)
- VC-033: Unidad sin elementos con un vecino → celda con etiqueta y nombre; sin vecinos → solo la etiqueta. (FR-033)
- VC-034: Activar la celda de la unidad del VC-032 → se selecciona la urgencia. (FR-034)
- VC-035: Activar una celda sin elementos → el detalle muestra la unidad, sus vecinos, "Nada pendiente en esta unidad" y el enlace a la ficha. (FR-035)
- VC-036: Caso seleccionado en 4°B con 5°B existente → la celda 5°B tiene la variante `arriba`; caso en el último piso → ninguna celda la tiene. (FR-036)
- VC-037: El corte tiene una leyenda con 5 estados y cada celda activable tiene `aria-label` con etiqueta y estado. (FR-037)
- VC-038: Edificio con 10 deptos a 375 px de ancho → el corte se desplaza dentro de su tarjeta y el documento no tiene scroll horizontal. (FR-038)

### Detalle de la bandeja

- VC-040: Derivación sin fuente seleccionada → muestra tipo, unidad, nombre, teléfono, fecha, texto y la frase de "sin fuente". (FR-040)
- VC-041: Responder con texto → la derivación pasa a `respondida por <email>`, sale de la lista y aparece el toast "Respuesta encolada para el vecino."; con texto vacío → el botón está deshabilitado y un POST vacío no cambia la derivación. (FR-041)
- VC-042: Marcar como resuelta → la derivación pasa a `descartada por <email>` y sale de la lista. (FR-042)
- VC-043: Caso por aprobar seleccionado → muestra número, unidad, vecino, descripción, versión del dictamen, cantidad de hipótesis, verificador, recomendación y el enlace a `/casos/<id>`. (FR-043)
- VC-044: Reclamo incompleto seleccionado → muestra ambiente, desde, gotea, fotos con "—" en lo faltante, la frase de "sin dictamen" y ningún botón de acción. (FR-044)

### Caso

- VC-050: Caso con dictamen → la página muestra todas las secciones de FR-050 con los datos del dictamen de la base. (FR-050)
- VC-051: Caso con una foto en disco → la miniatura carga desde `/casos/<id>/fotos/0`; la misma URL con la sesión de otra administración → 404. (FR-051)
- VC-052: Caso EN_ANALISIS sin dictamen → "Todavía no hay dictamen para este caso." y sin panel de decisión. (FR-052)
- VC-053: El bloque del dictamen contiene la etiqueta "Escrito por la IA · revisalo antes de aprobar". (FR-053)
- VC-054: Hipótesis con una cita verificada y otra rechazada → al desplegarlas, la verificada muestra el texto de la fuente y la rechazada su motivo, con íconos distintos. (FR-054)
- VC-055: Caso de 4°B en un edificio de 6 pisos → la tarjeta Ubicación muestra 6°B, 5°B, 4°B y 3°B; caso en 1°A → muestra 3°A, 2°A, 1°A. (FR-055)
- VC-056: Caso PENDIENTE_APROBACION esperando en el nodo panel → panel de decisión con Aprobar elegido. (FR-056)
- VC-057: Elegir Modificar → el campo trae el mensaje propuesto. (FR-057)
- VC-058: Elegir Rechazar sin motivo → "Revisar y confirmar" deshabilitado; un POST a `/casos/<id>/vista-previa` con motivo vacío → 422 con el error junto al campo, sin diálogo. (FR-058)
- VC-059: Aprobar → el diálogo muestra destinatario, el texto con "Reclamo #N:" y "Fuente: …" igual al que arma `ejecucion.mensaje_aprobado`, y el pedido de inspección. Rechazar sin respuesta → "No se le envía ningún mensaje al vecino." y el motivo. (FR-059)
- VC-060: Vecino sin vínculo de Telegram → el diálogo incluye el aviso de cola; con vínculo → no lo incluye. (FR-060)
- VC-061: Abrir el diálogo y cancelarlo (botón, Escape o clic fuera) → la tabla `decisiones` no cambia y el caso sigue PENDIENTE_APROBACION. (FR-061)
- VC-062: Confirmar una aprobación → hay una fila en `decisiones` con el email de la sesión como autor, el caso queda APROBADO y aparece el toast "Caso #N: Aprobado". (FR-062)
- VC-063: Repetir el POST de decisión ya aplicado → respuesta con el mensaje de FR-063 y la cantidad de filas en `decisiones` y `outbox` no cambia. (FR-063)
- VC-064: Caso APROBADO → muestra la decisión con acción, autor y fecha, el pedido creado y el precedente; no hay panel de decisión. (FR-064)

### Casos, edificios y vecinos

- VC-070: Edificio con 25 casos fuera de la bandeja → la tabla tiene 20 filas ordenadas por fecha de actualización descendente, cada una con enlace a su caso. (FR-070)
- VC-071: Edificio sin casos fuera de la bandeja → estado vacío con enlace a `/`. (FR-071)
- VC-075: Administración con 3 edificios → 3 tarjetas con nombre, dirección, unidades y vecinos correctos, más el botón "Nuevo edificio". (FR-075)
- VC-076: Activar una tarjeta → se abre su ficha y el selector muestra ese edificio. (FR-076)
- VC-077: La ficha muestra los datos del edificio y una fila por unidad con piso, depto, coeficiente, vecinos y casos. (FR-077)
- VC-078: Guardar datos con nombre válido → la base refleja el cambio y aparece el toast; con nombre vacío → aparece "Falta el nombre." junto al formulario y la base no cambia. (FR-078)
- VC-079: Guardar unidades cuyos coeficientes suman 0,9700 → aparece "Los coeficientes suman 0.97 y tienen que sumar 1." y la base no cambia; con suma 1 → se guardan. (FR-079)
- VC-080: Cambiar un coeficiente en el navegador para que la suma dé 0,9900 → el total muestra 0,9900 en rojo sin pedir nada al servidor. (FR-080)
- VC-081: Fila de una unidad con un vecino → sin acción de quitar; fila nueva sin guardar → con acción de quitar. (FR-081)
- VC-082: Dar de baja un edificio y confirmar → `activo = 0`, no figura en el selector y el edificio activo pasa a ser otro; cancelar el diálogo → no cambia nada. (FR-082)
- VC-083: Crear "Consorcio Corrientes 1200" con una unidad 1°A coeficiente 1 → existe en la base, es el edificio activo y se abre su ficha. (FR-083)
- VC-084: Ficha con unidades de coeficientes 0,6 y 0,4 → la barra tiene 2 segmentos en proporción 60/40. (FR-084)
- VC-085: Edificio con 12 vecinos → 12 filas con unidad, nombre y teléfono; sin vecinos → estado vacío. (FR-085)
- VC-086: Agregar un vecino con "11 5555-1234" → queda guardado como `+5491155551234`; con "123" → aparece el error del servicio junto al campo celular y el nombre escrito se conserva; con un teléfono ya registrado → "Ese teléfono ya está registrado." (FR-086)
- VC-087: Activar una fila → el panel lateral muestra el formulario de edición; guardar un cambio de unidad lo refleja en la base; dar de baja con confirmación elimina el vecino. (FR-087)
- VC-088: La página de vecinos contiene el texto de mudanzas y bajas. (FR-088)

### Bot

- VC-090: Un número que no está en ningún padrón comparte su contacto → el bot responde con el texto nuevo de FR-090 y el texto no contiene "Le pedí". (FR-090)
- VC-091: El mismo escenario → la tabla `derivaciones` no gana filas. (FR-091)

### Documentos

- VC-095: Edificio con un reglamento vigente y un acta de baja → 2 filas con tipo, referencia, fecha, estado, indexado y autor. (FR-095)
- VC-096: Edificio sin reglamento activo → aparece el aviso de FR-096; con reglamento → no aparece. (FR-096)
- VC-097: Un documento activo sin indexar → aparece el aviso; "Reintentar indexación" llama al servicio y muestra el resultado devuelto. (FR-097)
- VC-098: "Original" de un acta → descarga con el nombre de archivo guardado. (FR-098)
- VC-099: Dar de baja un acta y confirmar → estado `baja` en la base y la fila dice "De baja"; la fila del reglamento no tiene esa acción. (FR-099)
- VC-100: Elegir Acta → el enlace de plantilla descarga la plantilla de acta. (FR-100)
- VC-101: Subir un acta con un id repetido → se lista el error con su línea y no hay botón "Confirmar". (FR-101)
- VC-102: Subir un reglamento válido con uno vigente → la revisión muestra referencia, fecha, cantidad, tabla y el aviso de reemplazo. (FR-102)
- VC-103: Confirmar → el documento queda activo en la base y aparece "<ref> guardado: el bot ya lo usa."; Cancelar → la base no cambia y el formulario queda vacío. (FR-103)

### Configuración y simulador

- VC-105: Sin chat vinculado → "Vincular chat de avisos"; con chat → "Cambiar de chat"; ambos con los datos de la cuenta y "Cerrar sesión". (FR-105)
- VC-106: Generar código → la página muestra `/admin` seguido de 8 caracteres sin 0, O, 1 ni I, y el texto de 15 minutos; en la base hay un código sin usar para la administración. (FR-106)
- VC-110: Con `ELISEO_DEMO=0` → GET `/simulador` y POST `/simulador/mensaje` dan 404 y la navegación no tiene "Simulador". (FR-110)
- VC-111: Con `ELISEO_DEMO=1`, abrir el simulador y elegir 4°B → aparece el saludo del bot con el nombre del vecino. (FR-111)
- VC-112: Enviar "Hay humedad en el techo del baño" → la conversación gana el mensaje y la respuesta del runtime; un mensaje en la outbox para ese vecino aparece después, con "De la administración:" si corresponde. (FR-112)
- VC-113: Ir a `/casos` y volver → la conversación sigue igual. (FR-113)

### Errores

- VC-115: Con `padron.consorcio` forzado a lanzar `RuntimeError`, GET `/edificios/{id}` → 500 con "Algo falló. Probá de nuevo en un momento." y un id que aparece también en el log. (FR-115)
- VC-116: La misma falla en un pedido con `HX-Request` → 500, el cuerpo no tiene `<html>`, la respuesta trae `HX-Trigger` con el texto del toast y el fragmento anterior queda en pantalla. (FR-116)
- VC-117: Con `servicio.decidir` forzado a lanzar `RuntimeError`, confirmar → el diálogo sigue abierto con el alert de FR-117; con `ValueError` → el mensaje de FR-063. (FR-117)
- VC-118: Guardar unidades con coeficientes que suman 0,97 → 422 con el fragmento del formulario, el error y los valores escritos. (FR-118)

### Reglas

- VC-120: Un test recorre `eliseo/web/rutas/` y no encuentra `execute(`, `SELECT`, `INSERT`, `UPDATE` ni `DELETE`. (BR-001)
- VC-121: Cubierto por VC-007 y VC-010. (BR-002)
- VC-122: Para cada `GET` de página de BR-003, sin `HX-Request` → documento completo con `<html>`; con `HX-Request` → fragmento sin `<html>`. `GET /bandeja/detalle?sel=caso-12` sin `HX-Request` → 303 a `/?sel=caso-12`. Una descarga devuelve el mismo archivo con y sin `HX-Request`. (BR-003)
- VC-123: Cada POST de §7.5 que modifica datos (todos salvo `POST /vecinos/seleccion`) enviado sin token CSRF → 403 y la base no cambia. (BR-004)
- VC-124: Un test registra todas las URLs pedidas en los tests de VC-001 a VC-113 y ninguna contiene un teléfono (`\+?\d{10,}`) ni un `@`. (BR-005)
- VC-125: Un test verifica que (a) cada archivo de `templates/components/` define un macro con su mismo nombre, (b) existe `static/css/components/<nombre>.css` para cada uno y viceversa, (c) cada componente de §7.2 existe. (BR-010, BR-011)
- VC-126: Un test verifica que cada CSS de componente solo declara selectores que empiezan con `.c-<su-nombre>` y que la raíz de cada página tiene la clase `p-<pagina>` con su CSS en `static/css/pages/`. (BR-012)
- VC-127: Ninguna plantilla de `templates/pages/`, `templates/partials/` ni `templates/layouts/` contiene `<button`, `<input`, `<select` ni `<textarea`. (BR-013)
- VC-128: Ningún CSS de `static/css/pages/` declara `color`, `background`, `font-*`, `border` ni `box-shadow`. (BR-014)
- VC-129: Ninguna plantilla contiene `<svg` fuera de `components/icon.html` ni caracteres de los bloques Unicode de emoji, flechas o símbolos matemáticos (Σ, ✓, ✗, 🔒 y similares). (BR-015)
- VC-130: Un test verifica que solo `tokens.css` declara propiedades `--*` en `:root`, y que ningún otro CSS tiene colores literales (`#…`, `rgb(`, `hsl(`), `font-size` sin `var(--text-…)`, ni `padding`, `margin`, `gap` o `border-radius` con valores que no sean `var(--…)`, `0` o porcentajes. (BR-020, BR-021)
- VC-131: Solo `base.css` y los CSS de los componentes que nombra BR-022 contienen `--color-brand`; en `avatar.css` aparece únicamente dentro de reglas de `.c-avatar--selected`; `chat_bubble.css` no lo contiene. (BR-022)
- VC-132: El HTML de cualquier página carga los 4 CSS en el orden de BR-023; después de `crear_app()`, `components.css` es igual a la concatenación alfabética de `static/css/components/*.css` y figura en `.gitignore`. (BR-023)
- VC-133: Un test quita de cada plantilla las etiquetas HTML, las expresiones `{{ … }}` y los bloques `{% … %}`, y no queda texto salvo espacios y puntuación; ninguna plantilla contiene `{% trans`; todos los `aria-label`, `placeholder` y `title` literales pasan por `_()`. `pybabel extract` no produce mensajes ausentes del catálogo `es_AR`. (BR-030)
- VC-134: Con locale `es_AR`, una fecha `2026-11-24T16:02` se ve "24/11/2026 16:02", el coeficiente `0.085` se ve "0,0850", y `<html lang="es-AR">`. (BR-031)
- VC-135: Un `DatoInvalido("Falta el nombre.")` se muestra exactamente con ese texto. (BR-032)
- VC-136: Decidir un caso y dar de baja un edificio, un vecino o un acta abren `confirm_dialog` antes de ejecutar; responder o descartar una derivación ejecutan sin diálogo. (BR-040)
- VC-137: Los botones "Dar de baja", "Marcar como resuelta sin responder" y "Cerrar sesión" tienen la variante `destructive`. (BR-041)
- VC-138: Los botones de las 4 acciones de BR-042 llevan `hx-disabled-elt` sobre sí mismos y un `spinner` con `hx-indicator`. (BR-042)
- VC-139: Responder una derivación devuelve `HX-Trigger` con el texto del toast; crear un edificio (redirección) muestra el toast en la página siguiente y no en la posterior. (BR-043)

### Requisitos no funcionales (una corrida de punta a punta)

- VC-140: `scripts/verificar_panel.py`, con la base de `seed_db.py`:
  - pide 20 veces cada `GET` autenticado y falla si algún p95 de `Server-Timing` supera 300 ms (NFR-001);
  - suma el CSS y el JS que carga cada página y falla si pasa de 60 KB o 70 KB, o si alguna página referencia un dominio externo (NFR-002);
  - calcula el contraste de cada par de §7.3 y falla por debajo de 4,5:1 (NFR-003);
  - verifica que los CSS de los componentes interactivos de BR-022 (salvo `breadcrumbs`, cuyos enlaces van dentro del texto) declaran `min-height` y `min-width` (o `height`) con `var(--tap)` (NFR-004);
  - con Playwright a 375 px y a 1440 px, abre cada página, recorre con Tab todos los controles, abre y cierra con Escape el diálogo de confirmación, y falla si algún control no recibe foco visible, si el foco sale del diálogo abierto o si `document.documentElement.scrollWidth` supera el ancho de la ventana (NFR-005, NFR-006);
  - con el tamaño de fuente base al 200 % falla si algún elemento con texto tiene `scrollWidth > clientWidth` sin `overflow` de desplazamiento (NFR-007);
  - con `prefers-reduced-motion: reduce` falla si el spinner tiene `animation-name` distinto de `none` (NFR-008);
  - verifica los atributos de la cookie de sesión, que vence a las 12 h, y que la app no arranca sin `ELISEO_SESSION_SECRET` o con uno de menos de 32 caracteres (NFR-009);
  - corre `pytest` completo y falla si algo falla o si queda algún import de `streamlit` (NFR-010).

## 9. Open Questions

Ninguna.

## 10. Assumptions

- Los módulos de servicio actuales son correctos y su comportamiento es la referencia de "lo que existe hoy"; si una VC contradice al servicio, se revisa la VC, no el servicio.
- El historial sigue mostrando como máximo 20 casos porque así lo devuelve `servicio.historial` hoy.
- La lista de edificios hace una llamada a `padron.consorcio`, `padron.unidades` y `servicio.vecinos` por edificio; con hasta 50 edificios por administración entra en NFR-001.
- Las fuentes Plus Jakarta Sans y JetBrains Mono tienen licencia OFL y se pueden servir desde el repo.
- Playwright está disponible en el entorno de CI para VC-140; si no lo está, instalarlo es parte de la implementación.
- La conversación del simulador se guarda en memoria del proceso, indexada por sesión y teléfono, igual que hoy se guarda en el estado de Streamlit; por eso el servidor corre con un solo worker (§7.6).
- No hay límite de tamaño para los archivos de documentos, como hoy.

## Changelog

- 0.10 (2026-12-07): §4.15 Expensas (FR-127 a FR-131) y sus rutas en §7.5 (change `expensas-panel`).
- 0.8 (2026-12-02): §7.3 suma los valores del canvas que usa el diálogo de confirmación: `--color-backdrop` y `--shadow-dialog`.
- 0.7 (2026-12-02): §7.3 suma los valores del canvas que usa el corte del edificio: `--color-cell-border`, `--color-elevation-roof`, `--color-elevation-pb`, `--radius-swatch`, `--radius-roof`, `--radius-cell` y `--shadow-cell-selected`.
- 0.6 (2026-12-02): §7.3 suma los valores del canvas que usa la bandeja: `--color-on-brand-muted`, `--color-on-brand-ghost`, `--color-brand-soft-border`, `--color-surface-hover` y `--space-0-25`; BR-022 y NFR-003 los incluyen.
- 0.5 (2026-12-02): §7.3 suma los valores del canvas que usan el selector de edificio, la lista de edificios y Configuración: `--color-elevation-mini`, `--space-0-75`, `--space-1-5`, `--radius-xs`, `--radius-thumb`, `--radius-inner`, `--radius-menu`, `--text-code` y `--shadow-card-hover`.
- 0.4 (2026-12-02): §7.3 sigue exactamente al canvas: se agregan `--color-brand-hover`, `--color-brand-soft-hover`, `--color-danger-text`, `--space-half`, `--space-2-5`, `--radius-mark-sm`, `--radius-mark-md`, `--radius-xl`, `--text-lead`, `--text-brand`, `--text-title`, `--weight-medium` y `--shadow-pill` (se sirve Plus Jakarta Sans 500); BR-022 y NFR-003 los incluyen.
- 0.3 (2026-12-02): segunda revisión: FR-011 (abrir un caso o ficha cambia el edificio activo), FR-007 define a dónde va cada página al cambiar de edificio, BR-012 aclara que los componentes se anidan por macro, BR-040 sin la justificación incorrecta, texto exacto en FR-003, Scope lista todos los cambios de presentación.
- 0.2 (2026-12-02): después de /review-spec: errores no previstos (FR-115 a FR-118), BR-003 distingue páginas, fragmentos y descargas, BR-022 enumera quién puede usar el violeta y suma `brand_panel`, `components.css` se genera al arrancar, BR-013 alcanza parciales y layouts, sin `{% trans %}`, `Server-Timing`, Playwright y un solo worker en §7.6, cambios de presentación listados en Scope.
- 0.1 (2026-12-02): primera versión.
