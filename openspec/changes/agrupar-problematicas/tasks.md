## 1. Contratos y datos

- [x] 1.1 `eliseo/schemas/caso.py`: estado AGRUPADO, transiciones nuevas en `TRANSICIONES` y `grupo_id` opcional en `Caso`
- [x] 1.2 `DecisionAgrupado` (grupo_id, alcance, confianza 0–1, motivo) en el módulo de contratos
- [x] 1.3 `eliseo/plataforma/db.py`: tablas `grupos` y `adhesiones`, columnas `grupo_id` en `casos` y `derivaciones` vía `_COLUMNAS_NUEVAS` / `migrar()`
- [x] 1.4 `eliseo/plataforma/escritura.py`: crear grupo, sumar adhesión, separar, miembros de un grupo, principal (más antiguo no separado), resolver grupo
- [x] 1.5 `eliseo/config.py`: `AGRUPADOR_ACTIVO`, `AGRUPADOR_UMBRAL`, `AGRUPADOR_TIMEOUT_S` y ventanas por tipo

## 2. Agrupador

- [x] 2.1 `eliseo/agrupador/`: candidatos por SQL (consorcio, tipo, abiertos, ventana); sin candidatos no llama al LLM
- [x] 2.2 Prompt en `prompts/` con el texto del vecino delimitado como dato y sin datos personales de los candidatos
- [x] 2.3 Llamada con salida estructurada y timeout; descarta ids fuera de la lista, confianza bajo umbral y reclamos de alcance `unidad`; ante error, independiente

## 3. Grafo y ejecución

- [x] 3.1 `registrar_caso`: consulta al Agrupador; si se suma, AGRUPADO sin grafo de caso y texto nuevo `CASO_AGRUPADO` en `eliseo/textos.py`; si el principal ya está APROBADO, encolar el mensaje aprobado para el adherente
- [x] 3.2 `avisar_urgencia`: respuesta al vecino primero; aviso al chat de la administración solo si la urgencia abre grupo nuevo
- [x] 3.3 `derivar_sin_fuente`: sumar a la consulta abierta igual o abrir una nueva
- [x] 3.4 `ejecucion` y `rechazo`: mensaje a cada miembro con clave `dictamen:<id>:vecino:<telefono>`, adherentes al estado del principal, un pedido y un precedente por grupo

## 4. Panel

- [x] 4.1 `servicio.bandeja`: una fila por grupo con cantidad de vecinos, unidades y último reporte; sube al tope cuando se suma un reporte
- [x] 4.2 `servicio.detalle_caso` y `servicio.derivacion`: reportes del grupo y adhesiones (quién, confianza, motivo)
- [x] 4.3 `servicio.separar` y `servicio.agrupar` con validación de consorcio, tipo y estado, firmadas con la cuenta; separar un caso lo pasa a REGISTRADO y lanza su grafo
- [x] 4.4 `servicio.vista_previa` y `responder_derivacion`: todos los destinatarios, marca de "sin chat vinculado" y resolución en bloque
- [x] 4.5 `eliseo/web/`: fila agrupada en la bandeja, lista de reportes en el detalle con "agrupado por IA" marcado, botones Separar (con confirmación) y Agrupar con…, textos en `messages.po`

## 5. Datos ficticios

- [ ] 5.1 Sembrar en el consorcio de demo un grupo de urgencia (corte de agua, 3 vecinos), un grupo de reclamo (ascensor, 2 vecinos) y dos reclamos de humedad de unidades distintas sin agrupar. Pendiente: cambiaría la bandeja de la demo de la que dependen los tests de `tests/web/`; mientras tanto los tests arman sus grupos

## 6. Tests (pytest)

- [x] 6.1 `tests/test_agrupamiento.py`: un test por scenario de `agrupamiento`, con el LLM reemplazado por un fake (incluye LLM caído, grupo inventado, otro consorcio, fuera de ventana, alcance unidad, inyección)
- [x] 6.2 Transiciones nuevas de `Caso` y `DecisionAgrupado` inválida (`contratos-compartidos`)
- [x] 6.3 Urgencia repetida: un solo aviso al chat de la administración y teléfono de emergencias a cada vecino; reclamo agrupado sin grafo de caso; adherente de un principal aprobado (`grafo-orquestacion`)
- [x] 6.4 Ejecución sobre un grupo, reintento sin duplicados y vista previa con destinatarios (`ejecucion`)
- [x] 6.5 Bandeja por grupo, separar, agrupar a mano y respuesta manual a un grupo (`panel-admin`), incluyendo aislamiento entre administraciones
- [x] 6.6 Test de rutas web de la bandeja y el detalle agrupados (`tests/web/test_grupos.py`)

## 7. Evaluación en LangSmith

- [x] 7.1 Dataset de pares (uso, borde, negativo): `evaluation/agrupador/pares.jsonl`, 40 pares
- [x] 7.2 `evaluation/agrupador/eval_agrupador.py`: precisión, recall y errores por umbral; `--langsmith` crea el dataset y el experimento (todavía no subido: las corridas fueron locales)
- [x] 7.3 Fijar `AGRUPADOR_UMBRAL` para precisión ≥ 0,95, anotar la corrida en `evaluation/agrupador/RESULTADOS.md` y activar `AGRUPADOR_ACTIVO`

## 8. Documentación

- [x] 8.1 `docs/panel/operacion.md`: cómo se ven los grupos, cómo separar y agrupar
- [x] 8.2 README: el Agrupador en la descripción de la arquitectura
