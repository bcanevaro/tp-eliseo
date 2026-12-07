## ADDED Requirements

### Requirement: Anular un pago
El administrador SHALL poder anular un pago vigente de la cuenta de una unidad con un movimiento compensatorio, sin borrar el pago.

#### Scenario: Pago mal cargado
- **WHEN** anula un pago de la unidad
- **THEN** se agrega al debe el mismo monto ("Anulación del pago del DD/MM/AAAA"), el pago se muestra como anulado y sin acción, y el saldo (también el que ve el bot) vuelve al de antes del pago

#### Scenario: Ya anulado u otro movimiento
- **WHEN** intenta anular un pago ya anulado, una expensa o un pago de otra unidad
- **THEN** recibe el error (422) y la cuenta no cambia

### Requirement: Ajustes en la cuenta corriente
El administrador SHALL poder registrar un cargo o un crédito con monto, fecha y motivo en la cuenta de una unidad.

#### Scenario: Crédito
- **WHEN** registra un crédito de $ 2.500 con motivo "Bonificación"
- **THEN** aparece "Ajuste: Bonificación" al haber y el saldo baja $ 2.500

#### Scenario: Sin motivo
- **WHEN** falta el motivo, el tipo, la fecha o un monto positivo
- **THEN** la página vuelve con el error (422) y lo escrito

### Requirement: Corregir una liquidación emitida
El administrador SHALL poder volver a borrador una liquidación emitida, si no hay otra en preparación, sin cobrarla dos veces.

#### Scenario: Reabrir
- **WHEN** confirma "Corregir" en una liquidación emitida
- **THEN** vuelve a borrador, el bot deja de verla y a cada unidad se le acredita lo que se le había cargado con ella

#### Scenario: Volver a emitir
- **WHEN** corrige los gastos y la emite de nuevo
- **THEN** a cada unidad le queda cargada solo su parte del total corregido

#### Scenario: Otra en preparación
- **WHEN** hay otra liquidación en preparación
- **THEN** no se ofrece corregir y el pedido devuelve el aviso de emitir o descartar la otra primero
