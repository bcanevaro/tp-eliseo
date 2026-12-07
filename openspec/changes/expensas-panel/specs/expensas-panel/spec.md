## ADDED Requirements

### Requirement: Liquidación emitida en el panel
El panel SHALL mostrar, para el edificio activo, cada liquidación emitida con sus gastos, su reparto por rubro y las cuentas por unidad, limitado a los edificios de la administración de la sesión.

#### Scenario: Ver la última liquidación
- **WHEN** el administrador abre `/expensas` sin período y el edificio no tiene borrador
- **THEN** ve la última liquidación emitida: total, variación con la anterior, vencimiento, deuda del edificio, los gastos (rubro, concepto, factura o "Sin factura", monto) con el total, el peso de cada rubro y una fila por unidad con su coeficiente, lo que se le cargó en el período y su saldo

#### Scenario: Otro período
- **WHEN** abre `/expensas?periodo=AAAA-MM` de un período liquidado
- **THEN** ve esa liquidación; un período inexistente cae al borrador o a la última

#### Scenario: Otra administración
- **WHEN** una sesión pide la cuenta de una unidad, o las expensas, de un edificio que no es de su administración
- **THEN** recibe 404 y no ve ningún dato de ese edificio

### Requirement: Preparar una liquidación
El administrador SHALL poder abrir un borrador para el período que toca liquidar, agregarle y quitarle gastos, y ver el reparto previo por unidad. Solo puede haber un borrador por edificio.

#### Scenario: Abrir el borrador
- **WHEN** el edificio no tiene borrador y el administrador elige "Preparar la liquidación de <mes>"
- **THEN** se crea el borrador del mes siguiente a la última liquidación (o del mes anterior a hoy si no hay ninguna) con los gastos sin factura de la última emitida

#### Scenario: Gasto con factura
- **WHEN** agrega un gasto con proveedor
- **THEN** se registra la factura (`FAC-NNNN`, con su fecha y período) y el gasto la cita como comprobante

#### Scenario: Gasto inválido
- **WHEN** falta el rubro o el concepto, o el monto no es un importe positivo en pesos
- **THEN** el gasto no se guarda y el formulario vuelve con el mensaje y lo escrito

#### Scenario: Quitar un gasto
- **WHEN** quita un gasto del borrador
- **THEN** desaparece con su factura y el total se recalcula; los gastos de una liquidación emitida no se pueden quitar

#### Scenario: El bot no ve el borrador
- **WHEN** un vecino le pregunta al bot por el período en preparación
- **THEN** el agente Gastos responde como si ese período no estuviera liquidado

### Requirement: Emitir la liquidación
Emitir SHALL dejar la liquidación fija y cargar en la cuenta corriente de cada unidad su parte según el coeficiente, calculada por el motor de reglas.

#### Scenario: Emisión correcta
- **WHEN** el administrador confirma la emisión con fecha de emisión y vencimiento válidos
- **THEN** la liquidación queda emitida con el total de sus gastos, cada unidad recibe un movimiento al debe "Expensa MM/AAAA" cuyo comprobante es la liquidación, las partes suman exactamente el total y el bot ya puede citarla

#### Scenario: No se puede emitir
- **WHEN** el borrador no tiene gastos, el vencimiento es anterior a la emisión, falta una fecha o los coeficientes del edificio no suman 100 %
- **THEN** no se emite ni se carga ningún movimiento, y el administrador ve el motivo

#### Scenario: Descartar
- **WHEN** el administrador confirma "Descartar"
- **THEN** se borran el borrador, sus gastos y las facturas cargadas para él; las emitidas no cambian

### Requirement: Cuenta corriente y pagos
El panel SHALL mostrar la cuenta corriente de cada unidad y permitir registrar pagos.

#### Scenario: Ver la cuenta
- **WHEN** el administrador abre `/expensas/unidades/<unidad_id>`
- **THEN** ve los movimientos del más nuevo al más viejo con debe, haber y saldo acumulado, y el saldo actual ("Debe $ …", "Al día" o "A favor $ …")

#### Scenario: Registrar un pago
- **WHEN** registra un pago con monto y fecha válidos
- **THEN** se agrega un movimiento al haber "Pago de expensas" y el saldo que el bot le informa al vecino lo refleja
