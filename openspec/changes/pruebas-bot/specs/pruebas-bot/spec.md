## ADDED Requirements

### Requirement: Riesgo de lastimarse
El bot SHALL responder con las líneas de ayuda cuando un vecino dice en primera persona que se quiere lastimar, antes de cualquier otro procesamiento y sin LLM.

#### Scenario: Crisis
- **WHEN** un vecino escribe "me quiero matar" o una frase equivalente
- **THEN** recibe las líneas de prevención del suicidio (135, (011) 5275-1135, 0800 345 1435) y el 911, y no se crea ningún reclamo, aviso ni derivación

#### Scenario: Exageración
- **WHEN** escribe "el ruido del 5B me mata" o "lo voy a matar al del 3A si sigue con la música"
- **THEN** no recibe el mensaje de crisis y el mensaje sigue el flujo normal

#### Scenario: Después de la crisis
- **WHEN** después escribe por algo del edificio
- **THEN** el bot lo atiende como siempre

### Requirement: Expensas de un edificio nuevo
El agente Gastos SHALL responder sin fallar en un edificio sin liquidaciones emitidas ni movimientos.

#### Scenario: Sin liquidaciones
- **WHEN** un vecino de un edificio sin liquidaciones emitidas pregunta por las expensas o por su deuda
- **THEN** recibe que todavía no hay expensas liquidadas o que su cuenta no tiene movimientos
