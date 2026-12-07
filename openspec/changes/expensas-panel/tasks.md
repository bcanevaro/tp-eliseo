## 1. Base y dominio

- [x] 1.1 Columna `liquidaciones.estado` en el esquema y en la migración de bases existentes
- [x] 1.2 `seed_db.py`: INSERT de liquidaciones con columnas explícitas
- [x] 1.3 `eliseo/expensas.py`: períodos, borrador, gastos con y sin factura, quitar, descartar, reparto, emisión, cuentas, movimientos y pagos
- [x] 1.4 `lectura.py`: el bot solo ve liquidaciones emitidas

## 2. Panel

- [x] 2.1 `eliseo/panel/expensas.py`: permisos por administración y montos escritos por la administración
- [x] 2.2 `/expensas`: liquidación emitida (métricas, gastos, rubros, cuentas) y borrador (gastos, formulario, reparto, emitir, descartar)
- [x] 2.3 `/expensas/unidades/<id>`: movimientos y registro de pagos
- [x] 2.4 "Expensas" en las píldoras del edificio; cambiar de edificio desde una cuenta vuelve a `/expensas`
- [x] 2.5 Textos al catálogo (`python -m eliseo.web.i18n`)

## 3. Verificación y documentación

- [x] 3.1 `tests/test_expensas.py` y `tests/web/test_expensas.py`; suite completa en SQLite y Postgres
- [x] 3.2 Reglas del panel (`tests/web/test_reglas.py`) y revisión visual a 1440 px y 375 px
- [x] 3.3 `docs/specs/panel-web.md` §4.15 y rutas; `docs/panel/README.md`
