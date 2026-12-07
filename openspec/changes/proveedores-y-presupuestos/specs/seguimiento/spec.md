## MODIFIED Requirements

### Requirement: Planificador
El Planificador SHALL ser un LLM step sin autonomía ni tools (Goal: el plan para solucionar el reclamo; Inputs: el relato, el ambiente, el dictamen ya verificado y los proveedores del edificio, escapados y delimitados como dato; Tools: ninguna; Permissions: no escribe en la base ni le escribe a nadie, el plan lo guarda el código; Output: `PlanCaso` con 1 a 12 pasos, sin vacíos ni repetidos; Failure: sin proxy, error del modelo o salida inválida → plan por reglas según la recomendación; Escalation: ninguna, la administración revisa el plan; Termination: una llamada). El plan SHALL seguir la recomendación del dictamen: con inspección, el primer paso es inspeccionar y no da por sentado el responsable. El último paso SHALL ser confirmar con el vecino que quedó solucionado. SHALL nombrar al proveedor cargado del rubro con su teléfono y no SHALL inventar montos, fechas, proveedores, teléfonos ni datos de otros vecinos.

#### Scenario: Humedad con inspección recomendada
- **WHEN** se analiza un reclamo de humedad en el techo del baño y el dictamen recomienda inspección
- **THEN** el caso queda pendiente de aprobación con un plan que empieza por coordinar la inspección y termina confirmando con el vecino

#### Scenario: Con plomero cargado
- **WHEN** el edificio tiene a Plomería Rossi y el problema es de plomería
- **THEN** el paso de inspección o de presupuesto nombra a Plomería Rossi con su teléfono
