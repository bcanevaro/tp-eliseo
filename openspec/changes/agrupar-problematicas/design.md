## Context

Hoy cada reporte de un vecino genera su propia fila: `registrar_caso` (en `eliseo/grafo/conversacion.py`) inserta un `Caso` y lanza su grafo de caso; `avisar_urgencia` y `derivar_sin_fuente` (en `eliseo/ejecucion/__init__.py`) crean una fila en `derivaciones`, y `avisar_urgencia` además encola un aviso al chat de la administración. La bandeja (`servicio.bandeja`) lista filas, no problemas. La ejecución (`ejecucion`, `rechazo`) le escribe a un solo vecino (`state["telefono"]`) con la clave `dictamen:<id>:vecino`.

El sistema ya tiene las piezas que este change reutiliza: el LLM step del intake como patrón (schema + proxy LiteLLM), la outbox idempotente por clave, la máquina de estados de `Caso` como única fuente de transiciones y la capa `servicio` que el panel web solo dibuja.

## Goals / Non-Goals

**Goals:** un grupo por problemática para reclamos comunes, urgencias y consultas sin fuente; un solo análisis, un solo aviso urgente y una sola decisión por grupo; cada vecino con su respuesta y su número; el administrador ve, deshace y completa lo que hizo la IA; sin agrupamiento si hay dudas o errores.

**Non-Goals:**
- Detectar causas comunes entre problemas de distintas unidades (filtraciones por montante, idea I12 del DISCOVERY): es otra problemática y necesita planos.
- Volver a correr el Mediador cuando se suma un adherente con información nueva. El administrador ve los reportes nuevos en el detalle y, si cambian el análisis, rechaza y reanaliza.
- Agrupar entre consorcios, aunque sean de la misma administración y compartan proveedor.
- Avisos periódicos al administrador con el conteo de vecinos de una urgencia (alcanza con el conteo en la bandeja; se puede sumar después).

## Decisions

### D1. Filtro de código + LLM step, no un agente
Los candidatos los arma una consulta SQL (mismo consorcio, tipo, abiertos, ventana) y el LLM solo elige entre ellos o dice "ninguno". Es el mismo patrón del Intake: clasifica a un schema, no decide el siguiente paso ni toca la base.
*Alternativas descartadas:*
- **Embeddings + umbral de similitud (Pinecone):** barato, pero "el ascensor no anda" y "el ascensor hace ruido" quedan muy cerca, y es justo el error caro (juntar problemas distintos). Además obliga a indexar reportes de vecinos, que hoy no salen de la base. Queda como prefiltro posible si el volumen de candidatos crece.
- **Hacerlo dentro del Intake:** el intake no ve la base y tendría que recibir los casos abiertos de todo el consorcio en cada mensaje (más tokens y más superficie de inyección en todas las consultas, no solo en las agrupables).
- **Que agrupe solo el administrador:** no resuelve P2: los N avisos y los N dictámenes ya ocurrieron cuando lo ve.

### D2. Modelo de datos: tabla `grupos` + `grupo_id` en `casos` y `derivaciones`
```
grupos (grupo_id, consorcio_id, tipo IN ('reclamo','urgencia','sin_fuente'), resumen, estado IN ('abierto','resuelto','descartado'), creado, actualizado)
casos.grupo_id, derivaciones.grupo_id           -- NULL = independiente
adhesiones (id, grupo_id, ref_tipo IN ('caso','derivacion'), ref_id, telefono, por ('inicio' | 'agrupador' | email), confianza, motivo, separado_por, creado)
```
El principal es el elemento más antiguo no separado del grupo, así que no hace falta guardarlo aparte. `resumen` es el texto del principal (lo que ve el LLM como candidato). `telefono` es el de quien reportó: un caso guarda la unidad, no el teléfono, y una unidad puede tener varios vecinos. Con el Agrupador activo, todo reporte agrupable abre su grupo de un miembro, así los candidatos son siempre grupos (`grupos.candidatos`); la ventana se mide desde el último reporte (`grupos.actualizado`). Un grupo de reclamos queda abierto mientras su principal esté abierto o aprobado (un vecino que llega después recibe la respuesta aprobada) y se resuelve al rechazarlo; uno de urgencias o consultas se resuelve al responderlo o descartarlo. El código vive en `eliseo/plataforma/grupos.py` y `eliseo/agrupador/`. Las columnas nuevas entran por `_COLUMNAS_NUEVAS` y `migrar()`, como hizo `cuentas-administracion`.
*Alternativa descartada:* un campo `principal_id` en cada caso, sin tabla de grupos: sirve para casos pero no para derivaciones, y pierde la trazabilidad de quién agrupó.

### D3. Estado AGRUPADO en la máquina de estados del Caso
El adherente no corre su grafo de caso, así que no puede estar en REGISTRADO (que significa "falta analizar"). AGRUPADO lo deja fuera del historial de análisis y de la bandeja de pendientes, y sus transiciones a APROBADO / RECHAZADO las hace la ejecución del principal. Las urgencias y las consultas no necesitan estado nuevo: siguen con `pendiente` / `respondida` / `descartada` y se resuelven en bloque.

### D4. Solo reclamos de alcance común
El Agrupador devuelve `alcance`. Un reclamo `unidad` no se agrupa aunque el LLM proponga un grupo: el dictamen asigna responsabilidad a una unidad concreta, y mandarle a un vecino el dictamen de otra unidad violaría "un vecino solo ve su unidad". Para reclamos comunes, el mensaje aprobado habla del espacio común y se le puede enviar a todos con su número de caso.

### D5. El vecino nunca espera al Agrupador en una urgencia
En `avisar_urgencia` la respuesta con el teléfono de emergencias se arma primero y no depende del resultado. El Agrupador corre con timeout corto (configurable, por defecto 5 s); si no contesta, la urgencia es independiente y el administrador recibe el aviso. Es preferible un aviso de más a uno de menos.

### D6. Umbral de confianza y precisión primero
Se agrupa solo si `grupo_id` está entre los candidatos, `confianza ≥ AGRUPADOR_UMBRAL` (0,85, calibrado en `evaluation/agrupador/RESULTADOS.md`) y, para reclamos, `alcance = comun`. Un falso negativo cuesta una fila de más; un falso positivo le manda a un vecino la respuesta de otro problema.

### D7. Ejecución por miembro con claves por vecino
`ejecucion` y `rechazo` recorren los miembros del grupo del principal y encolan para cada adherente con `clave = dictamen:<id>:vecino:<caso_id>` (el principal conserva `dictamen:<id>:vecino`). El pedido y el precedente siguen siendo por dictamen (uno por grupo), con las mismas claves de hoy. Un adherente que llega después de la aprobación recibe el mensaje aprobado con su propia clave desde `registrar_caso`.

### D8. Separar y agrupar a mano viven en `servicio`
`servicio.separar(sesion, ref_tipo, ref_id)` y `servicio.agrupar(sesion, ref_tipo, ref_id, con_tipo, con_id)` validan consorcio de la sesión, tipo y estado, escriben la adhesión firmada con `sesion.email` y, al separar un caso, lo devuelven a su dictamen pendiente si el grafo espera en `panel`, o lo pasan a REGISTRADO y lanzan su grafo con `runtime.iniciar_caso`. Las rutas `POST /grupos/separar` y `POST /grupos/agrupar` (`eliseo/web/rutas/grupos.py`) solo llaman al servicio. La capa web solo agrega los botones (regla BR-001 de `panel-web`).

## Risks / Trade-offs

- **[Agrupamiento equivocado]** → umbral calibrado con la evaluación, solo alcance común, todo visible y reversible desde el panel, adhesiones auditadas.
- **[Latencia del LLM extra en reclamos y consultas]** → solo se llama si hay candidatos; en la práctica la mayoría de los reportes no los tiene.
- **[Dictamen redactado con la descripción del principal]** → el adherente puede aportar algo que cambia el análisis; queda visible en el detalle y el administrador decide (Non-Goal reanalizar automáticamente).
- **[Concurrencia: dos reportes iguales al mismo tiempo]** → pueden quedar en dos grupos; el administrador los junta a mano. No se agrega locking para un caso raro.
- **[Inyección para forzar o evitar agrupamientos]** → el LLM solo puede elegir ids de la lista de candidatos y el texto va delimitado como dato; lo peor que puede pasar es un agrupamiento que el administrador deshace.

## Migration Plan

1. Agregar tablas y columnas con `python scripts/seed_db.py` (`crear_esquema` + `migrar()`, idempotente, sin pérdida de datos); los casos y derivaciones existentes quedan sin grupo. En Supabase hay que correrlo una vez antes de levantar el bot o el panel con esta versión.
2. La evaluación ya se corrió y fijó `AGRUPADOR_UMBRAL=0,85` con precisión 1,0 (`evaluation/agrupador/RESULTADOS.md`), así que `AGRUPADOR_ACTIVO` viene en `true`. Los tests lo apagan en `conftest.py` y lo prenden con un modelo falso donde lo prueban.
Rollback: `AGRUPADOR_ACTIVO=false`; los grupos ya creados siguen resolviéndose en bloque.

## Open Questions

- ¿Las ventanas por tipo (12 h / 7 días / 30 días) se configuran por administración o alcanzan como valores globales?
- ¿Conviene un segundo aviso al chat de la administración cuando una urgencia agrupada supera cierta cantidad de vecinos (p. ej. 5)?
