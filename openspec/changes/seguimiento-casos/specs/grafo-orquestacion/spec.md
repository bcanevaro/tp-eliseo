## ADDED Requirements

### Requirement: Plan del caso en el grafo
El grafo de caso SHALL pasar por el nodo `planificar` después de que el dictamen se verifica (o después del fallback de inspección) y antes de `a_aprobacion`. `a_aprobacion` SHALL guardar el plan junto con el dictamen solo si el caso todavía no tiene plan. Una falla del Planificador no SHALL frenar el caso.

#### Scenario: Caso reanalizado
- **WHEN** un caso rechazado se reclasifica y vuelve a analizarse, y la administración ya había editado su plan
- **THEN** el dictamen nuevo se guarda y el plan editado queda como estaba
