## Why

Hoy un reclamo "termina" cuando el administrador aprueba el dictamen: el vecino recibe el mensaje, se crea un pedido de inspección o de trabajo y el caso queda APROBADO sin nada más que hacer en el panel. Pero el problema (la humedad del pasillo, la montante rota) recién empieza a resolverse: hay que inspeccionar, pedir presupuestos, aprobar el gasto, coordinar con el vecino y verificar que quedó bien. Ese seguimiento hoy vive en la cabeza del administrador o en un cuaderno, y el vecino vuelve a preguntar "¿y?" por Telegram. Es el pain-point de **seguimiento de reclamos** del DISCOVERY ("el vecino no sabe en qué quedó su reclamo") y completa la caja **Panel del administrador** del diagrama de arquitectura, que hoy solo cubre la decisión.

## What Changes

- Nuevo **Planificador**: un LLM step sin autonomía ni tools, dentro del grafo de caso, entre la verificación del dictamen y la aprobación. Con el reclamo y el dictamen ya verificado arma el **plan**: entre 3 y 7 pasos concretos para que el problema quede solucionado (p. ej. humedad: inspeccionar el origen, pedir presupuesto a un plomero, aprobar el gasto, hacer el arreglo, confirmar con el vecino). Si el LLM falla, queda un plan por reglas.
- El plan se guarda junto con el dictamen y se ve en la página del caso como un **checklist editable**: tildar y destildar (queda quién y cuándo), agregar, editar, quitar y reordenar pasos. Se edita desde que el caso está pendiente de aprobación hasta que se cierra. Un caso analizado antes de este change puede pedir su plan a la IA desde el panel.
- Un caso decidido (aprobado o rechazado) queda **en curso** hasta que la administración lo **cierra a mano**, cuando el problema se solucionó. Al cerrar se cierran los reportes agrupados con él y se resuelve el grupo; opcionalmente se les avisa a los involucrados.
- Mientras el caso está en curso, la administración puede **escribirles a los involucrados** (el vecino que reclamó y los que reportaron lo mismo) por el mismo canal de Telegram de siempre, como mensaje de la administración y con el número del reclamo de cada uno. Cada mensaje y el cierre quedan en el **historial del caso**, con sus destinatarios y si ya salieron.

## Capabilities

### New Capabilities

- `seguimiento`: plan del caso, checklist editable, mensajes a los involucrados con historial y cierre manual.

### Modified Capabilities

- `contratos-compartidos`: nuevo contrato `PlanCaso` (salida del Planificador).
- `grafo-orquestacion`: el grafo de caso suma el nodo `planificar` y guarda el plan con el dictamen.
- `panel-admin` (en `panel-admin-ejecucion`, sin archivar): la página del caso suma el plan, los mensajes y el cierre; un caso aprobado se muestra "en curso". Al decidir, el caso ya no termina: queda en curso (requirement nuevo, sin cambiar "Aprobar, Modificar o Rechazar").

## Impact

- **Dueño:** Juana.
- **Depende de:** `flujo-reclamo-mediador` (el dictamen verificado que recibe el Planificador), `panel-admin-ejecucion` (página del caso, decisión y outbox), `agrupar-problematicas` (los involucrados de un grupo y el grupo que se resuelve al cerrar) y `cuentas-administracion` (aislamiento por administración y firma de cada acción con la cuenta).
- **Origen:** DISCOVERY (seguimiento del reclamo después de la decisión) y caja **Panel del administrador** del diagrama de arquitectura (approval boundary y comunicación con el vecino).
- **Código afectado:** `eliseo/schemas/caso.py` (`PlanCaso`), `eliseo/plataforma/db.py` (tablas `pasos_caso` y `seguimiento_caso`), nuevo `eliseo/plataforma/seguimiento.py`, nuevo `eliseo/agentes/planificador/` y su prompt `prompts/plan.v1.md`, `eliseo/grafo/caso.py`, `eliseo/grafo/estado.py` y `eliseo/grafo/nodos.py`, nuevo `eliseo/panel/seguimiento.py`, `eliseo/web/` (página del caso, nuevas rutas `rutas/seguimiento.py`, componente `task_list`), `eliseo/consumo.py` (componente `planificador`).
- **Dependencias nuevas:** ninguna (mismo proxy LiteLLM y mismo modelo que Documental).
