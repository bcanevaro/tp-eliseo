# Panel web de Eliseo

El panel web es la interfaz de trabajo diaria para las administradoras y los auxiliares de cada administración de consorcios. Desde el navegador permite atender la bandeja de pendientes, revisar y decidir los dictámenes generados por el asistente, mantener el padrón de edificios y vecinos, subir reglamentos y actas, ver el consumo de IA de la administración, vincular el chat de avisos de Telegram y —con el modo demo encendido— probar el bot desde un simulador integrado.

Cada cuenta pertenece a una única administración y ve únicamente los edificios activos de su administración. El edificio activo se elige desde el selector de la barra superior y permanece guardado en la sesión mientras navegás por el panel.

## Qué se puede hacer en cada pantalla

### Ingreso (`/ingreso`)

Acceso con email y contraseña de la administración. Si entrás a cualquier otra dirección sin sesión abierta, el panel te lleva acá. Al cerrar sesión ("Salir" en la barra superior o "Cerrar sesión" en Configuración), la sesión se invalida en el servidor y el navegador vuelve a esta pantalla.

### Bandeja y corte del edificio (`/`)

Es la pantalla principal para el edificio activo. Combina tres piezas:

- **Franja de resumen y filtros:** muestra un contador por cada uno de los cinco grupos de trabajo, en orden de prioridad: **Urgencias**, **Dictámenes por aprobar**, **Consultas sin fuente**, **Piden una persona** y **Reclamos incompletos**. Tocar un contador filtra la lista a ese grupo; volver a tocarlo o elegir "Ver todo" muestra la bandeja completa. Si hay urgencias y todavía no vinculaste un chat de avisos en Telegram, aparece un aviso con enlace directo a Configuración.
- **Lista y actualización automática:** se actualiza sola cada 30 segundos mientras la pestaña está visible, sin perder el filtro ni el elemento seleccionado. Cada selección actualiza la URL (`/?sel=…`) para que puedas compartirla o recargar sin perder el lugar.
- **Corte del edificio:** grilla interactiva de pisos (de mayor a menor, con fila PB) y departamentos en orden alfabético. Cada unidad toma el color y el estado de su pendiente más prioritario y muestra cuántos tiene. Al seleccionar un caso se marca, si existe, la unidad inmediatamente superior ("Unidad de arriba"). Tocar una unidad con pendientes selecciona el más prioritario; tocar una sin pendientes muestra sus vecinos registrados y un enlace a la ficha del edificio.
- **Panel de detalle:**
  - En derivaciones (urgencias, consultas sin fuente, pedidos de hablar con una persona o mensajes no entendidos) permite responderle al vecino —encolando el mensaje para Telegram— o marcar la derivación como resuelta sin responder.
  - En casos por aprobar muestra el resumen del dictamen y el enlace "Revisar y decidir" hacia la pantalla completa del caso.
  - En reclamos incompletos muestra los datos cargados hasta el momento y el enlace al caso.

Si tu administración todavía no tiene edificios activos, las pantallas que dependen de un edificio muestran una pantalla de bienvenida con acceso directo a crear el primero.

### Historial de la bandeja (`/historial`)

El botón **Historial** de la bandeja lleva a todo lo que ya salió de ella en el edificio activo (hasta 100 elementos, lo más reciente primero): urgencias, consultas sin fuente y pedidos de hablar que se respondieron, se resolvieron sin responder o cuya conversación se terminó, y casos aprobados, rechazados o cerrados. Hay pestañas por tipo y una búsqueda por unidad, texto o quién lo resolvió. Cada derivación se abre en `/historial/derivaciones/{id}` sin acciones: lo que escribió el vecino, el resultado, quién lo resolvió, la respuesta que se le mandó y, si fue un pedido de hablar, el chat completo. Los casos se abren en su página. La fecha de una derivación es la de la respuesta o del último mensaje del chat; si se resolvió sin responder, la de cuando llegó, porque la tabla no guarda cuándo se resolvió (`eliseo/panel/historial.py`).

### Casos e historial (`/casos` y `/casos/{id}`)

- **Historial (`/casos`):** tabla con los últimos 20 casos del edificio activo fuera de la bandeja, ordenados por fecha de actualización descendente.
- **Detalle del caso (`/casos/{id}`):** abrir un caso de otro edificio propio cambia automáticamente el edificio activo. Muestra el encabezado, los datos y fotos del reclamo, la tarjeta **Ubicación** con la columna del edificio alrededor de la unidad, y el dictamen completo marcado como contenido escrito por la IA. Cada cita de una hipótesis se despliega para leer la fuente original o el motivo por el cual el verificador la rechazó.
- **Decisión con confirmación:** si el caso espera decisión, el panel "Tu decisión" permite **Aprobar**, **Modificar** (editando el mensaje propuesto al vecino) o **Rechazar** (con motivo obligatorio y respuesta opcional). Antes de ejecutar se abre un diálogo con la vista previa exacta del mensaje que saldrá, si el vecino tiene Telegram vinculado y qué pedido de inspección se crea. Si el caso ya fue decidido, en su lugar se muestra el registro de decisiones, los pedidos creados y el precedente guardado.

### Edificios y unidades (`/edificios`, `/edificios/nuevo`, `/edificios/{id}`)

- **Lista de edificios (`/edificios`):** tarjetas de todos los edificios activos de la administración con nombre, dirección, cantidad de unidades y vecinos, una miniatura del corte y el botón "Nuevo edificio".
- **Alta (`/edificios/nuevo`):** crea un edificio con sus datos y su tabla de unidades inicial. Al guardarlo pasa a ser el edificio activo y abre su ficha.
- **Ficha (`/edificios/{id}`):** permite editar los datos del edificio (nombre, dirección, teléfono de emergencias), agregar, modificar o quitar unidades (las que tienen vecinos o casos no se pueden quitar), ver el **total de coeficientes en vivo** —se marca en rojo si no suma `1,0000`— junto con la barra de reparto de expensas, y dar de baja el edificio con diálogo de confirmación.

### Vecinos (`/vecinos`)

Lista el padrón de vecinos del edificio activo con unidad, nombre y celular normalizado. Desde el panel lateral podés agregar un vecino nuevo o seleccionar una fila para editar sus datos o darlo de baja (con confirmación). La pantalla recuerda cómo impactan las mudanzas, los cambios de celular y las bajas sobre reclamos abiertos y sobre el vínculo con Telegram.

### Expensas (`/expensas` y `/expensas/unidades/{id}`)

- Ver cada liquidación emitida del edificio: total, variación con el mes anterior, vencimiento, deuda del edificio, los gastos con su factura, el peso de cada rubro y la cuenta de cada unidad.
- Preparar la liquidación del mes: arranca con los gastos fijos sin factura de la anterior; se agregan gastos (con proveedor y fecha de la factura, o sin factura) o se quitan, y se ve cuánto le tocaría a cada unidad.
- Emitirla con fecha de emisión y vencimiento: queda fija, el bot se la explica a los vecinos y a cada unidad se le carga su parte (motor de reglas). Hasta entonces, ni los vecinos ni el bot la ven. También se puede descartar.
- Abrir la cuenta corriente de una unidad y registrar los pagos del vecino.
- **Corregir errores** sin borrar nada (cada corrección es un movimiento compensatorio que el bot también ve):
  - **Anular un pago** mal cargado con la cruz de su fila: queda tachado y se compensa al debe. Si el monto era otro, registrá el pago correcto.
  - **Registrar un ajuste** en la cuenta de una unidad: un cargo (suma a la deuda) o un crédito (resta), con un motivo que el vecino ve.
  - **Corregir una liquidación emitida** ("Corregir esta liquidación", al pie): vuelve a preparación, a cada unidad se le acredita lo que se le había cargado y el bot deja de verla hasta que la emitas de nuevo con lo corregido. Solo si no hay otra en preparación.
- Los **presupuestos aprobados** en un caso llegan solos: si los paga todo el consorcio, como gasto de Reparaciones en la liquidación en preparación (con el enlace al archivo del presupuesto); si los pagan algunas unidades, como cargo en la cuenta de cada una.

### Comunicados (`/comunicados`)

Manda un mensaje por Telegram a los vecinos del edificio activo: a **todo el edificio** o solo a los vecinos que elijas de la lista (los que todavía no vincularon Telegram aparecen marcados y lo reciben cuando le escriban al bot). Para personalizarlo, escribí `{nombre}` o `{unidad}` en el texto y cada vecino lo recibe con sus datos (`{nombre}` es solo el nombre de pila: «Hola Juana», no el nombre completo). El botón **Mejorar con IA** reescribe el borrador en un tono claro y profesional (prompt `prompts/comunicado.v1.md`, consumo en el componente "Redacción de comunicados"); es solo una sugerencia que podés editar o deshacer con "Volver a mi versión". Antes de enviar, un diálogo muestra cómo le llega a un vecino y a cuántos; cada envío lleva una clave por lote, así un doble clic no lo duplica.

### Documentos (`/documentos`)

Administra el reglamento de copropiedad y las actas del edificio activo:

- Lista cada documento con tipo, referencia, fecha, estado (vigente, reemplazado o de baja), estado de indexación, autor y fecha de carga.
- Avisa si el edificio no tiene reglamento vigente o si hay documentos pendientes de indexar, ofreciendo "Reintentar indexación".
- Permite descargar el archivo original de cualquier documento y dar de baja actas activas con confirmación (el reglamento vigente solo se reemplaza subiendo uno nuevo).
- El bloque **Subir un documento** ofrece plantillas descargables para Reglamento y Acta, valida el archivo `.md` y muestra línea por línea cualquier error de formato, o bien una vista previa de todos los artículos/puntos antes de confirmar.
- También acepta el **PDF** del reglamento o del acta (con texto seleccionable): toma el texto y lo parte por artículos («Artículo 1°», «Art. 2», «ARTÍCULO PRIMERO») o por puntos del orden del día, sin pasar por un LLM, y muestra la misma vista previa. Si el PDF no dice su fecha, se escribe en «Fecha del documento». Se guarda el PDF como original para descargarlo.

### Consumo de IA (`/consumo`)

Muestra cuánto usó Eliseo los modelos de lenguaje en todos los edificios de la administración. Se puede ver de los últimos 30 días, del mes en curso o del mes anterior.

- **Métricas del período:**
  - costo estimado en dólares;
  - tokens de entrada y de salida;
  - costo por mensaje de vecino;
  - costo por reclamo analizado;
  - costo por unidad funcional, comparado con el supuesto del plan de negocio (US$ 0,02 por unidad y por mes).
- **Detalle:**
  - el costo por día, con el dato de cada día al pasar el puntero o al enfocar la barra;
  - qué parte de Eliseo consumió más: clasificación de mensajes, búsqueda en reglamento y actas, redacción de respuestas, gastos, dictámenes o agrupamiento;
  - una tabla por edificio;
  - una tabla por modelo con el precio usado.
- **Cómo se estima:** tokens por el precio de lista de cada modelo (configurable con `ELISEO_PRECIOS_LLM`). No incluye Pinecone ni el servidor. Si un modelo no tiene precio, la página lo avisa.

### Configuración (`/configuracion`)

Muestra si la administración tiene vinculado su chat de avisos de Telegram, permite generar el código de un solo uso (`/admin <código>`, válido por 15 minutos) para vincularlo o cambiarlo, muestra los datos de la cuenta actual y ofrece cerrar sesión.

### Simulador de vecino (`/simulador`, solo en modo demo)

Disponible únicamente cuando `ELISEO_DEMO=1` está encendido. Permite elegir un vecino del edificio activo y chatear contra el mismo runtime que usa el bot de Telegram —incluyendo respuestas rápidas, envío de foto de prueba y visualización de mensajes que la administración aprobó o respondió desde el panel— sin necesidad de configurar Telegram.

## Guías de esta carpeta

- **[Empezar](empezar.md):** cómo levantar el panel en local y con Docker, variables de entorno, cuenta de demo, tests y verificación de punta a punta.
- **[Arquitectura](arquitectura.md):** cómo está armado `eliseo/web/`, por qué funciona así cada capa (sesión, CSRF, componentes, tokens CSS, idioma y HTMX) y cómo extenderlo.
- **[Despliegue en la nube](despliegue.md):** el panel y el bot en un servicio gratis de Render con Supabase (`render.yaml`), variables y pasos.
- **[Operación y solución de problemas](operacion.md):** limitaciones conocidas al desplegarlo y respuestas a problemas frecuentes de desarrollo y uso.
