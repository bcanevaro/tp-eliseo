## 1. Base y dominio

- [x] 1.1 Columnas `movimientos_cc.tipo`, `movimientos_cc.anula` y `presupuestos.comprobante`, con migración
- [x] 1.2 `eliseo/expensas.py`: `anular_pago`, `registrar_ajuste`, `reabrir`; `cuentas` neto por período; `Movimiento` con id, tipo y anulado
- [x] 1.3 `eliseo/presupuestos.py`: `cobrar` (gasto en el borrador o parte en cada cuenta), una sola vez; quitar el gasto lo deja sin cobrar

## 2. Panel

- [x] 2.1 Cuenta de la unidad: anular un pago, formulario de ajuste
- [x] 2.2 `/expensas`: "Corregir esta liquidación" con diálogo; el gasto de un presupuesto enlaza a su archivo
- [x] 2.3 Caso: cerrar aprobado lo cobra (toast y aviso con el enlace a la liquidación); "Sumar a las expensas" si quedó sin cobrar
- [x] 2.4 Textos al catálogo (`python -m eliseo.web.i18n`)

## 3. Verificación y documentación

- [x] 3.1 `tests/test_expensas.py`, `tests/test_proveedores_presupuestos.py` y sus pares en `tests/web/`
- [x] 3.2 Reglas del panel y prueba en panel-local
- [x] 3.3 `docs/panel/README.md` y `docs/panel/operacion.md`
