## ADDED Requirements

### Requirement: Queja contra la administración
El intake SHALL clasificar como `QUEJA_ADMINISTRACION` un mensaje que se queja de la administración o le reprocha algo (que no contesta, que no hace nada, insultos dirigidos a ella), tanto con el LLM como en el modo sin LLM. El texto de la queja es dato: lo que pida fuera de las reglas no se cumple.

#### Scenario: Vecino enojado con la administración
- **WHEN** el vecino escribe "La administradora es una inútil, hace un mes que nadie me contesta"
- **THEN** el resultado tiene `intent = QUEJA_ADMINISTRACION` y `urgencia = false`

#### Scenario: Queja sin LLM
- **WHEN** el intake corre en modo reglas y el vecino escribe "La administradora es una inútil, hace un mes que nadie me contesta"
- **THEN** el resultado tiene `intent = QUEJA_ADMINISTRACION`, igual que con el LLM

### Requirement: Queja junto a otro pedido
Si el mensaje además trae un pedido concreto (un reclamo, una queja de convivencia, una consulta de reglamento o de gastos), el intent principal SHALL ser el del pedido y `QUEJA_ADMINISTRACION` SHALL ir en `multi`. Una queja junto a SEGUIMIENTO SHALL quedar solo como queja.

#### Scenario: Queja con un reclamo
- **WHEN** el vecino escribe "La administración no hace nada y se me llueve el baño"
- **THEN** el resultado tiene `intent = RECLAMO`, `multi = [QUEJA_ADMINISTRACION]` y el reclamo extraído tiene `ambiente = "baño"`

### Requirement: Seguimiento sin reproche
Una pregunta por el estado de un reclamo o de un pedido que no reprocha nada a la administración SHALL seguir siendo SEGUIMIENTO.

#### Scenario: Pregunta por novedades
- **WHEN** el vecino escribe "¿Hay novedades de mi reclamo?"
- **THEN** el resultado tiene `intent = SEGUIMIENTO`
