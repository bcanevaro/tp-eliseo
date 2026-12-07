# Operación y solución de problemas

## Limitaciones conocidas

- **Un solo worker (`--workers 1`):** obligatorio al levantar `uvicorn`. Las sesiones abiertas (`SesionesAbiertas`), las revisiones pendientes de documentos entre `/revisar` y `/confirmar` (`RevisionesPendientes`) y las conversaciones del simulador de vecino (`ConversacionesSimulador`) viven en memoria del proceso. Con más de un worker los pedidos caerían en procesos distintos y perderían ese estado.
- **Reinicio del servidor:** reiniciar el proceso cierra todas las sesiones activas (los usuarios tienen que volver a ingresar), vence cualquier documento que estuviera en vista previa sin confirmar (pide volver a subir el archivo) y borra las conversaciones en curso del simulador.
- **Escritura al arrancar:** `crear_app()` genera `eliseo/web/static/css/components.css` y compila `eliseo/web/locales/es_AR/LC_MESSAGES/messages.mo`. El directorio `eliseo/web/` tiene que ser escribible por el usuario que ejecuta el proceso (tenerlo en cuenta si montás el código como solo lectura en un contenedor).
- **Mensajes de la capa de servicio sin traducir:** los errores de validación de negocio (`DatoInvalido`, errores de formato de documentos, validaciones de Pydantic) se muestran en español tal como los devuelven los módulos de servicio, sin pasar por el catálogo Babel.
- **Sin límite de tamaño para subida de documentos:** `/documentos/revisar` acepta archivos `.md` sin tope de tamaño en la aplicación; si se despliega detrás de un proxy inverso (nginx, Caddy), conviene limitar el tamaño del cuerpo ahí.
- **Historial acotado a 20 casos:** `/casos` muestra como máximo los últimos 20 casos del edificio activo, sin búsqueda ni paginación.
- **Selector de edificio y JavaScript:** desplegar el menú del selector en la barra superior depende de `static/js/app.js` (sin JS la lista queda oculta). Además, cada opción muestra solo el nombre del edificio porque la consulta de consorcios no incluye la dirección.
- **Recarga tras generar código de avisos sin HTMX:** como el código de vinculación no se guarda en sesión ni en la URL, recargar la página después de un envío sin HTMX reenvía el formulario y genera un código nuevo.
- **Sin modo oscuro ni favicon propio:** `tokens.css` concentra las variables para facilitar un tema oscuro a futuro, pero solo está implementado el tema claro.

## Reportes agrupados (spec agrupamiento)

Cuando varios vecinos del mismo edificio reportan la misma problemática, el Agrupador (`eliseo/agrupador/`) los junta en un grupo. Se agrupan las urgencias, los reclamos de espacios o servicios comunes y las consultas sin fuente; los pedidos de hablar con una persona no se agrupan nunca.

- **Bandeja:** una fila por grupo, con la cantidad de vecinos y sus unidades ("3 vecinos · 2°A, 5°B, 6°A"). La fila sube cuando se suma un reporte.
- **Detalle (bandeja o caso):** la sección "Lo reportaron N vecinos" lista cada reporte con su texto. Los que sumó la IA muestran "Agrupado por la IA" con su confianza y su motivo, y los que agrupó una persona, su cuenta.
- **Separar:** el botón pide confirmación. Una urgencia o una consulta vuelve a la bandeja como elemento propio. Un reclamo vuelve a su dictamen pendiente o se analiza por su cuenta. El primer reporte de un reclamo no se separa: se separan los demás.
- **Agrupar con…:** junta el elemento con otro abierto del mismo tipo y del mismo edificio. Para reclamos, el caso de la página tiene que estar pendiente de aprobación y pasa a ser el principal.
- **Decisión y respuesta:** aprobar o rechazar el caso principal, o responder una urgencia o consulta agrupada, le llega a todos los vecinos del grupo, cada uno con su número de caso. La confirmación lista a todos y marca a los que no tienen el chat vinculado.
- **Configuración:** `AGRUPADOR_ACTIVO`, `AGRUPADOR_UMBRAL` (0,85, calibrado en `evaluation/agrupador/RESULTADOS.md`), `AGRUPADOR_TIMEOUT_S` y las ventanas `AGRUPADOR_VENTANA_*_H` (ver `.env.example`). Si el LLM falla, el reporte queda independiente y la urgencia avisa igual al chat de la administración.
- **Base:** las tablas `grupos` y `adhesiones`, y la columna `grupo_id` de `casos` y `derivaciones`, se crean con `python scripts/seed_db.py` (no borra nada: `crear_esquema` + `migrar`). En una base que ya existía, como la de Supabase, hay que correrlo una vez antes de levantar el panel o el bot con esta versión.

## Quejas de convivencia (aviso directo a la unidad)

Cuando un vecino se queja de otra unidad por **uno de estos 4 casos**, el bot le avisa directo a esa unidad, sin pasar por la administración (`eliseo/convivencia.py`, intent `CONVIVENCIA` del prompt `intake.v2`):

| Caso | Ejemplos |
|---|---|
| Ruido | música, fiesta, gritos, golpes, perro que ladra o llora |
| Objetos en el pasillo | bicicletas, bolsas, basura o cajas en el pasillo o el palier |
| Agua que cae del balcón | riego de plantas, goteo del aire acondicionado, ropa que chorrea |
| Auto en la cochera | auto mal estacionado que bloquea a otro |

Cualquier otra queja (filtraciones o humedad, olor a humo, insultos, peleas, daños, obras fuera de horario) sigue el camino de siempre hacia la administración.

- **Unidad:** sale del mensaje ("5°B", "piso 5 depto B", "quinto B", "el de arriba", "el de abajo", "el de al lado" si en el piso hay una sola otra unidad). Puede llegar en partes: si el vecino dice solo el piso ("los del quinto piso"), el bot ofrece las unidades de ese piso como botones ("¿5°A o 5°B?"), y si en ese piso hay una sola otra unidad, la toma directamente. Mientras cada respuesta aporte algo, sigue preguntando, hasta 3 veces. Si una respuesta no dice nada de la unidad, la queja va a la bandeja.
- **Aviso:** un texto fijo, que no escribe la IA, a todos los vecinos registrados de esa unidad. Nunca dice quién se quejó.
- **Tope:** hasta 3 avisos por unidad y por caso en 30 días. El tercero agrega que, si siguen las quejas, va a intervenir la administración. La cuarta queja ya no avisa: llega a la bandeja como **Queja de convivencia** (en "Piden una persona"), con la unidad y las fechas de los 3 avisos. Mientras esa derivación esté pendiente, las quejas nuevas no abren otra.
- **Mismo episodio:** una queja dentro de la hora siguiente a un aviso a esa unidad por el mismo caso no manda otro aviso.
- **Sin vecinos en la unidad** o **urgencia** (por ejemplo, humo): no se manda aviso; lo ve la administración.

## Pedidos de hablar con la administración (atención humana)

Cuando un vecino toca «Hablar con la administración», el pedido aparece en la bandeja con un chat (`eliseo/atencion.py`, tabla `mensajes_derivacion`):

- **Contexto:** arriba se ve lo que venía hablando con el bot antes de pedir hablar (los últimos 10 mensajes de las últimas 12 horas, guardados en `detalle_json.conversacion`). Debajo, todo lo que se escribió desde el pedido.
- **Esperando:** mientras la administración no le escriba, el bot le sigue contestando al vecino. Cada mensaje queda en el chat del pedido.
- **Tomar la conversación:** al enviar el primer mensaje desde el chat, la administración toma la conversación. El mensaje le llega por Telegram como "👤 Administración:". Desde ahí, el bot no le contesta al vecino ni abre reclamos nuevos.
- **Un solo pedido abierto:** mientras el pedido está abierto (esperando o atendido), el teclado de Telegram no ofrece «Hablar con la administración». Si el vecino lo escribe igual, no se abre otro pedido: el mensaje se suma al chat del que ya está abierto. Al terminar la conversación, el botón vuelve.
- **Mensajes nuevos del vecino:** cada uno se anota en el chat y llega como aviso al chat de Telegram de la administración. En la bandeja, el pedido sube arriba del grupo con la etiqueta "N mensajes nuevos". El chat abierto se actualiza solo cada 5 segundos, y abrir el pedido marca los mensajes como leídos.
- **Terminar conversación:** cierra el pedido, le avisa al vecino que la conversación terminó, y desde ese momento vuelve a contestarle el bot.
- **Si la administración deja de escribir:** si pasan más de 24 horas desde su último mensaje, el bot vuelve a contestar aunque el pedido siga abierto. Lo que escriba el vecino se sigue anotando en el chat.
- **Fotos:** si el vecino manda una foto mientras lo atiende una persona, en el chat aparece "(mandó una foto)"; la foto no se muestra.
- **Quejas de convivencia derivadas:** también son pedidos de tipo `hablar_con_admin`, pero no tienen chat. Se responden con el formulario de siempre.
- **Quejas contra la administración** (change `quejas-administracion`): si el vecino se queja de la administración ("la administradora es una inútil, nadie me contesta"), el Intake lo clasifica como `QUEJA_ADMINISTRACION`. El bot no discute ni la defiende: reconoce el malestar y abre un pedido de hablar con la queja como mensaje, igual que el botón. El pedido lleva `detalle_json.motivo = "queja"`. Si ya había un pedido abierto, no se abre otro: la queja se suma a ese chat. Si el mensaje además trae un reclamo o una consulta, eso sigue su camino de siempre y la queja abre el pedido aparte. Sin nombrar a la administración, "nadie me contesta" es un seguimiento, no una queja.

La tabla `mensajes_derivacion` se crea con el esquema (`crear_esquema`). En una base existente, como la de Supabase, hay que correr `python scripts/seed_db.py` o crear la tabla a mano antes de desplegar.

## Mejorar con IA los mensajes a un vecino

Como en Comunicados, los campos donde la administración le escribe a un vecino tienen el botón **Mejorar con IA**: la respuesta a una derivación, el chat de un pedido de hablar y los mensajes al modificar o rechazar un dictamen (`eliseo/panel/redaccion.py`, prompt `mensaje_vecino`).

- El modelo rápido reescribe el borrador en un tono claro y profesional. Como contexto ve lo que planteó el vecino: el mensaje de la derivación, los últimos 8 mensajes del chat o el reclamo y el mensaje propuesto del caso.
- Es solo una sugerencia: reemplaza el texto del campo y no se envía nada. **Volver a mi versión** deja lo que había escrito la administración.
- El consumo aparece en Consumo como "Redacción de mensajes a vecinos", en el edificio o el caso correspondiente.
- El motivo de rechazo de un caso no tiene el botón: es una nota interna, no un mensaje al vecino.

## Fuentes citadas y pedidos inapropiados (bot)

- **"¿Qué dice el REG-15?":** también "mostrame el artículo 13", "ACTA-2024-11-10#3" o "¿qué dice esa fuente?", que se refiere a lo último que citó el bot. El bot muestra el texto tal cual está en el reglamento o el acta (`eliseo/referencias.py`), sin LLM y sin derivar. Si el artículo fue reemplazado o complementado por un acta, lo aclara. Si la referencia no existe, lo dice.
- **Pedidos ilegales o para dañar a alguien:** por ejemplo, deshacerse de un cadáver, envenenar a un animal, conseguir drogas o lastimar a un vecino. No se contesta ninguna parte del mensaje, ni siquiera la inocente, como el horario de la basura. El vecino recibe una negativa con el 911. Se marca así si lo detecta el LLM (`inapropiado` en el prompt `intake.v3`) o si aparecen ciertas frases (`eliseo/intake/__init__.py`). Si habla de un cadáver o de alguien en peligro, además le llega a la administración como urgencia.

## Solución de problemas frecuentes

### La app no arranca y pide `ELISEO_SESSION_SECRET`

`crear_app()` falla intencionalmente si `ELISEO_SESSION_SECRET` falta o tiene menos de 32 caracteres. Generá uno con:

```bash
.venv/bin/python -c "import secrets; print(secrets.token_hex(32))"
```

y exportalo en tu terminal o agregalo en `.env`.

### Al ingresar en local la sesión no queda guardada

La cookie `eliseo_sesion` agrega el atributo `Secure` automáticamente cuando el encabezado `Host` no es `localhost`, `127.0.0.1` ni `::1`. Si accedés en local por una IP de red o un hostname distinto por HTTP sin TLS, el navegador no reenvía la cookie. En desarrollo usá siempre `http://localhost:8000` o `http://127.0.0.1:8000`; en producción servilo detrás de HTTPS.

### Falla el test de catálogo de textos (`pybabel extract`) o un texto no se traduce

- Pasá siempre cadenas literales dentro de `_("...")` o `ngettext("...", "...", n)`. Expresiones como `_(MI_CONSTANTE)` no son detectadas por `pybabel extract`.
- Después de agregar o editar textos en `eliseo/web/`, corré `.venv/bin/python -m eliseo.web.i18n` para actualizar `messages.po`.
- No uses `_` como nombre de variable descartada en plantillas Jinja (`{% set _ = ... %}`) ni en funciones Python de rutas (`for _, destino in ...`), porque pisa la función de traducción `_()`. Usá `_sin_uso` o `_id`.
- En atributos HTMX dentro de plantillas, expresiones de dos palabras como `hx-include="closest form"` disparan el detector de textos sin traducir. Usá un selector de clase específico (por ejemplo, `closest .c-confirm-dialog__form`).

### Falla el test de uso del color de marca en CSS

El chequeo busca la cadena `--color-brand` en el texto completo de los archivos CSS fuera de `base.css` y de los componentes de marca autorizados. No menciones `--color-brand` ni siquiera en comentarios dentro de otros componentes CSS (como `chat_bubble.css` o `citation.css`).

### Error `UndefinedError` en un macro Jinja

El entorno Jinja usa `StrictUndefined` para detectar errores de plantilla rápido. Si un macro recibe diccionarios con claves opcionales (por ejemplo, `accion` o celdas de `data_table`), accedé con `.get("clave")` en lugar de `objeto.clave`.

### Un bloque con el atributo `hidden` sigue visible

Cuando una clase CSS declara `display: flex` o `display: grid`, esa regla tiene mayor especificidad que el estilo por defecto del navegador para `[hidden]`. Agregá explícitamente `.mi-clase[hidden] { display: none; }` en la hoja de estilos correspondiente.

### Aparece scroll horizontal en 375 px en una página con tabla

Las tablas de `data_table` se desplazan horizontalmente dentro de su tarjeta, pero dos cosas pueden romper ese aislamiento y ensanchar el documento completo:

1. **Encabezados `.u-sr-only` dentro de `<th>`:** `.u-sr-only` usa `position: absolute`. Si `.c-data-table` no tiene `position: relative`, el texto oculto del último encabezado queda posicionado respecto del documento y no queda contenido por `overflow-x: auto`.
2. **Contenedores flex intermedios sin `min-width: 0`:** en contenedores flex en columna o con `flex-wrap`, asegurá `min-width: 0` en los wrappers intermedios para que el ancho intrínseco de la tabla no expanda la columna.

### `scripts/verificar_panel.py` falla porque no encuentra Chromium

Playwright necesita el binario de Chromium descargado en la máquina. Corré una sola vez:

```bash
.venv/bin/playwright install chromium
```

### Error de importación al correr `pytest` completo con tests de documentos

Existen dos módulos llamados `test_documentos.py` (`tests/test_documentos.py` y `tests/web/test_documentos.py`). El archivo vacío `tests/web/__init__.py` es necesario para que pytest los distinga como paquetes separados y no colisionen al recolectar la suite completa.
