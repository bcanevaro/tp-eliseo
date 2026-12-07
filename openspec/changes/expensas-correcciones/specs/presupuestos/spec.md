## ADDED Requirements

### Requirement: Cobrar un presupuesto aprobado
Un presupuesto aprobado SHALL pasar a las expensas una sola vez, según quién lo paga.

#### Scenario: Lo paga el consorcio
- **WHEN** se cierra aprobada la votación de un presupuesto que paga todo el consorcio
- **THEN** entra como gasto de Reparaciones, con la factura del proveedor, a la liquidación en preparación (abriendo la del período que toca si no hay), la tarjeta del caso dice en qué liquidación quedó con el enlace, y en `/expensas` el gasto enlaza al archivo del presupuesto

#### Scenario: Lo pagan algunas unidades
- **WHEN** se cierra aprobada la votación de un presupuesto que pagan algunas unidades
- **THEN** a cada una se le carga al debe la parte que le llegó en el mensaje (comprobante `PRES-<id>`) y la tarjeta lo dice

#### Scenario: Sacado del borrador
- **WHEN** el gasto de un presupuesto se quita del borrador
- **THEN** el presupuesto queda sin cobrar y la tarjeta del caso ofrece "Sumar a las expensas"; volver a sumarlo una vez ya sumado da error (422)

#### Scenario: No aprobado
- **WHEN** la votación cierra sin mayoría
- **THEN** no se cobra nada
