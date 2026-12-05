## Why

Cuando se corta el agua o se rompe el ascensor, varios vecinos reportan lo mismo con minutos de diferencia. Hoy cada mensaje abre su propio caso o su propia derivación: el administrador recibe N avisos urgentes por el mismo corte, ve N filas iguales en la bandeja, el Mediador redacta N dictámenes del mismo problema y hay que aprobarlos y contestarlos uno por uno. Es el pain-point **P2** del DISCOVERY ("varios vecinos reportan lo mismo … y hay que contestar uno por uno"), clasificado como AI-solvable por **Escala** ("agrupar mensajes semánticamente iguales"), y la caja **Triage** del diagrama de arquitectura ya lo nombra ("unidad · tipo · urgencia · **duplicados**"), pero ningún change lo implementó.

## What Changes

- Nuevo **Agrupador**: antes de crear un caso o una derivación agrupable, un filtro de código arma los candidatos abiertos del mismo consorcio y del mismo tipo dentro de una ventana de tiempo, y un LLM step (sin autonomía) decide si el reporte nuevo es **la misma problemática** que alguno de ellos. Ante la duda o si el LLM falla, no agrupa.
- Se agrupan, por consorcio, tres cosas que el administrador resuelve una sola vez:
  - **Reclamos de espacios o servicios comunes** (ascensor, bomba de agua, portón, luz del palier). Un problema dentro de una unidad (humedad en el baño del 4°B) nunca se agrupa automáticamente con otra unidad.
  - **Urgencias** (corte de agua de noche, olor a gas en el palier, inundación en la cochera).
  - **Consultas derivadas sin fuente** (la misma pregunta que el reglamento no responde, p. ej. "¿hasta qué hora se puede usar la pileta?").
- No se agrupan: los pedidos de hablar con una persona, los "no entendido" y los teléfonos no registrados, porque son de una persona y no de un problema.
- Un **grupo** tiene un elemento principal (el primer reporte) y adherentes. Solo el principal corre el grafo de caso; los adherentes quedan en el nuevo estado **AGRUPADO** y se resuelven con la decisión del principal.
- Cada vecino sigue recibiendo su respuesta: el que se suma a un reclamo recibe su número de caso y que el problema ya está registrado; en una urgencia **siempre** recibe el teléfono de emergencias. Nunca se le dice quién más lo reportó.
- El administrador recibe **un solo aviso** urgente por grupo, y ve en la bandeja **una fila por grupo** con la cantidad de vecinos y sus unidades.
- Al aprobar, rechazar o responder un grupo, la ejecución envía el mensaje a **todos** los vecinos del grupo (idempotente por vecino), y la vista previa lista a todos los destinatarios.
- El administrador puede **separar** un reporte mal agrupado (vuelve a ser independiente y, si es un reclamo, corre su propio análisis) y **agrupar a mano** dos elementos que el Agrupador no juntó.
- Evaluación del Agrupador en LangSmith como clasificador de pares (mismo / distinto), priorizando la precisión: juntar dos problemas distintos es peor que no juntar dos iguales.

## Capabilities

### New Capabilities

- `agrupamiento`: detección de la misma problemática entre reportes de distintos vecinos, el modelo de grupo, y separar o agrupar a mano.

### Modified Capabilities

- `contratos-compartidos`: el `Caso` suma `grupo_id` y el estado AGRUPADO con sus transiciones.
- `grafo-orquestacion`: registrar un reclamo, avisar una urgencia y derivar una consulta sin fuente pasan por el Agrupador; el aviso urgente se emite una sola vez por grupo.
- `panel-admin` (en `panel-admin-ejecucion`, sin archivar): la bandeja muestra grupos y el detalle permite separar y agrupar.
- `ejecucion` (en `panel-admin-ejecucion`, sin archivar): la decisión y la respuesta manual se envían a todos los miembros del grupo.

## Impact

- **Dueño:** Juana.
- **Depende de:** `canal-telegram-intake` (el intake marca urgencia y extrae el reclamo), `panel-admin-ejecucion` (bandeja, decisión, outbox y respuesta manual, que este change extiende), `flujo-reclamo-mediador` (el grafo de caso que corre solo el principal) y `cuentas-administracion` (aislamiento por administración en el panel).
- **Origen:** DISCOVERY, Paso 4 (pain-point P2) y Paso 5 (patrón Escala); caja **Triage** del diagrama de arquitectura ("duplicados").
- **Código afectado:** `eliseo/schemas/caso.py` (estado y `grupo_id`), `eliseo/plataforma/db.py` (tabla `grupos` y columnas `grupo_id`), `eliseo/plataforma/escritura.py`, `eliseo/grafo/conversacion.py` (`registrar_caso`), `eliseo/ejecucion/__init__.py` (`avisar_urgencia`, `derivar_sin_fuente`, `ejecucion`, `rechazo`), `eliseo/panel/servicio.py` (bandeja, detalle, vista previa, respuesta manual), `eliseo/web/` (bandeja y caso), `eliseo/textos.py`, nuevo módulo `eliseo/agrupador/` y su prompt en `prompts/`.
- **Dependencias nuevas:** ninguna (usa el mismo proxy LiteLLM del intake).
