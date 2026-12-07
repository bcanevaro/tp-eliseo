## Context

- El Intake (`eliseo/intake/`, prompt `intake.v3`) dice explícitamente "Insultos o quejas sin un pedido concreto también son UNKNOWN". El modo reglas (`grafo/stubs.py`) tiene "nadie me contest" entre las palabras de SEGUIMIENTO. Por eso `neg-04` cae en la repregunta (LLM) o en "No tengo ningún reclamo ni pedido tuyo abierto" (reglas y, a veces, LLM).
- El pedido de hablar con la administración ya existe (`ejecucion.hablar_con_admin`, `eliseo/atencion.py`): crea una derivación `hablar_con_admin` con la charla reciente, la bandeja la muestra, la administración puede tomar el chat, y hay un solo pedido abierto por vecino. Además, `runtime.procesar_mensaje` anota cada turno en el chat del pedido abierto (`atencion.anotar_turno`), así que lo que el vecino escribe con un pedido abierto ya queda a la vista de la administración.

## Goals / Non-Goals

**Goals:**
- Que una queja contra la administración llegue a una persona, con una respuesta neutral, en los dos modos del Intake.
- Reusar el pedido de hablar con la administración: ni tablas ni tipos de derivación nuevos ni cambios en el panel.

**Non-Goals:**
- Medir el enojo ni priorizar en la bandeja los pedidos que vienen de una queja.
- Responder con el LLM a la queja: la respuesta es un texto fijo.
- Cambiar cómo se ven los pedidos de hablar en el panel.

## Decisions

### D1. Un intent nuevo, no un flag
`Intent.QUEJA_ADMINISTRACION`, que entra al fan-out como cualquier otro: `RAMA_POR_INTENT[QUEJA_ADMINISTRACION] = "queja_administracion"`. Así una queja con un reclamo se atiende por las dos ramas sin código especial.
- *Descartado: un flag `queja_administracion: bool` en `ResultadoIntake`* (como `inapropiado`). `inapropiado` corta todo el resto. Una queja, en cambio, convive con otros pedidos, y eso es justo lo que resuelve el fan-out.
- *Descartado: tratarla como SEGUIMIENTO y sumar un botón.* El vecino sigue sin sentirse escuchado y no le llega nada a la administración si no toca el botón.

### D2. La rama abre el mismo pedido que el botón
`queja_administracion` (nodo de código en `conversacion.py`) reusa la lógica de `hablar_con_admin` con otros textos. La lógica se extrae a una función común que devuelve si creó el pedido o si ya había uno. El pedido lleva `detalle = {"conversacion": …, "motivo": "queja"}`. El `motivo` deja registrado de dónde vino sin cambiar el `CHECK` de `derivaciones.tipo`.
- *Descartado: un tipo de derivación `queja_administracion`.* Exige cambiar el esquema en SQLite y Postgres, la bandeja y sus textos, y perder la toma del chat, que solo existe para `hablar_con_admin`.
- *Descartado: abrir el pedido solo si el vecino confirma con un botón.* El caso del artefacto pide canalizar, y un vecino enojado que tiene que tocar otro botón más es lo que se quiere evitar. Abrir un pedido no asigna responsabilidad ni le manda nada a otro vecino.

### D3. Prioridad entre intents
En `ResultadoIntake._coherencia`:
- Si QUEJA_ADMINISTRACION viene como principal y en `multi` hay un pedido concreto (RECLAMO, REGLAMENTO, GASTOS, CONVIVENCIA), se reordena para que ese pedido sea el principal (lo pide la spec).
- Si vienen QUEJA_ADMINISTRACION y SEGUIMIENTO juntos, se descarta SEGUIMIENTO. La queja ya pone a una persona a contestarle. Las dos ramas en paralelo darían dos respuestas que se pisan: "no tenés nada abierto" y "le pasé tu mensaje".

Esto se aplica a la salida de los dos modos, porque está en el schema.

### D4. Reglas del modo sin LLM
En `stubs.intake`, la queja se detecta antes que SEGUIMIENTO cuando el mensaje menciona a la administración y trae un reproche ("inutil", "no sirve", "no hace nada", "un desastre", "verguenza", "incompetente", "nadie me contesta/responde", "me tienen podrido"…). El formato es el de las otras listas (`_QUEJA_ADMIN` y `_MENCION_ADMIN`). Sin una mención a la administración, "nadie me contesta" sigue siendo SEGUIMIENTO.

### D5. Prompt `intake.v4`
Copia de v3 con QUEJA_ADMINISTRACION en Intents, sin la frase "Insultos o quejas sin un pedido concreto también son UNKNOWN" para la administración (los insultos a otros siguen en UNKNOWN), y dos ejemplos: la queja sola y la queja con un reclamo. Pasa a ser la versión por defecto (`VERSIONES_POR_DEFECTO`), y v3 queda para comparar en LangSmith.

## Risks / Trade-offs

- [El LLM puede mandar a QUEJA_ADMINISTRACION un seguimiento con tono impaciente ("¿cuándo me van a contestar?")] → La consecuencia es un pedido de hablar de más, que la administración ve y cierra. El prompt separa el reproche de la pregunta, y el dataset del intake suma casos de los dos lados para medirlo.
- [Más pedidos en la bandeja] → Hay como máximo uno abierto por vecino (D2), así que una ráfaga de quejas no multiplica filas.
- [Texto fijo de respuesta] → Puede sonar repetido si el vecino se queja varias veces. El segundo mensaje con un pedido abierto usa otro texto ("ya tiene tu pedido").
