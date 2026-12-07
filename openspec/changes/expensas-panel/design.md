## Context

El agente Gastos lee `liquidaciones`, `lineas_liquidacion`, `facturas` y `movimientos_cc`, que hoy solo carga `scripts/seed_db.py` desde la demo. El panel tiene reglas estrictas de componentes, estilos y textos (`docs/specs/panel-web.md`, verificadas por `tests/web/test_reglas.py`).

## Decisions

### D1. Borrador como estado de la liquidación, no tabla aparte
Se agrega `liquidaciones.estado` (`borrador` / `emitida`, por defecto `emitida`). El borrador usa las mismas tablas de líneas y facturas, así emitir es cambiar el estado y cargar los movimientos. Alternativa descartada: tablas de borrador separadas, que duplicaban el modelo y la copia al emitir.

### D2. El bot filtra por estado
`lectura.periodos_liquidados` y `lectura.liquidacion` piden `estado = 'emitida'`. Es el único punto por el que Gastos llega a las liquidaciones, así que un borrador nunca aparece en una respuesta.

### D3. Emitida = inmutable
Una vez emitida, el bot pudo citarla y los vecinos pagar sobre ella; corregirla en el lugar rompería esa trazabilidad. Un error se corrige en la liquidación siguiente (como en la práctica de las administraciones). Por eso solo se pueden quitar gastos del borrador.

### D4. El reparto sale del motor
Emitir usa `motor.prorratear` (mayor resto, suma exacta). Si los coeficientes no suman 1, el motor falla y la emisión se frena con un mensaje que manda a corregir las unidades. El borrador muestra el mismo reparto antes de emitir.

### D5. Doble emisión
La base trabaja en autocommit. El `UPDATE ... WHERE estado = 'borrador'` marca la emisión: si dos pedidos llegan juntos, el segundo no actualiza ninguna fila y no carga movimientos.

### D6. Gastos fijos copiados
El borrador arranca con las líneas sin factura de la última emitida (sueldo, fondo de reserva), que se repiten todos los meses. Las que tienen factura no se copian: cada mes llega una factura nueva.

### D7. Identificadores
`liq_id` y `fac_id` son claves de toda la tabla. Las liquidaciones nuevas usan `LIQ-<consorcio>-<período>`; las facturas, el siguiente `FAC-NNNN` libre, como las de la demo.

### D8. Interfaz con los componentes existentes
No se agregan componentes: `nav_pills` para los períodos, `metric_tile`, `data_table`, `share_list` para los rubros, `confirm_dialog` con campos para emitir y `danger_disclosure` para descartar. Agregar y quitar gastos responden el bloque por HTMX; preparar, emitir, descartar y pagar redirigen (303) con aviso.

## Risks / Trade-offs

- **Sin transacciones:** si la base se cae a mitad de la emisión, puede quedar emitida con parte de los movimientos. Se acepta para el alcance del TP; con Postgres se podría envolver en una transacción.
- **Sin PDF de factura:** se registra proveedor y fecha, no el archivo.
