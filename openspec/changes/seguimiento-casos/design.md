## Context

El grafo de caso (`eliseo/grafo/caso.py`) termina en `ejecucion` o `rechazo`: encola el mensaje al vecino, crea el pedido y el precedente y deja el caso en APROBADO o RECHAZADO. La máquina de estados ya tiene CERRADO (APROBADO → CERRADO, RECHAZADO → CERRADO), pero nada lo usa: el caso queda decidido para siempre. El panel tiene la página del caso con el dictamen y el registro de la decisión, la outbox idempotente por clave para todo mensaje fuera de turno, y los comunicados como patrón para escribirle a varios vecinos con `lote` contra el doble clic.

## Goals / Non-Goals

**Goals:** un plan propuesto por la IA para cada caso analizado, editable por la administración; el caso abierto hasta que una persona lo cierra; mensajes de seguimiento a los involucrados que quedan registrados en el caso; todo con las mismas reglas del panel (aislamiento por administración, CSRF, una ruta que sirve página o fragmento, textos por el catálogo).

**Non-Goals:**
- Que el bot conteste "¿en qué quedó mi reclamo?" con el avance del plan. Necesita decidir qué pasos se le muestran al vecino; queda para un change del canal.
- Fechas, responsables o recordatorios por paso. El checklist es la lista; las fechas van en los mensajes.
- Cerrar solo (por ejemplo al tildar el último paso o pasado un tiempo): el pedido es explícito, el cierre es manual.
- Reabrir un caso cerrado. Si el problema vuelve, un reporte nuevo abre un caso nuevo (el grupo queda resuelto).

## Decisions

### D1. El plan lo arma un LLM step aparte, no el Mediador
Un nodo `planificar` después de la verificación (o del fallback de inspección), con salida estructurada `PlanCaso`.
*Alternativas descartadas:*
- **Agregar `plan` al `Dictamen`:** el Mediador usa el modelo de razonamiento, su salida pasa por el verificador de citas y por la guarda de recomendación, y un plan sin citas no tiene nada que verificar. Mezclarlo agranda el schema que valida structured outputs y obliga a reescribir los fallbacks (`dictamen_codigo`, `fallback_inspeccion`). Además el plan tiene que seguir la recomendación ya corregida por la guarda y el fallback, que se conoce recién después.
- **Plan solo por reglas:** sirve como fallback, pero no distingue una humedad de un ascensor ni de una cochera inundada.
- **Generarlo al aprobar:** el plan ayuda a decidir (muestra qué implica aprobar) y la administración puede ajustarlo antes; armarlo en el análisis no agrega latencia al vecino porque el grafo de caso corre después de contestarle.

### D2. Modelo `get_model` (Documental) y fallback por reglas
El plan es redacción acotada sobre un dictamen ya razonado: no necesita el modelo de razonamiento. Si no hay proxy, si falla o si la salida no valida, queda `plan_codigo`, que deriva los pasos de la recomendación (inspección, asignar al consorcio, asignar a una unidad). El plan nunca frena el caso. `PLANIFICADOR_MODO=codigo` lo fuerza (tests).

### D3. Datos: `pasos_caso` y `seguimiento_caso`
```
pasos_caso (id, caso_id, orden, texto, hecho, hecho_por, hecho_en, origen ('ia' | email), creado)
seguimiento_caso (id, caso_id, tipo IN ('mensaje','cierre'), texto, autor, destinatarios_json, clave UNIQUE, creado)
```
El plan se guarda en `a_aprobacion` solo si el caso no tiene plan: un caso rechazado que se reanaliza no pisa lo que la administración ya editó. Los mensajes van por la outbox con clave `caso:<id>:mensaje:<lote>:<telefono>` (y `:cierre:` al cerrar); la entrada del historial lleva la clave `caso:<id>:mensaje:<lote>`, así un doble clic no registra ni manda dos veces. El estado de envío de cada destinatario se lee de la outbox (`enviado`), no se copia.
*Alternativa descartada:* guardar el plan como JSON en `casos`. Tildar o reordenar un paso reescribiría todo el plan y perdería quién tildó qué.

### D4. "En curso" es APROBADO o RECHAZADO; no hay estado nuevo
La máquina ya tenía APROBADO → CERRADO y RECHAZADO → CERRADO. Un estado EN_CURSO nuevo obligaría a migrar los casos existentes, a cambiar la ejecución, el agrupamiento (un adherente que se suma a un principal APROBADO recibe el mensaje aprobado) y los tests de la decisión, sin ganar nada: el panel muestra APROBADO como "Aprobado · en curso" y la pestaña del historial como "En curso". Un rechazo también queda abierto: suele significar que la administración lo resuelve a mano.

### D5. En un grupo, el seguimiento es del principal
Los adherentes no tienen plan propio (no corren el grafo). Sus vecinos son involucrados del principal y reciben los mensajes con el número de su propio reclamo (`con_numero_de_caso`). Cerrar el principal cierra los adherentes y resuelve el grupo.

### D6. Interfaz: componente `task_list` y formularios que funcionan sin JS
Cada control del checklist es un formulario POST (tildar, mover, quitar) o un GET (editar), con `hx-post`/`hx-get` que reemplaza el bloque `#caso-plan`. Sin HTMX, 303 a la página del caso; con error, 422 y el mismo bloque o la página entera (FR-118: HTMX dibuja los 422). El cierre pasa por `confirm_dialog`, que suma `campos_en_form` para pedir el aviso opcional dentro del formulario. Los teléfonos de los destinatarios van en el cuerpo del POST, nunca en la URL (BR-005).

## Risks / Trade-offs

- **Plan genérico:** con un relato pobre, el plan sale parecido al de reglas. Mitigación: es editable y la administración lo ve antes de aprobar.
- **Mensaje a un vecino sin Telegram vinculado:** queda pendiente en la outbox hasta que escriba, como cualquier mensaje. El historial lo marca "pendiente".
- **Casos viejos sin plan:** se resuelve con "Armar plan con IA" desde el panel, sin migración.
