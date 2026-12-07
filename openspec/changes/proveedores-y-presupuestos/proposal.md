## Why

Con el change `seguimiento-casos` un reclamo queda en curso con un plan hasta que se soluciona. Faltaban tres cosas del día a día de la administración:

- **A quién llamar.** La administración tiene una agenda de proveedores por edificio (el plomero, el gasista, el técnico del aire, el cerrajero) y los vecinos la piden todo el tiempo ("se me rompió el aire, ¿a quién llamo?"). Hoy el bot no la conoce: la consulta cae en UNKNOWN o se carga como reclamo, y la administración contesta a mano.
- **El plan sin nombres.** El plan dice "Pedir presupuesto a un plomero matriculado", cuando la administración ya tiene al plomero del edificio con su teléfono.
- **Aprobar el gasto.** Cuando el arreglo lo paga el consorcio (o varias unidades), el presupuesto se circula por WhatsApp y los votos se cuentan a mano. El Código Civil pide mayoría por unidades y por coeficientes, y eso ya está en `eliseo.motor`.

## What Changes

- **Proveedores del edificio**: en la sección Documentos del edificio, una tabla de proveedores (rubro de una lista fija, nombre, teléfono y notas) que la administración agrega, edita y quita.
- **El bot pasa a quién llamar**: nuevo intent `PROVEEDOR` para "¿a quién llamo?" por algo **de la propia unidad del vecino que arregla y paga él** (el aire, el calefón, la cerradura). El bot contesta con el teléfono del proveedor del rubro (que sale de la base, nunca del LLM) y no abre un caso. Si el problema es del edificio (una parte común) o hay dudas de quién es la responsabilidad (humedad, agua de otra unidad, un caño de la columna), sigue siendo un **reclamo** y se carga como caso. Sin proveedor del rubro, ofrece hablar con la administración.
- **El plan nombra al proveedor**: el Planificador recibe los proveedores del edificio y, cuando un paso necesita a alguien de un rubro cargado, lo nombra con su teléfono. Los teléfonos que no son de un proveedor cargado se sacan por código.
- **Presupuestos con votación**: en un caso en curso, la administración sube el presupuesto (PDF o foto), escribe qué se arregla, el proveedor y el total, y elige quién lo paga: todo el consorcio o algunas unidades. A cada vecino de esas unidades le llega por Telegram el archivo, lo que le toca a su unidad y dos botones ("Apruebo el presupuesto N" / "No apruebo el presupuesto N"). Cada unidad vota una vez (vale el último voto de cualquiera de sus vecinos) y pesa con su coeficiente. La página del caso muestra el **porcentaje de aprobación** por unidades y por coeficientes, si ya alcanza la mayoría absoluta y el voto de cada unidad. La administración cierra la votación: queda aprobado o no según la mayoría, y se les avisa el resultado.

## Capabilities

### New Capabilities

- `proveedores`: agenda de proveedores por edificio, respuesta del bot a "¿a quién llamo?" y proveedores en el plan.
- `presupuestos`: presupuesto de un caso, votación por Telegram y porcentaje de aprobación.

### Modified Capabilities

- `seguimiento` (change `seguimiento-casos`, sin archivar): el Planificador recibe los proveedores; la página del caso suma los presupuestos.

## Impact

- **Dueño:** Juana.
- **Depende de:** `seguimiento-casos` (caso en curso, plan, historial de mensajes), `canal-telegram-intake` (intents del intake), `documentos-consorcio` (sección Documentos del edificio) y `eliseo.motor` (prorrateo y mayoría del art. 2060).
- **Código afectado:** nuevo `eliseo/proveedores.py` y `eliseo/presupuestos.py`; `eliseo/plataforma/db.py` (tablas `proveedores`, `presupuestos` y `votos_presupuesto`); `eliseo/schemas/intake.py` (`Intent.PROVEEDOR`, `PedidoProveedor`) y `eliseo/schemas/canal.py` (`MensajeSaliente.documento`); `eliseo/grafo/conversacion.py` y `eliseo/grafo/stubs.py`; `eliseo/agentes/planificador/`; `eliseo/canal/bot.py` (manda el archivo); nuevos `eliseo/panel/proveedores.py` y `eliseo/panel/presupuestos.py`; `eliseo/web/` (rutas `proveedores` y `presupuestos`, componente `vote_meter`); prompts `intake.v4` y `plan.v2`.
- **Dependencias nuevas:** ninguna.
