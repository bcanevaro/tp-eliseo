## Why

Desde el panel se preparan y emiten las expensas y se registran los pagos (`expensas-panel`), pero un error no tiene arreglo: un pago mal cargado no se puede borrar ni corregir y una liquidación emitida queda fija. Además, un presupuesto aprobado en un caso (`proveedores-y-presupuestos`) no se le cobra a nadie: no aparece en la liquidación ni en las cuentas de las unidades que lo pagan.

## What Changes

- **Anular un pago:** en la cuenta de la unidad, cada pago vigente tiene una acción para anularlo. Se agrega un movimiento al debe por el mismo monto que lo cita; el pago queda tachado ("anulado") y el saldo vuelve a lo que era. Si el monto era otro, se registra el pago correcto.
- **Ajustes:** en la cuenta de la unidad, un formulario para un **cargo** (suma a la deuda) o un **crédito** (resta), con monto, fecha y un motivo que el vecino ve en su cuenta ("Ajuste: <motivo>").
- **Corregir una liquidación emitida:** la vuelve a borrador. A cada unidad se le acredita lo que se le había cargado con ella ("Anulación expensa MM/AAAA"); mientras tanto el bot no la ve. Al emitirla de nuevo se carga lo corregido, una sola vez. Solo si no hay otra liquidación en preparación.
- **Cobrar un presupuesto aprobado:** al cerrar la votación aprobada:
  - si lo paga **todo el consorcio**, entra como gasto de Reparaciones, con la factura del proveedor, a la liquidación en preparación (se abre la del período que toca si no hay ninguna). En `/expensas` el gasto enlaza al archivo del presupuesto;
  - si lo pagan **algunas unidades**, a cada una se le carga en la cuenta corriente la parte que le llegó en el mensaje de la votación (comprobante `PRES-<id>`).
  Se cobra una sola vez. Si el gasto se saca del borrador, la tarjeta del caso ofrece **Sumar a las expensas** de nuevo.
- La cuenta corriente solo crece: nada se borra ni se edita, todo error se corrige con un movimiento compensatorio.
- Base: `movimientos_cc.tipo` (expensa | pago | ajuste | anulacion | presupuesto; NULL en filas viejas, se deduce) y `movimientos_cc.anula`; `presupuestos.comprobante` (dónde se cobró). Migración de bases existentes en `migrar`.

## Capabilities

### Modified Capabilities

- `expensas-panel` (`openspec/changes/expensas-panel`): anular pagos, ajustes y corregir liquidaciones emitidas.
- `presupuestos` (`openspec/changes/proveedores-y-presupuestos`): un presupuesto aprobado se cobra en las expensas.

## Impact

- **Dueño:** Juana.
- **Código:** `eliseo/expensas.py` (anular, ajustar, reabrir, cuentas netas), `eliseo/presupuestos.py` (`cobrar`), `eliseo/panel/expensas.py` y `eliseo/panel/presupuestos.py`, `eliseo/web/expensas.py`, `eliseo/web/presupuestos.py`, rutas, `pages/expensas_unidad.html`, `partials/expensas_contenido.html`, `partials/caso_presupuestos.html`, `plataforma/db.py`.
- **Bot:** sin cambios. Lee los mismos movimientos (los nuevos tienen concepto legible) y solo las liquidaciones emitidas.
- **Fuera de alcance:** intereses por mora automáticos, deshacer una anulación, y reabrir más de una liquidación a la vez.
