## ADDED Requirements

### Requirement: Contrato PlanCaso
`PlanCaso` SHALL tener `pasos: list[str]`. Al validar SHALL normalizar los espacios, recortar cada paso a 200 caracteres, descartar los vacíos y los repetidos, quedarse con los primeros 12 y rechazar un plan sin pasos. Las restricciones van en el validador y no en el JSON schema que recibe structured outputs.

#### Scenario: Pasos repetidos
- **WHEN** el modelo devuelve `["Pedir presupuesto", "Pedir presupuesto", ""]`
- **THEN** el plan queda con un solo paso, "Pedir presupuesto"
