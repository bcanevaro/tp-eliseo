## MODIFIED Requirements

### Requirement: Caso y estados
El sistema SHALL modelar cada reclamo como `Caso` (caso_id, consorcio_id, unidad_id, reclamo, estado, grupo_id opcional, timestamps) con `estado` en: INCOMPLETO, REGISTRADO, AGRUPADO, EN_ANALISIS, PENDIENTE_APROBACION, APROBADO, RECHAZADO, CERRADO. Un caso AGRUPADO es un adherente que no corre su propio análisis y se resuelve con la decisión del principal de su grupo. Las transiciones válidas SHALL estar definidas en un solo lugar y una transición inválida SHALL lanzar un error. Las transiciones nuevas son: REGISTRADO → AGRUPADO (se suma a un grupo), PENDIENTE_APROBACION → AGRUPADO (el administrador lo agrupa a mano con otro caso), AGRUPADO → REGISTRADO y AGRUPADO → PENDIENTE_APROBACION (el administrador lo separa; vuelve a su dictamen si ya lo tenía), AGRUPADO → APROBADO y AGRUPADO → RECHAZADO (decisión del principal), y AGRUPADO → CERRADO.

#### Scenario: Transición inválida
- **WHEN** el código intenta pasar un caso de REGISTRADO a APROBADO sin dictamen
- **THEN** se lanza un error de transición y el caso no cambia de estado

#### Scenario: Adherente separado
- **WHEN** el administrador separa un caso AGRUPADO de su grupo
- **THEN** su `grupo_id` queda vacío y el caso pasa a REGISTRADO (y de ahí a EN_ANALISIS), o a PENDIENTE_APROBACION si ya tenía un dictamen esperando al administrador

## ADDED Requirements

### Requirement: Decisión de agrupamiento
El sistema SHALL modelar la salida del Agrupador como `DecisionAgrupado` (grupo_id opcional, alcance `comun` o `unidad` opcional, confianza entre 0 y 1, motivo) en el módulo único de contratos.

#### Scenario: Confianza fuera de rango
- **WHEN** el LLM devuelve una confianza de 1,4
- **THEN** la validación del schema falla y el reporte queda independiente
